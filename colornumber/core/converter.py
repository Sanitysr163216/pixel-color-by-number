"""
把一张照片转换成填色图（Picture）。

转换步骤：
1. load_image       读取照片（支持 iPhone 的 HEIC），修正旋转方向，透明部分变成白色
2. adjust_image     调整亮度、对比度、饱和度；可以把背景虚化（需要先识别出主体）
3. 算出每个格子的颜色：先把图缩小到"格子数 × 几倍"，再按格子求平均颜色，
   然后做一次"锐化"，让边缘两侧的格子颜色分得更开（这样人脸、眼睛不会糊）
4. 选调色板：在 Lab 颜色空间里用 k-means 聚类。Lab 空间里两个颜色的距离
   接近人眼感觉到的差别，所以选出的颜色彼此更好区分。
   - 平坦的大片区域（比如天空）权重低，细节多的地方（边缘、人脸）权重高
   - 先用七成名额覆盖整张图，剩下三成专门留给"还没被表示好"的颜色
     （眼白、嘴唇、高光这类面积小但很显眼的颜色）
   - 几乎一样的颜色（差别小于 MERGE_DELTA_E）合并成一种
5. 每个格子选最接近的颜色；清理杂色点：四周都不同色的孤立格子，
   如果和邻居颜色差别不大才合并，差别大的（比如眼睛里的高光）保留
6. 重新编号：用得最多的颜色是 1 号

7. "好填"打开时（easy 参数），第 6 步之前再合并很像的颜色、把碎块并进旁边的色块

另外提供 recommend_color_count()：为当前图片推荐一个颜色数。

一共有三种风格（style 参数）：
- "smooth" 平滑（默认）：不锐化，颜色按面积分配，渐变变成一条条干净的色带；
  最后用"多数投票"把区域边界上单格的尖角、凹口抹平，形状更圆润；又细又长的线条会整条保留
- "clear"  清晰：上面第 3 步的锐化和细节加权，边缘最清楚
- "classic" 经典：第一版的做法——每格取平均颜色，再用 Pillow 的"中位切分"减少颜色

颜色的距离单位是 ΔE（Delta E）：大约 2 是人眼刚好能分辨的差别，
10 以下在调色板里就容易看混。
"""

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from colornumber.core.picture import Picture

# iPhone 照片是 HEIC 格式，Pillow 需要 pillow-heif 才能读取；没装就只支持普通格式
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

# 默认值和可调范围（上限可以在设置里解锁得更大，见 settings.py）
DEFAULT_GRID_SIZE = 48
DEFAULT_COLOR_COUNT = 16
DEFAULT_DETAIL = 0.5
DEFAULT_SMOOTHNESS = 0.5
STYLES = ("smooth", "clear", "classic")
DEFAULT_STYLE = "smooth"
GRID_SIZE_MIN = 16
COLOR_COUNT_MIN = 4

FINE_PIXELS = 1_200_000     # 计算格子颜色时，先把图缩到大约这么多像素
MERGE_DELTA_E = 4.0         # 差别小于这个的两种颜色会合并
SIMILAR_DELTA_E = 10.0      # 差别小于这个的两种颜色算"很接近"
FEATURE_DELTA_E = 30.0      # 平滑时，和周围差别大于这个的小色块（瞳孔、高光）会保留
FEATURE_MAX_CELLS = 6       # "小色块"：周围 5×5 范围里同色的格子不超过这么多
LINE_DELTA_E = 18.0         # 细线：和两边的差别都要大于这个
LINE_WEAK_DELTA_E = 12.0    # 线压在两格交界时两格都会变淡：差别大于这个、而且线上明显的格子够多，也算
LINE_FAINT_DELTA_E = 7.0    # 细线上比较淡的部分：接着明显的部分、颜色相近时，差别大于这个就算
LINE_SHORT_THIN = 1.25      # 短的线（不到 LINE_MIN_CELLS 的两倍）要够直：格子数不超过外框对角线的这么多倍
LINE_HUE_DELTA_E = 9.0      # 线上相邻两格，除了被背景冲淡以外的颜色差别，超过这个就不是同一条线
LINE_GROW_CELLS = 6         # 细线最多往淡的地方延伸这么多格
LINE_MIN_CELLS = 8          # 细线至少要有这么多格长；大图要更长（长边的 1/40），不然油画的笔触也会被当成线
SPARE_SHARE = 2 / 3         # "好填"合并以后，颜色剩下不到要求的这个比例，就把空出来的补上
SPARE_DELTA_E = 8.0         # 补的颜色给这些格子：和现有颜色的差别都大于这个
EASY_DELTA_E = 7.0          # "好填"：差别小于这个的两种颜色合并成一种


# ---------------------------------------------------------------------------
# 读取和调整
# ---------------------------------------------------------------------------

def load_image(path):
    """读取图片文件，返回 RGB 模式的图片。"""
    image = Image.open(path)
    # 手机照片常把"旋转方向"单独记在 EXIF 信息里，这里把图真正转正
    image = ImageOps.exif_transpose(image)
    # 带透明部分的图（比如 PNG）：先铺一层白底，避免透明处变成黑色
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        background = Image.new("RGBA", image.size, "white")
        background.alpha_composite(image)
        image = background
    return image.convert("RGB")


def adjust_image(image, brightness=1.0, contrast=1.0, saturation=1.0):
    """调整亮度、对比度、饱和度。1.0 表示不变，大于 1 增强，小于 1 减弱。"""
    if brightness != 1.0:
        image = ImageEnhance.Brightness(image).enhance(brightness)
    if contrast != 1.0:
        image = ImageEnhance.Contrast(image).enhance(contrast)
    if saturation != 1.0:
        image = ImageEnhance.Color(image).enhance(saturation)
    return image


