"""
导入照片时用的参数：和作品一起保存，以后可以在"属性"里查看。

记录是一个小字典（手机版 web/js/record.js 用同样的格式，也会跟着作品一起同步）：
    grid, colors                        滑块上选的格子数和颜色数
    style                               "smooth"、"clear" 或 "classic"
    strength                            平滑度或细节，0–100
    brightness, contrast, saturation    百分比，100 是不变
    clean, easy, ai, blur               开关
    crop                                裁剪后的宽和高（原图像素）；没有裁剪时是 None
    photo                               照片的宽和高
旧版本导入的作品没有记录。
"""

NUMBERS = {"grid": (1, 1024), "colors": (1, 256), "strength": (0, 100),
           "brightness": (0, 400), "contrast": (0, 400), "saturation": (0, 400)}
SWITCHES = ("clean", "easy", "ai", "blur")
STYLES = ("smooth", "clear", "classic")


def _size(value):
    """宽和高：两个正整数，不对就返回 None。"""
    if isinstance(value, (list, tuple)) and len(value) == 2 \
            and all(type(side) is int and 0 < side < 100_000 for side in value):
        return list(value)
    return None


def check(record):
    """只留下认识的、合理的内容（同步来的文件可能被改坏）。不是有效的记录时返回 None。"""
    if not isinstance(record, dict) or record.get("style") not in STYLES:
        return None
    result = {"style": record["style"]}
    for name, (low, high) in NUMBERS.items():
        value = record.get(name)
        if type(value) is not int or not low <= value <= high:
            return None
        result[name] = value
    for name in SWITCHES:
        result[name] = record.get(name) is True
    result["crop"], result["photo"] = _size(record.get("crop")), _size(record.get("photo"))
    return result


def rows(record, tr):
    """变成一行行要显示的 (名字, 内容)。tr 是取界面文字的函数。"""
    def size(value):
        return f"{value[0]} × {value[1]}"

    def switch(name):
        return tr("on" if record[name] else "off")

    result = []
    if record["photo"]:
        result.append((tr("info_photo"), size(record["photo"])))
    result += [(tr("info_crop"), size(record["crop"]) if record["crop"] else tr("reset_crop")),
               (tr("grid_size"), str(record["grid"])),
               (tr("color_count"), str(record["colors"])),
               (tr("info_style"), tr(f"style_{record['style']}"))]
    if record["style"] != "classic":
        result.append((tr("detail" if record["style"] == "clear" else "smoothness"), f"{record['strength']}%"))
    result += [(tr(name), f"{record[name]}%") for name in ("brightness", "contrast", "saturation")]
    result += [(tr("easy_fill"), switch("easy")), (tr("clean_stray"), switch("clean")),
               (tr("ai_assist"), switch("ai")), (tr("blur_background"), switch("blur"))]
    return result
