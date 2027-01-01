"""
从 phone_icon.png（用 Color Number 画的头像，每格 1 个像素）生成电脑版的图标。

换了头像以后在 Mac 上运行一次（要用系统自带的 iconutil）：
    python packaging/make_icons.py

生成三个文件：
- Color Number.app/Contents/Resources/AppIcon.icns   Mac 的图标（圆角，四周留边，和其他 App 一样）
- packaging/icon.ico                                 Windows 的图标（圆角，几乎铺满）
- colornumber/assets/icon.png                        打开后窗口和程序坞上的图标（和 Mac 的一样）

手机版的图标由 build_web.py 生成。
"""

import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "packaging" / "phone_icon.png"
ICNS = ROOT / "Color Number.app" / "Contents" / "Resources" / "AppIcon.icns"
ICO = ROOT / "packaging" / "icon.ico"
WINDOW_ICON = ROOT / "colornumber" / "assets" / "icon.png"

CANVAS = 1024
MAC_MARGIN = 100            # 苹果的规范：1024 的画布里，图标占中间的 824。形状不合规范时，新系统会给图标套一个灰框
WINDOWS_MARGIN = 16
CORNER = 0.25               # 圆角半径占边长的比例。macOS 27 上试过：0.23～0.28 正常，再小或再大可能被套上灰框
EDGE = (0, 0, 0, 45)        # Windows：背景接近白色，加一圈很淡的边，放在白底上也看得出形状（Mac 系统自己会加）
SMALL = 32                  # 不超过这么大时，只留脸的部分，不然太小看不清
FACE = (36, 30, 156, 150)   # 脸在原图里的位置（左、上、右、下）


def app_icon(margin, size, edged=False):
    """画一个圆角图标，返回 size × size 的图片。"""
    with Image.open(SOURCE) as image:
        picture = image.convert("RGB")
    if size <= SMALL:
        picture = picture.crop(FACE)
    side = CANVAS - 2 * margin
    # 先按整数倍放大再缩小，每格才会大小一样、边缘清楚
    picture = picture.resize((picture.width * 8, picture.height * 8), Image.Resampling.NEAREST)
    picture = picture.resize((side, side), Image.Resampling.BOX).convert("RGBA")

    radius = round(side * CORNER)
    if edged:
        edge = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        ImageDraw.Draw(edge).rounded_rectangle((0, 0, side - 1, side - 1), radius, outline=EDGE, width=6)
        picture.alpha_composite(edge)
    # 圆角画大 4 倍再缩小，边缘才平滑
    mask = Image.new("L", (side * 4, side * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, side * 4 - 1, side * 4 - 1), radius * 4, fill=255)
    picture.putalpha(mask.resize((side, side), Image.Resampling.LANCZOS))

    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    canvas.paste(picture, (margin, margin))
    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def main():
    with tempfile.TemporaryDirectory() as folder:
        iconset = Path(folder) / "AppIcon.iconset"
        iconset.mkdir()
        for size in (16, 32, 128, 256, 512):
            app_icon(MAC_MARGIN, size).save(iconset / f"icon_{size}x{size}.png")
            app_icon(MAC_MARGIN, size * 2).save(iconset / f"icon_{size}x{size}@2x.png")
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(ICNS)], check=True)

    sizes = (256, 128, 64, 48, 32, 24, 16)
    images = [app_icon(WINDOWS_MARGIN, size, edged=True) for size in sizes]
    images[0].save(ICO, sizes=[(size, size) for size in sizes], append_images=images[1:])

    app_icon(MAC_MARGIN, 256).save(WINDOW_ICON, optimize=True)
    for path in (ICNS, ICO, WINDOW_ICON):
        print(f"{path.relative_to(ROOT)} ({path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