def blur_background(image, subject):
    """把主体以外的部分虚化。subject 是和图片一样大的数组，1 是主体，0 是背景。"""
    radius = max(2, 0.012 * max(image.size))
    blurred = image.filter(ImageFilter.GaussianBlur(radius))
    mask = Image.fromarray(np.clip(subject * 255, 0, 255).astype(np.uint8))
    mask = mask.filter(ImageFilter.GaussianBlur(radius / 3))     # 边界柔和一点
    return Image.composite(image, blurred, mask)


def grid_dimensions(width, height, grid_size):
    """长边是 grid_size 格，短边按比例计算。"""
    if width >= height:
        return grid_size, max(1, round(height * grid_size / width))
    return max(1, round(width * grid_size / height)), grid_size


# ---------------------------------------------------------------------------
# 颜色空间：sRGB ↔ Lab
# ---------------------------------------------------------------------------

_RGB_TO_XYZ = np.array([[0.4124564, 0.3575761, 0.1804375],
                        [0.2126729, 0.7151522, 0.0721750],
                        [0.0193339, 0.1191920, 0.9503041]])
_WHITE = np.array([0.95047, 1.0, 1.08883])


def _to_linear(srgb):
    """屏幕上的颜色值（0–1）转成"线性光"，求平均要在线性光里做才准确。"""
    return np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)


def _to_srgb(linear):
    linear = np.clip(linear, 0, 1)
    return np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)


def _linear_to_lab(linear):
    xyz = linear @ _RGB_TO_XYZ.T / _WHITE
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16,
                     500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], -1)


def _lab_to_linear(lab):
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    xyz = np.where(f ** 3 > 216 / 24389, f ** 3, (116 * f - 16) / (24389 / 27)) * _WHITE
    return xyz @ np.linalg.inv(_RGB_TO_XYZ).T


def rgb_to_lab(colors):
    """RGB（0–255）转 Lab。colors 可以是一个颜色，也可以是一组颜色。"""
    return _linear_to_lab(_to_linear(np.asarray(colors, dtype=np.float64) / 255))


def lab_to_rgb(lab):
    """Lab 转 RGB（0–255 的整数）。"""
    return np.round(_to_srgb(_lab_to_linear(np.asarray(lab))) * 255).astype(np.uint8)


def _blur3(array):
    """3×3 的柔和模糊（权重 1-2-1），边缘用最近的值补齐。"""
    pad = [(1, 1), (1, 1)] + [(0, 0)] * (array.ndim - 2)
    p = np.pad(array, pad, mode="edge")
    rows = (p[:, :-2] + 2 * p[:, 1:-1] + p[:, 2:]) / 4
    return (rows[:-2] + 2 * rows[1:-1] + rows[2:]) / 4


def _normalize(values):
    """除以第 90 百分位数，让大部分值落在 0–1，限制在 0–2。"""
    return np.clip(values / max(1e-6, np.percentile(values, 90)), 0, 2)


# ---------------------------------------------------------------------------
# 第 3 步：每个格子的颜色和权重
# ---------------------------------------------------------------------------

def _cells(image, grid_size, detail, importance=None, subject=None):
    """
    返回 (宽, 高, 每格 Lab 颜色, 每格权重, 每格重要程度)。
    importance 和 subject 是和 image 一样大的数组（0–1），来自 AI 识别，可以没有。
    """
    width, height = grid_dimensions(*image.size, grid_size)
    factor = int(np.clip(np.sqrt(FINE_PIXELS / (width * height)), 2, 8))
    fine = image.resize((width * factor, height * factor), Image.Resampling.LANCZOS)
    linear = _to_linear(np.asarray(fine, dtype=np.float64) / 255)

    # 按格子求平均颜色（在线性光里平均），再转成 Lab
    cell_lab = _linear_to_lab(linear.reshape(height, factor, width, factor, 3).mean((1, 3)))

    # 每格里亮度变化有多剧烈（边缘、纹理多的地方大）
    lightness = _linear_to_lab(linear)[..., 0]
    gx = np.zeros_like(lightness)
    gy = np.zeros_like(lightness)
    gx[:, 1:-1] = lightness[:, 2:] - lightness[:, :-2]
    gy[1:-1] = lightness[2:] - lightness[:-2]
    edges = _normalize(np.hypot(gx, gy).reshape(height, factor, width, factor).mean((1, 3)))

    # AI 识别出的重要区域（人脸、五官），按格子大小缩放
    cell_importance = np.zeros((height, width))
    if importance is not None:
        cell_importance = _resize_map(importance, width, height)

    # 锐化：格子颜色减去周围的平均颜色，再按比例加回去，边缘两侧就分得更开。
    # 重要区域锐化得更多，眼睛、嘴巴的线条更清楚
    strength = (1.2 * detail * (1 + 0.8 * cell_importance))[..., None] * np.array([1, 0.5, 0.5])
    cells = cell_lab + strength * (cell_lab - _blur3(cell_lab))
    cells[..., 0] = np.clip(cells[..., 0], 0, 100)

    # 权重：平坦区域低，边缘、和周围不同的格子、鲜艳的颜色高
    contrast = _normalize(np.sqrt(((cells - _blur3(cells)) ** 2).sum(-1)))
    chroma = np.hypot(cells[..., 1], cells[..., 2])
    weights = 0.3 + (0.5 + 2 * detail) * (edges + contrast) / 4 + 0.4 * np.clip(chroma / 60, 0, 1)
    weights *= 1 + 4 * cell_importance          # 重要区域分到更多颜色
    if subject is not None:
        weights *= 0.35 + 0.65 * _resize_map(subject, width, height)
    return width, height, cells, weights, cell_importance


