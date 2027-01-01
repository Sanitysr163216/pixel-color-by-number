"""
AI 辅助：分析照片里哪些地方重要。用到两种识别，结果合在一起：
- Apple 的 Vision 框架：主体、显著区域、真人的脸（只在 macOS 上有）
- 动漫脸识别：二次元图片里的脸和五官（见 anime.py，Windows 上也能用）

Vision 是 macOS 和 iOS 自带的 AI 功能，在本机离线运行，不用下载模型，也不用花钱。
这里用到它的三个能力：
- 显著区域：一张图里人眼最先注意到的地方
- 人脸和五官：眼睛、瞳孔、眉毛、鼻子、嘴唇的位置
- 主体分割：把人、动物或物体从背景里分出来

分析结果交给 converter.convert()：
- importance（重要程度）：人脸、五官、显著区域分到更多颜色，也不会被当成杂色点清理掉
- subject（主体遮罩）：可以把主体以外的背景虚化，让颜色集中在主体上

Vision 只有 macOS 上装了 pyobjc 才能用。两种识别都不能用时 available() 返回 False，游戏照常工作。
"""

import io
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import anime

try:
    import objc
    import Quartz
    import Vision
    from Foundation import NSData
    _APPLE = True
except ImportError:
    _APPLE = False

# 这些五官区域的格子最重要
FEATURES = ("leftEye", "rightEye", "leftPupil", "rightPupil", "outerLips",
            "leftEyebrow", "rightEyebrow", "nose")

SAME_FACE = 0.3          # 两种识别的脸重叠超过这个比例，就当作同一张脸


@dataclass
class Analysis:
    importance: np.ndarray            # 和图片一样大，0–1
    subject: Optional[np.ndarray]     # 和图片一样大，0–1；没找到主体时是 None
    faces: int                        # 找到几张脸（真人和动漫都算）
    boxes: list = field(default_factory=list)     # 每张脸的框：(左, 上, 右, 下)


def available():
    return _APPLE or anime.available()


def head_crops(boxes, width, height):
    """
    每张脸对应的"裁到头部"范围，最大的脸排在最前面。

    脸的框只到额头和下巴，所以往外留一些：上面留得最多（头发、帽子、耳朵），
    两边和下面少一些。不会超出图片（width × height）。
    """
    def size(box):
        return (box[2] - box[0]) * (box[3] - box[1])

    crops = []
    for left, top, right, bottom in sorted(boxes, key=size, reverse=True):
        face_width, face_height = right - left, bottom - top
        crops.append((max(0, left - 0.45 * face_width), max(0, top - 0.95 * face_height),
                      min(width, right + 0.45 * face_width), min(height, bottom + 0.35 * face_height)))
    return crops


