"""
网页版：在浏览器里（Pyodide）调用 colornumber/core/converter.py 的小接口。

JavaScript 先把照片写进 Pyodide 的虚拟文件系统，再调用这里的函数；
参数和结果都用 JSON 文字传来传去。转换的算法和桌面版完全一样。
"""

import json

import numpy as np
from PIL import Image

from colornumber.core import anime, converter, vision

WORK_LONG_SIDE = 1600       # 先把照片缩到这么大，手机上转换更快（最多 128 格，足够了）
_image = None
_analysis = None             # 动漫脸识别的结果（vision.Analysis），还没识别时是 None
_scale = 1
_boxes = []                  # 找到的脸的框
_faces = []


def load(path):
    """读取照片（会按照片里记录的方向转正），返回宽和高。"""
    global _image, _analysis
    image = converter.load_image(path)
    image.thumbnail((WORK_LONG_SIDE, WORK_LONG_SIDE), Image.Resampling.LANCZOS)
    _image = image
    _analysis = None
    return json.dumps({"width": image.width, "height": image.height})


def _options(options_json):
    options = json.loads(options_json)
    if options.get("crop"):
        options["crop"] = tuple(options["crop"])
    if options.pop("use_ai", False) and _analysis is not None:
        options["importance"] = _analysis.importance
    return options


def convert(options_json):
    """按选项转换成填色图，返回调色板、编号、还原度和"很接近的颜色"有几对。"""
    options = _options(options_json)
    picture = converter.convert(_image, **options)
    crop = options.get("crop")
    original = _image.crop(crop) if crop else _image
    return json.dumps({
        "width": picture.width,
        "height": picture.height,
        "palette": [list(color) for color in picture.palette],
        "numbers": picture.flat_numbers(),
        "fidelity": converter.fidelity(original, picture),
        "similar": converter.similar_color_pairs(picture.palette),
    })


def recommend(options_json):
    """推荐的颜色数。"""
    options = _options(options_json)
    return converter.recommend_color_count(_image, **options)


# ------------------------------------------------------------------
# 动漫脸识别：模型由 JavaScript 运行，这里准备图片、看懂结果（和电脑版用同一份 core/anime.py）。
# 顺序：face_input → 运行找脸模型 → read_boxes → 每张脸：landmark_input → 运行 → read_face → finish
# ------------------------------------------------------------------

def _array(data, shape):
    """把 JavaScript 传来的数字变成 numpy 数组。"""
    return np.frombuffer(data, dtype=np.float32).reshape(tuple(shape))


def face_input():
    global _scale, _faces
    _faces = []
    pixels, _scale = anime.face_input(_image)
    return np.ascontiguousarray(pixels)         # JavaScript 直接读内存，数字必须按顺序排好


def read_boxes(outputs):
    """outputs 是每个结果的 (数字, 形状)。返回找到几张脸。"""
    global _boxes
    _boxes = anime.read_boxes([_array(data, shape) for data, shape in outputs], _scale)
    return len(_boxes)


def landmark_input(index):
    return np.ascontiguousarray(anime.landmark_input(_image, _boxes[index]))


def read_face(index, outputs):
    face = anime.read_face(_array(*outputs[0]), _boxes[index])
    if face is not None:
        _faces.append(face)


def finish():
    """记住识别结果（转换时用），返回找到几张脸，和每张脸"裁到头部"的范围。"""
    global _analysis
    _analysis = vision.empty_analysis(_image)
    vision.add_anime_faces(_analysis, _faces)
    return json.dumps({"faces": _analysis.faces,
                       "heads": vision.head_crops(_analysis.boxes, _image.width, _image.height)})