def _cells_smooth(image, grid_size, importance=None, subject=None):
    """
    平滑风格的格子颜色和权重：按格子求平均颜色，不锐化；权重基本按面积，
    鲜艳的颜色稍微高一点。返回值和 _cells 一样。
    （平滑程度不在这里起作用，而是决定后面"多数投票"做几轮。）
    """
    width, height = grid_dimensions(*image.size, grid_size)
    factor = int(np.clip(np.sqrt(FINE_PIXELS / (width * height)), 2, 8))
    fine = image.resize((width * factor, height * factor), Image.Resampling.LANCZOS)
    linear = _to_linear(np.asarray(fine, dtype=np.float64) / 255)
    cells = _linear_to_lab(linear.reshape(height, factor, width, factor, 3).mean((1, 3)))

    cell_importance = np.zeros((height, width))
    if importance is not None:
        cell_importance = _resize_map(importance, width, height)

    chroma = np.hypot(cells[..., 1], cells[..., 2])
    weights = (1 + 0.3 * np.clip(chroma / 60, 0, 1)) * (1 + 4 * cell_importance)
    if subject is not None:
        weights *= 0.35 + 0.65 * _resize_map(subject, width, height)
    return width, height, cells, weights, cell_importance


def _majority(labels, passes, centers, protect=None):
    """
    多数投票：每个格子看自己和周围 8 个格子（一共 9 票），改成票数最多的颜色。
    这样单格的尖角会被抹掉、单格的凹口会被填上，直角会变圆，区域边界更圆润。

    但"小而显眼"的细节会保留：如果一个格子和要改成的颜色差别很大（ΔE > 30），
    而且它所在的同色小块很小（周围 5×5 里同色不超过 6 格，比如瞳孔、高光），就不改。
    连在大色块边上的尖角不算小块，仍然会被抹平。
    protect 为 True 的格子（比如 AI 找到的五官）也保持不变。
    """
    distance = np.sqrt(((centers[:, None] - centers[None]) ** 2).sum(-1))
    count = int(labels.max()) + 1
    height, width = labels.shape
    rows = np.arange(height)[:, None]
    cols = np.arange(width)[None, :]
    for _ in range(passes):
        votes = np.zeros((height, width, count), dtype=np.int16)
        padded = np.pad(labels, 1, mode="edge")
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                neighbor = padded[1 + dy:1 + dy + height, 1 + dx:1 + dx + width]
                votes[rows, cols, neighbor] += 1
        voted = votes.argmax(-1)

        wide = np.pad(labels, 2, constant_values=-1)
        same_nearby = sum((wide[2 + dy:2 + dy + height, 2 + dx:2 + dx + width] == labels).astype(np.int16)
                          for dy in range(-2, 3) for dx in range(-2, 3))
        keep = (distance[labels, voted] > FEATURE_DELTA_E) & (same_nearby <= FEATURE_MAX_CELLS)
        if protect is not None:
            keep |= protect
        labels = np.where(keep, labels, voted)
    return labels


def _resize_map(values, width, height):
    """把 0–1 的数组缩放到格子大小（按面积平均）。"""
    image = Image.fromarray(np.asarray(values, dtype=np.float32))
    return np.asarray(image.resize((width, height), Image.Resampling.BOX), dtype=np.float64)


# ---------------------------------------------------------------------------
# 第 4 步：选调色板（加权 k-means）
# ---------------------------------------------------------------------------

def _nearest(points, centers):
    """每个点离哪个中心最近。用 |p|² - 2p·c + |c|² 一次算出所有距离。"""
    distance = (points ** 2).sum(1)[:, None] - 2 * points @ centers.T + (centers ** 2).sum(1)[None]
    return distance.argmin(1)


def _kmeans(points, weights, count, iterations=12, seed=0, sample=30000):
    """
    加权 k-means：把点分成 count 组，每组的中心就是一种颜色。
    点太多时按权重随机抽样，速度快很多，结果几乎一样。
    """
    rng = np.random.default_rng(seed)
    if len(points) > sample:
        chosen = rng.choice(len(points), sample, replace=True, p=weights / weights.sum())
        points, weights = points[chosen], np.ones(sample)
    # k-means++ 选初始中心：离已有中心越远的点越容易被选中
    centers = [points[rng.choice(len(points), p=weights / weights.sum())]]
    nearest = ((points - centers[0]) ** 2).sum(1)
    for _ in range(1, count):
        chance = nearest * weights
        if chance.sum() <= 0:
            break
        center = points[rng.choice(len(points), p=chance / chance.sum())]
        centers.append(center)
        nearest = np.minimum(nearest, ((points - center) ** 2).sum(1))
    centers = np.array(centers)
    for _ in range(iterations):
        labels = _nearest(points, centers)
        total = np.bincount(labels, weights, minlength=len(centers))
        sums = np.stack([np.bincount(labels, weights * points[:, i], minlength=len(centers))
                         for i in range(3)], 1)
        used = total > 0
        centers[used] = sums[used] / total[used, None]
    return centers


def _refine(points, weights, centers, iterations=4):
    """再做几轮"每个中心移到它那组点的平均位置"。"""
    for _ in range(iterations):
        labels = _nearest(points, centers)
        for index in range(len(centers)):
            group = labels == index
            if group.any():
                centers[index] = np.average(points[group], axis=0, weights=weights[group])
    return centers