def _buffer_to_array(buffer):
    """把 Vision 返回的 CVPixelBuffer（每像素一个 float32）变成 numpy 数组。"""
    Quartz.CVPixelBufferLockBaseAddress(buffer, 0)
    try:
        width = Quartz.CVPixelBufferGetWidth(buffer)
        height = Quartz.CVPixelBufferGetHeight(buffer)
        row_bytes = Quartz.CVPixelBufferGetBytesPerRow(buffer)
        base = Quartz.CVPixelBufferGetBaseAddress(buffer)
        raw = base.as_buffer(row_bytes * height)
        array = np.frombuffer(raw, dtype=np.float32).reshape(height, row_bytes // 4)[:, :width]
        return array.copy()
    finally:
        Quartz.CVPixelBufferUnlockBaseAddress(buffer, 0)


def _region_points(region, width, height):
    """五官区域的点，换成以左上角为原点的图片坐标（Vision 的原点在左下角）。"""
    count = region.pointCount()
    points = region.pointsInImageOfSize_(Quartz.CGSizeMake(width, height))
    return [(points[i].x, height - points[i].y) for i in range(count)]


def analyze(image):
    """分析一张 RGB 图片，返回 Analysis。不能用时返回 None。"""
    result, boxes = _analyze_apple(image) if _APPLE else (None, [])
    if result is not None:
        result.boxes = list(boxes)
    if anime.available():
        try:
            found = anime.find_faces(image)
        except Exception:             # 动漫识别出问题时，仍然使用原来的结果
            return result
        if result is None:
            result = empty_analysis(image)
        # Vision 已经找到的脸以它为准：它的五官位置更细
        new = [face for face in found if all(anime.overlap(face.box, box) < SAME_FACE for box in boxes)]
        add_anime_faces(result, new)
    return result


def empty_analysis(image):
    """什么都还没找到的分析结果。"""
    return Analysis(np.zeros((image.height, image.width), dtype=np.float32), None, 0)


def add_anime_faces(result, faces):
    """把动漫脸加到分析结果里：整张脸中等重要，五官最重要（和真人脸一样）。"""
    if not faces:
        return
    height, width = result.importance.shape
    face_layer = Image.new("L", (width, height), 0)
    feature_layer = Image.new("L", (width, height), 0)
    face_draw = ImageDraw.Draw(face_layer)
    feature_draw = ImageDraw.Draw(feature_layer)
    for face in faces:
        left, _top, right, _bottom = face.box
        face_draw.ellipse(face.box, fill=255)
        line = max(2, int(0.025 * (right - left)))
        for points in face.features:
            if len(points) >= 3:
                feature_draw.polygon(points, fill=255)
            for x, y in points:             # 点在五官的边上，所以每个点周围也算进去
                feature_draw.ellipse((x - line, y - line, x + line, y + line), fill=255)
    radius = max(2, width // 150)
    face_layer = face_layer.filter(ImageFilter.GaussianBlur(radius * 3))
    feature_layer = feature_layer.filter(ImageFilter.GaussianBlur(radius))
    result.importance = np.maximum(result.importance, 0.6 * np.asarray(face_layer, dtype=np.float32) / 255)
    result.importance = np.maximum(result.importance, np.asarray(feature_layer, dtype=np.float32) / 255)
    result.faces += len(faces)
    result.boxes += [face.box for face in faces]


def _analyze_apple(image):
    """用 Apple 的 Vision 分析。返回 (Analysis, 每张脸的框)；没有成功时是 (None, [])。"""
    width, height = image.size
    with objc.autorelease_pool():
        encoded = io.BytesIO()
        image.save(encoded, "JPEG", quality=92)
        data = encoded.getvalue()
        handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(
            NSData.dataWithBytes_length_(data, len(data)), None)
        saliency = Vision.VNGenerateAttentionBasedSaliencyImageRequest.alloc().init()
        faces = Vision.VNDetectFaceLandmarksRequest.alloc().init()
        requests = [saliency, faces]
        foreground = None
        if hasattr(Vision, "VNGenerateForegroundInstanceMaskRequest"):   # macOS 14 以上才有
            foreground = Vision.VNGenerateForegroundInstanceMaskRequest.alloc().init()
            requests.append(foreground)
        ok, _error = handler.performRequests_error_(requests, None)
        if not ok:
            return None, []

        importance = np.zeros((height, width), dtype=np.float32)

        # 显著区域：68 × 68 的热度图，放大到图片大小
        results = saliency.results()
        if results:
            heat = _buffer_to_array(results[0].pixelBuffer())
            heat /= max(1e-6, float(heat.max()))
            heat_image = Image.fromarray(heat).resize((width, height), Image.Resampling.BILINEAR)
            importance = np.maximum(importance, 0.5 * np.asarray(heat_image))

        # 人脸：整张脸中等重要，五官最重要
        face_results = faces.results() or []
        boxes = []
        face_layer = Image.new("L", (width, height), 0)
        feature_layer = Image.new("L", (width, height), 0)
        face_draw = ImageDraw.Draw(face_layer)
        feature_draw = ImageDraw.Draw(feature_layer)
        for face in face_results:
            box = face.boundingBox()
            left = box.origin.x * width
            right = (box.origin.x + box.size.width) * width
            top = (1 - box.origin.y - box.size.height) * height
            bottom = (1 - box.origin.y) * height
            boxes.append((left, top, right, bottom))
            face_draw.ellipse((left, top - 0.1 * (bottom - top), right, bottom), fill=255)
            landmarks = face.landmarks()
            if landmarks is None:
                continue
            line = max(2, int(0.025 * (right - left)))
            for name in FEATURES:
                region = getattr(landmarks, name)()
                if region is None:
                    continue
                points = _region_points(region, width, height)
                if len(points) >= 3:
                    feature_draw.polygon(points, fill=255, outline=255, width=line)
                elif points:
                    x, y = points[0]
                    feature_draw.ellipse((x - line, y - line, x + line, y + line), fill=255)
        if face_results:
            radius = max(2, width // 150)
            feature_layer = feature_layer.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(radius))
            face_layer = face_layer.filter(ImageFilter.GaussianBlur(radius * 3))
            importance = np.maximum(importance, 0.6 * np.asarray(face_layer, dtype=np.float32) / 255)
            importance = np.maximum(importance, np.asarray(feature_layer, dtype=np.float32) / 255)

        # 主体：放大到图片大小的遮罩
        subject = None
        if foreground is not None and foreground.results():
            observation = foreground.results()[0]
            mask, _error = observation.generateScaledMaskForImageForInstances_fromRequestHandler_error_(
                observation.allInstances(), handler, None)
            if mask is not None:
                subject = np.clip(_buffer_to_array(mask), 0, 1)
                if subject.shape != (height, width):
                    subject = np.asarray(Image.fromarray(subject).resize((width, height)), dtype=np.float32)
                if subject.mean() < 0.01 or subject.mean() > 0.97:
                    subject = None          # 几乎没有主体，或者整张图都是主体，就当作没找到

        return Analysis(importance=np.clip(importance, 0, 1), subject=subject, faces=len(face_results)), boxes
