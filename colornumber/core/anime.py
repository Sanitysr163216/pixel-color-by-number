"""
动漫脸识别：找出二次元图片里的脸和五官。

Apple 的 Vision 只认识真人的脸，所以这里另外用两个专门看动漫图片的小模型
（都是 MIT 许可证，来源和署名见 assets/models/LICENSES.txt）：
- anime_face.onnx：找出脸在哪里
- anime_landmarks.onnx：在一张脸上标出 28 个点（脸的轮廓、眉毛、眼睛、鼻子、嘴）

用 onnxruntime 在本机运行，图片不会上传。vision.analyze() 会把这里的结果加到原来的识别结果上。
没有装 onnxruntime，或者没有模型文件时，available() 返回 False，其他功能照常工作。
"""

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

try:
    import onnxruntime
except ImportError:
    onnxruntime = None

FOLDER = Path(__file__).resolve().parent.parent / "assets" / "models"
FACE_MODEL = FOLDER / "anime_face.onnx"
LANDMARK_MODEL = FOLDER / "anime_landmarks.onnx"

FACE_SIDE = 640           # 找脸时，图片的长边缩到这么大
FACE_SCORE = 0.7          # 把握低于这个数的脸不要，免得把别的东西认成脸
EYE_SCORE = 0.5           # 眼睛的点平均把握低于这个数，说明多半不是脸
SAME_OBJECT = 0.3         # 两个框重叠超过这个比例，就当作同一张脸

# 找脸模型有 5 层，分别负责从小到大的脸：(格子间距, 第一格的中心, 框的单位长度)
FACE_LAYERS = ((4, 3, 10), (8, 7, 20), (16, 15, 40), (32, 31, 80), (64, 63, 160))

LANDMARK_SIDE = 256       # 找五官的模型看的图片大小（正方形）
LANDMARK_MARGIN = 1.375   # 脸的框放大这么多倍再找五官
# 28 个点里，每样五官是哪几个点（0–4 是脸的轮廓，这里用不到）
EYES = (range(11, 17), range(17, 23))
FEATURES = (range(5, 8), range(8, 11), *EYES, range(23, 24), range(24, 28))     # 眉毛、眼睛、鼻子、嘴


@dataclass
class AnimeFace:
    box: tuple                                      # (左, 上, 右, 下)，图片坐标
    features: list = field(default_factory=list)    # 每样五官的点：[(x, y), ...]，图片坐标


def available():
    return onnxruntime is not None and FACE_MODEL.exists() and LANDMARK_MODEL.exists()


@lru_cache(maxsize=None)
def _session(path):
    """读取模型。只在第一次用到时读，之后重复使用。"""
    options = onnxruntime.SessionOptions()
    options.log_severity_level = 3          # 只显示错误，不显示几百行无关紧要的提醒
    return onnxruntime.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def _run(path, pixels):
    session = _session(path)
    return session.run(None, {session.get_inputs()[0].name: pixels})


def overlap(a, b):
    """两个框重叠的比例：重叠面积 ÷ 合起来的面积，0–1。"""
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    shared = width * height
    total = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - shared
    return shared / total


def keep_best(boxes, scores, min_score):
    """模型会给同一张脸画很多个框：从把握最大的开始选，重叠的只留一个。"""
    kept = []
    for index in np.argsort(-scores):
        if scores[index] < min_score:
            break
        box = tuple(float(value) for value in boxes[index])
        if all(overlap(box, other) < SAME_OBJECT for other in kept):
            kept.append(box)
    return kept


# 每个模型分两步：先准备它要看的图片（..._input），再看懂它的结果（read_...）。
# 中间"运行模型"那一步，电脑上用 _run，手机版在浏览器里用 JavaScript 运行（web/js/convert-worker.js）。

def face_input(image):
    """准备找脸模型要看的图片，返回（像素, 缩小的比例）。"""
    scale = min(1, FACE_SIDE / max(image.size))
    small = image.resize([max(32, round(side * scale)) for side in image.size], Image.Resampling.BILINEAR)
    pixels = np.asarray(small)[:, :, ::-1]                      # 这个模型要的颜色顺序是 BGR
    return pixels.transpose(2, 0, 1)[None].astype(np.float32), scale


def read_boxes(outputs, scale):
    """看懂找脸模型的结果，返回每张脸的框。"""
    boxes, scores = [], []
    for layer, (step, start, unit) in enumerate(FACE_LAYERS):
        score, offset = outputs[2 * layer][0, 0], outputs[2 * layer + 1][0]
        rows, columns = np.nonzero(score > FACE_SCORE)
        center = np.stack([columns, rows, columns, rows]) * step + start
        boxes.append((center - offset[:, rows, columns] * unit).T / scale)
        scores.append(score[rows, columns])
    return keep_best(np.concatenate(boxes), np.concatenate(scores), FACE_SCORE)


def _landmark_area(box):
    """找五官时看的正方形范围：（左, 上, 边长）。"""
    side = LANDMARK_MARGIN * max(box[2] - box[0], box[3] - box[1])
    return (box[0] + box[2] - side) / 2, (box[1] + box[3] - side) / 2, side


def landmark_input(image, box):
    """准备找五官的模型要看的图片：把一张脸裁出来，缩放成正方形。"""
    left, top, side = _landmark_area(box)
    face = image.transform((LANDMARK_SIDE, LANDMARK_SIDE), Image.Transform.EXTENT,
                           (left, top, left + side, top + side), Image.Resampling.BILINEAR)
    # 按训练模型时的方法调整颜色：减去平均值，再除以标准差
    pixels = (np.asarray(face) / 255 - (0.485, 0.456, 0.406)) / (0.229, 0.224, 0.225)
    return pixels.transpose(2, 0, 1)[None].astype(np.float32)


def read_face(heat, box):
    """看懂找五官的模型的结果，返回 AnimeFace。眼睛看不清楚时多半不是脸，返回 None。"""
    heat = heat[0]                                          # 每个点一张 64 × 64 的热度图
    scores = heat.max(axis=(1, 2))
    if any(scores[list(eye)].mean() < EYE_SCORE for eye in EYES):
        return None
    left, top, side = _landmark_area(box)
    size = heat.shape[-1]
    best = heat.reshape(len(heat), -1).argmax(axis=1)       # 最热的地方就是这个点的位置
    points = [(float(left + (index % size + 0.5) * side / size), float(top + (index // size + 0.5) * side / size))
              for index in best]
    return AnimeFace(box, [[points[index] for index in feature] for feature in FEATURES])


def find_faces(image):
    """找出一张 RGB 图片里所有的动漫脸，返回 AnimeFace 列表。"""
    pixels, scale = face_input(image)
    boxes = read_boxes(_run(FACE_MODEL, pixels), scale)
    faces = [read_face(_run(LANDMARK_MODEL, landmark_input(image, box))[0], box) for box in boxes]
    return [face for face in faces if face is not None]