def _palette(points, weights, count):
    """两阶段选色，再合并几乎一样的颜色。返回 Lab 颜色数组。"""
    main_count = max(2, round(count * 0.7))
    centers = _kmeans(points, weights, main_count)
    error = np.sqrt(((points - centers[_nearest(points, centers)]) ** 2).sum(1))
    poorly_shown = error > 10
    extra_count = count - main_count
    if extra_count > 0 and poorly_shown.sum() >= extra_count:
        extra = _kmeans(points[poorly_shown], (weights * error)[poorly_shown], extra_count, seed=1)
        centers = _refine(points, weights, np.vstack([centers, extra]))
    while len(centers) > 2:
        distance = np.sqrt(((centers[:, None] - centers[None]) ** 2).sum(-1))
        distance += np.eye(len(centers)) * 1e9
        i, j = np.unravel_index(distance.argmin(), distance.shape)
        if distance[i, j] >= MERGE_DELTA_E:
            break
        labels = _nearest(points, centers)
        weight_i, weight_j = weights[labels == i].sum(), weights[labels == j].sum()
        centers[i] = (centers[i] * weight_i + centers[j] * weight_j) / max(1e-9, weight_i + weight_j)
        centers = np.delete(centers, j, 0)
    return centers


# ---------------------------------------------------------------------------
# 第 5 步：清理杂色点
# ---------------------------------------------------------------------------

def _clean(labels, centers, threshold, passes=2):
    """
    孤立的格子（上下左右都和它不同色）改成邻居里最多的颜色，
    但只在两种颜色差别小于 threshold 时才改。threshold 可以是数字，也可以是每格一个值。
    """
    distance = np.sqrt(((centers[:, None] - centers[None]) ** 2).sum(-1))
    for _ in range(passes):
        padded = np.pad(labels, 1, constant_values=-1)
        neighbors = np.stack([padded[:-2, 1:-1], padded[2:, 1:-1],
                              padded[1:-1, :-2], padded[1:-1, 2:]], -1)
        isolated = (neighbors != labels[..., None]).all(-1)
        # 每个邻居的颜色在四个邻居里出现几次，取出现最多的
        votes = np.stack([((neighbors == neighbors[..., i:i + 1]) & (neighbors >= 0)).sum(-1)
                          for i in range(4)], -1)
        votes[neighbors < 0] = -1
        replacement = np.take_along_axis(neighbors, votes.argmax(-1)[..., None], -1)[..., 0]
        close = distance[labels, np.maximum(replacement, 0)] < threshold
        labels = np.where(isolated & close & (replacement >= 0), replacement, labels)
    return labels


# ---------------------------------------------------------------------------
# 细线：又细又长的线条（丝线、描边、发丝）要连着，不能断
# ---------------------------------------------------------------------------

AROUND = ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))      # 周围 8 格


def _shift(array, dy, dx):
    """整张图移动 (dy, dx) 格，空出来的地方用最边上的值补。"""
    height, width = array.shape[:2]
    rows = np.clip(np.arange(height) - dy, 0, height - 1)
    cols = np.clip(np.arange(width) - dx, 0, width - 1)
    return array[rows][:, cols]


def _long_and_thin(line, cells, toward, strength, thin):
    """把 line 里挨着的格子连成一条条，只留下又细又长的。返回 (每格属于哪条线, 线的数量)。"""
    height, width = line.shape
    # 把挨着（包括斜着挨着）的、颜色相近的格子连成一条线
    index = np.arange(height * width).reshape(height, width)
    pairs = []
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        a = (slice(dy, None), slice(max(dx, 0), width + min(dx, 0)))
        b = (slice(None, height - dy), slice(max(-dx, 0), width - max(dx, 0)))
        step = cells[a] - cells[b]
        close = np.sqrt((step ** 2).sum(-1)) < 1.5 * LINE_DELTA_E
        # 细线压在格子边上会被背景冲淡，颜色只朝背景的方向变；朝别的方向变，说明是两样东西挨在一起
        middle = toward[a] + toward[b]
        middle /= np.maximum(1e-6, np.sqrt((middle ** 2).sum(-1, keepdims=True)))
        other = step - (step * middle).sum(-1, keepdims=True) * middle
        close &= np.sqrt((other ** 2).sum(-1)) < LINE_HUE_DELTA_E
        alike = (toward[a] * toward[b]).sum(-1) > 0.5        # 亮线旁边的暗缝不是同一条线
        both = line[a] & line[b] & close & alike
        pairs.append((index[a][both], index[b][both]))
    group = _join(np.concatenate([p[0] for p in pairs]), np.concatenate([p[1] for p in pairs]),
                  height * width).reshape(height, width)
    ys, xs = np.nonzero(line)
    ids, which = np.unique(group[line], return_inverse=True)
    low, high = np.full((len(ids), 2), 10 ** 9), np.full((len(ids), 2), -1)
    np.minimum.at(low, which, np.stack([ys, xs], 1))
    np.maximum.at(high, which, np.stack([ys, xs], 1))
    length = (high - low).max(1) + 1                # 外框的长边
    size = np.bincount(which, minlength=len(ids))
    clear = np.bincount(which, strength[line] > LINE_DELTA_E, minlength=len(ids))
    solid = np.ones_like(line)                      # 周围 3×3 全在线上：说明这里是一块，不是线
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            solid &= _shift(line, dy, dx)
    solid_cells = np.bincount(which, solid[line], minlength=len(ids))
    good = ((length >= max(LINE_MIN_CELLS, max(height, width) / 40))        # 够长
            & (size <= np.where(length < 2 * LINE_MIN_CELLS, LINE_SHORT_THIN, thin)    # 没有交错成网；短的还要够直，
               * np.hypot(*(high - low + 1).T))                             # 不然小块阴影也会被当成线
            & (clear >= 0.4 * size)                                         # 明显的格子够多
            & (solid_cells <= 0.04 * size))                                 # 没有实心块
    found = np.full((height, width), -1)
    found[ys, xs] = np.where(good, np.cumsum(good) - 1, -1)[which]
    return found, int(good.sum())


def _find_lines(cells):
    """
    找出细线上的格子，返回 (每格属于哪条线, 线的数量, 每格有多明显)，不在线上的是 -1。

    细线上的一格：和它两侧（隔一格或两格，所以线最多约两格宽）的颜色都差很多，
    而且两侧在同一个方向上和它不同（比如都比它亮），才是线，不是两块颜色的交界。
    四个方向都试一遍。连起来够长、没有实心块、也没有交错成网的才算；最后往颜色相近的淡处延伸几格，接上断口。
    """
    height, width = cells.shape[:2]
    strength = np.zeros((height, width))         # 和两侧的差别，越大越明显
    toward = np.zeros_like(cells)                # 往哪个方向不同：更亮、更暗、更红……
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        for near, far in ((1, 1), (1, 2), (2, 1)):
            one = cells - _shift(cells, dy * near, dx * near)
            two = cells - _shift(cells, -dy * far, -dx * far)
            size_one, size_two = np.sqrt((one ** 2).sum(-1)), np.sqrt((two ** 2).sum(-1))
            same_way = (one * two).sum(-1) > 0.5 * size_one * size_two
            value = np.where(same_way, np.minimum(size_one, size_two), 0)
            better = value > strength
            strength[better], toward[better] = value[better], (one + two)[better]
    toward /= np.maximum(1e-6, np.sqrt((toward ** 2).sum(-1, keepdims=True)))
    # 先找明显的线；再找淡一些的（要更直更细），不和已经找到的重叠
    found, count = _long_and_thin(strength > LINE_DELTA_E, cells, toward, strength, 2.5)
    weak, weak_count = _long_and_thin(strength > LINE_WEAK_DELTA_E, cells, toward, strength, 1.6)
    taken = np.zeros(weak_count + 1, dtype=bool)
    taken[weak[found >= 0]] = True                  # 最后一个位置给 -1（不在线上）
    taken[-1] = True
    found = np.where(taken[weak], found, weak + count)
    used, which = np.unique(found[found >= 0], return_inverse=True)
    found[found >= 0], count = which, len(used)
    if count == 0:
        return found, 0, strength

    on = found >= 0
    color = np.stack([np.bincount(found[on], cells[on][:, i], minlength=count) for i in range(3)], 1)
    color /= np.bincount(found[on], minlength=count)[:, None]
    way = np.stack([np.bincount(found[on], toward[on][:, i], minlength=count) for i in range(3)], 1)
    for _ in range(LINE_GROW_CELLS):
        grown = found.copy()
        # 只从末端往前长：旁边已经有三格以上在线上的地方不算末端，不然线会越长越宽
        around = sum((_shift(found, dy, dx) >= 0).astype(np.int8) for dy, dx in AROUND)
        end = around <= 2
        for dy, dx in AROUND:
            near = _shift(found, dy, dx)
            # 顺着线原来的方向（可以稍微拐弯）：再往后一格也要在同一条线上
            behind = ((2 * dy, 2 * dx), (2 * dy, dx), (dy, 2 * dx)) if dy and dx else \
                ((2 * dy, 2 * dx), (2 * dy + dx, 2 * dx + dy), (2 * dy - dx, 2 * dx - dy))
            ahead = (near >= 0) & np.any([near == _shift(found, *step) for step in behind], axis=0)
            ys, xs = np.nonzero(ahead & (grown < 0) & (strength > LINE_FAINT_DELTA_E) & end)
            similar = np.sqrt(((cells[ys, xs] - color[near[ys, xs]]) ** 2).sum(-1)) < LINE_DELTA_E
            similar &= (toward[ys, xs] * way[near[ys, xs]]).sum(-1) > 0
            grown[ys[similar], xs[similar]] = near[ys[similar], xs[similar]]
        found = grown
    # 延伸以后再看一次：短的线如果拐出了弯，就是小块阴影，不是线
    for number in range(count):
        ys, xs = np.nonzero(found == number)
        rows, cols = np.ptp(ys) + 1, np.ptp(xs) + 1
        if max(rows, cols) < 2 * LINE_MIN_CELLS and len(ys) > LINE_SHORT_THIN * np.hypot(rows, cols):
            found[ys, xs] = -1
    used, which = np.unique(found[found >= 0], return_inverse=True)
    found[found >= 0] = which
    return found, len(used), strength


def _draw_lines(labels, found, count, strength, cells, centers):
    """
    让每条细线用一种颜色连起来：线上的格子投票，越明显的格子票越重，这样线不会变淡。返回 (新的 labels, 哪些格子在线上)。
    斜着的地方补一格，这样上下左右也连着，用魔棒可以一次填完。
    """
    labels, found = labels.copy(), found.copy()
    for dx in (1, -1):
        a = (slice(1, None), slice(max(dx, 0), labels.shape[1] + min(dx, 0)))
        b = (slice(None, -1), slice(max(-dx, 0), labels.shape[1] - max(dx, 0)))
        ys, xs = np.nonzero((found[a] >= 0) & (found[a] == found[b]))
        ya, xa = ys + 1, xs + max(dx, 0)            # 下面那格；上面那格是 (ya-1, xa-dx)
        number = found[ya, xa]
        apart = (found[ya - 1, xa] != number) & (found[ya, xa - dx] != number)
        ya, xa, number = ya[apart], xa[apart], number[apart]
        color = cells[ya, xa]
        up = ((cells[ya - 1, xa] - color) ** 2).sum(-1)
        side = ((cells[ya, xa - dx] - color) ** 2).sum(-1)
        fill_y, fill_x = np.where(up <= side, ya - 1, ya), np.where(up <= side, xa, xa - dx)
        empty = found[fill_y, fill_x] < 0
        found[fill_y[empty], fill_x[empty]] = number[empty]
    on = found >= 0
    votes = np.zeros((count, len(centers)))
    np.add.at(votes, (found[on], labels[on]), strength[on])
    labels[on] = votes.argmax(1)[found[on]]
    return labels, on


# ---------------------------------------------------------------------------
# "好填"：颜色好分辨、没有碎块
# ---------------------------------------------------------------------------

def _regions(labels):
    """
    找出每一块连在一起的同色格子。返回和 labels 一样大的数组，同一块的格子值相同
    （是这一块里最小的下标）。

    做法：一开始每格自成一块，"上级"是自己；相邻的同色格子把上级改成较小的那个，
    再让每格直接指向最上面的上级，重复到不再变化。全用 numpy，大图也很快。
    """
    index = np.arange(labels.size).reshape(labels.shape)
    right, down = labels[:, 1:] == labels[:, :-1], labels[1:] == labels[:-1]
    a = np.concatenate([index[:, 1:][right], index[1:][down]])
    b = np.concatenate([index[:, :-1][right], index[:-1][down]])
    return _join(a, b, labels.size).reshape(labels.shape)


def _join(a, b, count):
    """a[i] 和 b[i] 是连着的。返回每个格子所在那一组里最小的编号。"""
    parent = np.arange(count)
    while len(a):
        top_a, top_b = parent[a], parent[b]
        apart = top_a != top_b
        a, b, top_a, top_b = a[apart], b[apart], top_a[apart], top_b[apart]
        np.minimum.at(parent, np.maximum(top_a, top_b), np.minimum(top_a, top_b))
        while (parent != parent[parent]).any():
            parent = parent[parent]
    return parent


def easy_region_size(cell_count):
    """"好填"时，一块至少要有几格：图越大，要求越大（48 格的图 3 格，512 格的图最多 16 格）。"""
    return int(np.clip(round(cell_count / 8000), 3, 16))


def _merge_similar(labels, centers, limit):
    """
    把很像的颜色一对一对地合并，直到每两种颜色的差别都不小于 limit。
    留下用得多的那种颜色，不取平均：不然白色背景会被旁边的浅色带偏。
    """
    usage = np.bincount(labels.ravel(), minlength=len(centers)).astype(np.float64)
    distance = np.sqrt(((centers[:, None] - centers[None]) ** 2).sum(-1))
    np.fill_diagonal(distance, np.inf)
    distance[usage == 0] = distance[:, usage == 0] = np.inf
    target = np.arange(len(centers))
    while (usage > 0).sum() > 2:
        i, j = np.unravel_index(distance.argmin(), distance.shape)
        if distance[i, j] >= limit:
            break
        if usage[i] < usage[j]:
            i, j = j, i
        usage[i], usage[j] = usage[i] + usage[j], 0
        target[target == j] = i
        distance[j] = distance[:, j] = np.inf
    return target[labels]


def _apart(points, weights, centers, limit):
    """按用得多少排队，只留下和前面的颜色都差 limit 以上的颜色。"""
    usage = np.bincount(_nearest(points, centers), weights, minlength=len(centers))
    kept = []
    for index in np.argsort(-usage, kind="stable"):
        if all(((centers[index] - centers[other]) ** 2).sum() >= limit ** 2 for other in kept):
            kept.append(index)
    return centers[kept]


def _use_spare_colors(points, weights, centers, color_count):
    """
    整张图颜色都很接近时（比如发黄的古画），"好填"会把大部分颜色合并掉，画面就空了。
    这时把空出来的颜色补给现在显示得最不准的格子；补的颜色和已有的都分得清。
    颜色本来就够用的图不动：补了也不会更像，还可能让背景偏色。
    """
    apart = _apart(points, weights, centers, EASY_DELTA_E)
    if len(apart) >= SPARE_SHARE * color_count:
        return centers
    centers = apart
    for seed in range(1, 7):
        spare = color_count - len(centers)
        error = np.sqrt(((points - centers[_nearest(points, centers)]) ** 2).sum(1))
        poorly_shown = error > SPARE_DELTA_E
        if spare <= 0 or poorly_shown.sum() < max(spare, 8):
            break
        before = len(centers)
        for color in _kmeans(points[poorly_shown], (weights * error)[poorly_shown], spare, seed=seed):
            if (((centers - color) ** 2).sum(1) >= EASY_DELTA_E ** 2).all():
                centers = np.vstack([centers, color])
        if len(centers) == before:
            break
    return centers


def _merge_small(labels, centers, smallest, important=None, lines=None):
    """
    把不到 smallest 格的碎块并进旁边颜色最接近的一块，一轮一轮做到没有碎块。
    很显眼的小块（和旁边差别大，比如眼睛的高光）只要有 smallest 的四分之一大就保留。
    important 为 True 的格子（AI 找到的脸和五官）里，碎块也只要有四分之一大就保留，眼睛、嘴巴才不会糊掉。
    """
    labels = labels.copy()
    distance = np.sqrt(((centers[:, None] - centers[None]) ** 2).sum(-1))
    for _ in range(30):
        region = _regions(labels)
        size = np.bincount(region.ravel(), minlength=labels.size)
        needed = np.full(labels.size, smallest)
        if important is not None:
            inside = np.bincount(region.ravel(), important.ravel(), minlength=labels.size)
            needed[inside * 2 > size] = (smallest + 3) // 4
        if lines is not None:
            needed[region[lines]] = 0           # 细线不合并
        # 每一对相邻的不同块：(这一块, 旁边那块)，两个方向都要
        one = np.concatenate([region[:, 1:].ravel(), region[1:].ravel()])
        two = np.concatenate([region[:, :-1].ravel(), region[:-1].ravel()])
        border = one != two
        one, two = np.concatenate([one[border], two[border]]), np.concatenate([two[border], one[border]])
        # 只并进更大的块（一样大时看下标），这样两个碎块不会互相交换颜色
        fits = (size[one] < needed[one]) & ((size[two] > size[one]) | ((size[two] == size[one]) & (two < one)))
        one, two = one[fits], two[fits]
        flat = labels.ravel()
        gap = distance[flat[one], flat[two]]
        order = np.lexsort((-size[two], gap, one))      # 每一块：颜色最接近的排最前面，一样近时选大的
        one, two, gap = one[order], two[order], gap[order]
        first = np.ones(len(one), dtype=bool)
        first[1:] = one[1:] != one[:-1]
        one, two, gap = one[first], two[first], gap[first]
        merge = (gap <= FEATURE_DELTA_E) | (size[one] * 4 < smallest)
        if not merge.any():
            break
        color = flat.copy()                              # 每一块（用它的下标代表）的新颜色
        color[one[merge]] = flat[two[merge]]
        labels = color[region]
    return labels


# ---------------------------------------------------------------------------
# 对外的函数
# ---------------------------------------------------------------------------

def _prepare(image, brightness, contrast, saturation, crop, importance, subject, simplify_background):
    """裁剪、调整，并把 AI 识别结果裁成同样大小。"""
    if crop is not None:
        left, top, right, bottom = crop
        image = image.crop(crop)
        if importance is not None:
            importance = importance[top:bottom, left:right]
        if subject is not None:
            subject = subject[top:bottom, left:right]
    image = adjust_image(image, brightness, contrast, saturation)
    if simplify_background and subject is not None:
        image = blur_background(image, subject)
    else:
        subject = None
    return image, importance, subject


def _convert_classic(image, grid_size, color_count, clean):
    """
    经典模式（第一版的算法）：
    1. BOX 缩放：每个格子取原图对应区域的平均颜色
    2. 用 Pillow 的"中位切分"把颜色减少到 color_count 种（不抖动）
    3. 清理杂色点：四周都不同色的格子改成邻居里最多的颜色（不看颜色差别）
    """
    width, height = grid_dimensions(*image.size, grid_size)
    small = image.resize((width, height), Image.Resampling.BOX)
    reduced = small.quantize(colors=color_count, method=Image.Quantize.MEDIANCUT,
                             kmeans=3, dither=Image.Dither.NONE)
    labels = np.asarray(reduced, dtype=np.int64)
    palette = np.array(reduced.getpalette(), dtype=np.uint8).reshape(-1, 3)
    if clean:
        labels = _clean(labels, rgb_to_lab(palette), threshold=np.inf, passes=1)
    return labels, palette


def convert(image, grid_size=DEFAULT_GRID_SIZE, color_count=DEFAULT_COLOR_COUNT,
            brightness=1.0, contrast=1.0, saturation=1.0, clean=True, crop=None,
            detail=DEFAULT_DETAIL, importance=None, subject=None, simplify_background=False,
            style=DEFAULT_STYLE, smoothness=DEFAULT_SMOOTHNESS, easy=False):
    """
    把一张已读取的图片转换成 Picture。

    crop        裁剪框 (左, 上, 右, 下)，单位是原图的像素；None 表示不裁剪
    style       风格："smooth" 平滑、"clear" 清晰、"classic" 经典（见文件开头）
    smoothness  平滑程度 0–1（平滑风格用）：越大边界越圆润，小的尖角和杂点越少
    detail      细节程度 0–1（清晰风格用）：越大边缘越锐利、细节越多，杂色点也越多
    importance  AI 识别出的重要区域（人脸、眼睛等），和原图一样大的 0–1 数组
    subject     AI 识别出的主体，和原图一样大的 0–1 数组
    simplify_background  为 True 时把主体以外的背景虚化，颜色多分给主体
    easy        "好填"：合并很像的颜色，再把碎块并进旁边的色块。大图最有用，代价是少一些细微的渐变
    经典风格不使用 AI 的 importance（虚化背景仍然有效）。
    """
    image, importance, subject = _prepare(image, brightness, contrast, saturation, crop,
                                          importance, subject, simplify_background)
    if style == "classic":
        labels, palette = _convert_classic(image, grid_size, color_count, clean)
        return _finish(labels, rgb_to_lab(palette), palette, easy)
    if style == "clear":
        width, height, cells, weights, cell_importance = _cells(image, grid_size, detail, importance, subject)
        threshold = 25 - 15 * detail
    else:
        width, height, cells, weights, cell_importance = _cells_smooth(image, grid_size, importance, subject)
        threshold = 18
    points = cells.reshape(-1, 3)
    centers = _palette(points, weights.reshape(-1), color_count)
    if easy:
        centers = _use_spare_colors(points, weights.reshape(-1), centers, color_count)
    lines = None
    nearest = labels = _nearest(points, centers).reshape(height, width)
    if style == "smooth":
        labels = _majority(labels, 1 + round(2 * smoothness), centers, protect=cell_importance > 0.4)
    if style == "smooth" or easy:               # 这两种处理会弄断细线，所以把细线补回来
        found, count, strength = _find_lines(cells)
        if count:
            drawn, lines = _draw_lines(nearest, found, count, strength, cells, centers)
            labels = np.where(lines, drawn, labels)
    before = labels
    if clean:
        # 重要区域（人脸）里更不容易被当成杂色点
        labels = _clean(labels, centers, threshold * (1 - 0.6 * cell_importance))
    if lines is not None:
        labels = np.where(lines, before, labels)
    return _finish(labels, centers, lab_to_rgb(centers), easy, cell_importance > 0.4, lines)


def _finish(labels, centers, palette, easy, important=None, lines=None):
    """最后一步："好填"处理（打开时），再重新编号。centers 是 Lab 颜色，palette 是同样颜色的 RGB。"""
    if easy:
        labels = _merge_similar(labels, centers, EASY_DELTA_E)
        labels = _merge_small(labels, centers, easy_region_size(labels.size), important, lines)
    return _renumber(labels, palette)


def _renumber(labels, palette):
    """去掉没用到的颜色，用得最多的颜色编为 1 号。"""
    usage = np.bincount(labels.ravel(), minlength=len(palette))
    order = [index for index in np.argsort(-usage, kind="stable") if usage[index] > 0]
    new_number = np.zeros(len(palette), dtype=np.int64)
    for position, index in enumerate(order):
        new_number[index] = position + 1
    numbers = new_number[labels].tolist()
    return Picture(palette=[tuple(int(v) for v in palette[index]) for index in order], numbers=numbers)


def convert_file(path, **options):
    """读取图片文件并转换成 Picture。options 和 convert() 的参数相同。"""
    return convert(load_image(path), **options)


def fidelity(original, picture):
    """
    还原度（0–100）：把原图（裁剪后、没有调整过）按面积平均缩成和填色图一样的格子数，
    逐格比较颜色差别（ΔE）。平均差别是 0 时得 100 分，平均每差 1，扣 2.5 分。
    亮度、饱和度调得越多，或者颜色越少，分数越低。
    """
    small = original.resize((picture.width, picture.height), Image.Resampling.BOX)
    source = rgb_to_lab(np.asarray(small))
    colors = np.array(picture.palette)[np.array(picture.numbers) - 1]
    difference = np.sqrt(((source - rgb_to_lab(colors)) ** 2).sum(-1)).mean()
    return int(round(min(100.0, max(0.0, 100 - 2.5 * difference))))


def similar_color_pairs(palette, threshold=SIMILAR_DELTA_E):
    """调色板里有几对颜色差别小于 threshold（很难分辨）。"""
    lab = rgb_to_lab(palette)
    distance = np.sqrt(((lab[:, None] - lab[None]) ** 2).sum(-1))
    return int(((distance < threshold).sum() - len(palette)) // 2)


def recommend_color_count(image, grid_size=DEFAULT_GRID_SIZE, max_colors=36,
                          brightness=1.0, contrast=1.0, saturation=1.0, crop=None,
                          detail=DEFAULT_DETAIL, importance=None, subject=None,
                          simplify_background=False, style=DEFAULT_STYLE,
                          smoothness=DEFAULT_SMOOTHNESS):
    """
    推荐颜色数：既要足够还原这张图，又尽量不出现很接近的颜色。

    对每个候选颜色数 k 算两样东西：
    - 平均误差：格子颜色和它所用颜色之间的平均 ΔE
    - 很接近的颜色有几对（ΔE < 10）
    "够用"的颜色数：误差降到 4.5 以下，或者再多 4 种颜色误差也只少 0.6 以内；
    "上限"：很接近的颜色超过 max(2, k/8) 对之前的最大 k。取两者中较小的。
    """
    image, importance, subject = _prepare(image, brightness, contrast, saturation, crop,
                                          importance, subject, simplify_background)
    if style == "clear":
        _w, _h, cells, weights, _i = _cells(image, grid_size, detail, importance, subject)
    else:
        _w, _h, cells, weights, _i = _cells_smooth(image, grid_size, importance, subject)
    points, weights = cells.reshape(-1, 3), weights.reshape(-1)
    rng = np.random.default_rng(0)
    if len(points) > 6000:
        chosen = rng.choice(len(points), 6000, replace=False)
        points, weights = points[chosen], weights[chosen]

    max_colors = max(COLOR_COUNT_MIN, max_colors)
    candidates = list(range(COLOR_COUNT_MIN, max_colors + 1, 2))
    errors, crowded = {}, {}
    for k in candidates + [k + 4 for k in candidates[-2:]]:
        if k in errors:
            continue
        centers = _kmeans(points, weights, k, iterations=8, sample=10 ** 9)
        error = np.sqrt(((points - centers[_nearest(points, centers)]) ** 2).sum(1))
        errors[k] = np.average(error, weights=weights)
        distance = np.sqrt(((centers[:, None] - centers[None]) ** 2).sum(-1))
        crowded[k] = ((distance < SIMILAR_DELTA_E).sum() - len(centers)) // 2

    enough = candidates[-1]
    for k in candidates:
        if errors[k] <= 4.5 or (k + 4 in errors and errors[k] - errors[k + 4] < 0.6):
            enough = k
            break
    limit = COLOR_COUNT_MIN
    for k in candidates:
        if crowded[k] > max(2, k / 8):
            break
        limit = k
    return int(min(enough, limit, max_colors))
