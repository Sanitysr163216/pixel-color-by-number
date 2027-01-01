"""
游戏逻辑的自动测试。运行方法：在项目文件夹里执行

    pytest
"""

from pathlib import Path

import numpy as np
from PIL import Image

from colornumber.core import audio, converter, export, library
from colornumber.core.game import ALLOW_WRONG, BLOCK_WRONG, Game, cells_on_line
from colornumber.core.picture import Picture
from colornumber.core.settings import Settings
from colornumber.core.storage import ProjectStore

RED, BLUE, GREEN = (255, 0, 0), (0, 0, 255), (0, 255, 0)


def small_picture():
    #  1 1 2
    #  2 1 2
    #  3 3 1
    return Picture(palette=[RED, BLUE, GREEN], numbers=[[1, 1, 2], [2, 1, 2], [3, 3, 1]])


def test_picture_round_trip():
    picture = small_picture()
    again = Picture.from_dict(picture.to_dict())
    assert again == picture
    assert (picture.width, picture.height, picture.color_count) == (3, 3, 3)


def test_paint_blocks_wrong_color():
    game = Game(small_picture(), wrong_mode=BLOCK_WRONG)
    assert game.remaining_count(1) == 4
    assert not game.paint(0, 2)          # 0 号格应该是 1 号
    assert game.paint(0, 1)
    assert game.remaining_count(1) == 3
    assert not game.paint(0, 1)          # 已经填对，不重复


def test_paint_allows_wrong_color_and_fix():
    game = Game(small_picture(), wrong_mode=ALLOW_WRONG)
    assert game.paint(0, 2)
    assert game.is_wrong(0)
    assert game.remaining_count(1) == 4
    assert game.paint(0, 1)
    assert game.is_correct(0)
    assert game.remaining_count(1) == 3


def test_stroke_and_undo():
    game = Game(small_picture())
    game.begin_stroke()
    game.paint(0, 1)
    game.paint(1, 1)
    game.end_stroke()
    game.begin_stroke()
    game.paint(2, 2)
    game.end_stroke()
    assert len(game.history) == 2
    assert sorted(game.undo()) == [2]
    assert game.painted[2] == 0
    assert sorted(game.undo()) == [0, 1]
    assert game.painted == [0] * 9
    assert game.undo() == []
    assert game.remaining_count(1) == 4


def test_empty_stroke_is_not_recorded():
    game = Game(small_picture())
    game.begin_stroke()
    game.paint(0, 3)                     # 被阻止，没有改动
    game.end_stroke()
    assert game.history == []


def test_magic_wand_fills_connected_region_only():
    game = Game(small_picture())
    changed = game.magic_wand(0, 1)      # 1 号区域：(0,0) (0,1) (1,1) 相连，(2,2) 不相连
    assert sorted(changed) == [0, 1, 4]
    assert game.remaining_count(1) == 1
    assert game.magic_wand(2, 1) == []   # 点的格子不是 1 号


def test_bucket_and_completion():
    game = Game(small_picture())
    for number in (1, 2, 3):
        game.bucket(number)
    assert game.is_complete()
    assert game.progress() == 1.0
    game.undo()
    assert not game.is_complete()


def test_next_unfinished_and_hint():
    game = Game(small_picture())
    game.bucket(2)
    assert game.next_unfinished_number(1) == 3
    assert game.next_unfinished_number(3) == 1
    assert game.find_hint(1, 2, 2) == 8  # 离 (2,2) 最近的 1 号格就是它自己
    assert game.find_hint(2, 0, 0) in (0, 1, 4, 6, 7, 8)   # 2 号填完，退而找其他


def test_replay_frames():
    game = Game(small_picture())
    for number in (1, 2, 3):
        game.bucket(number)
    frames = game.replay_frames(5)
    assert frames[0] == [0] * 9
    assert frames[-1] == game.painted
    assert len(frames) == 5


def test_cells_on_line():
    assert cells_on_line(0, 0, 0, 3) == [(0, 0), (0, 1), (0, 2), (0, 3)]
    line = cells_on_line(0, 0, 3, 3)
    assert line[0] == (0, 0) and line[-1] == (3, 3)
    assert len(cells_on_line(2, 2, 2, 2)) == 1


def test_converter_limits_colors_and_size():
    image = Image.new("RGB", (200, 100))
    for x in range(200):
        for y in range(100):
            image.putpixel((x, y), (x, y * 2, 128))
    picture = converter.convert(image, grid_size=32, color_count=8)
    assert picture.width == 32 and picture.height == 16
    assert picture.color_count <= 8
    used = set(picture.flat_numbers())
    assert used == set(range(1, picture.color_count + 1))


def test_classic_mode():
    image = Image.new("RGB", (200, 100))
    image.putdata([(x, y * 2, 128) for y in range(100) for x in range(200)])
    picture = converter.convert(image, grid_size=32, color_count=8, style="classic")
    assert (picture.width, picture.height) == (32, 16)
    assert picture.color_count <= 8
    assert set(picture.flat_numbers()) == set(range(1, picture.color_count + 1))


def test_fidelity():
    image = Image.new("RGB", (64, 64))
    image.putdata([(x * 4, y * 4, 128) for y in range(64) for x in range(64)])
    many = converter.fidelity(image, converter.convert(image, grid_size=16, color_count=32))
    few = converter.fidelity(image, converter.convert(image, grid_size=16, color_count=4))
    changed = converter.fidelity(image, converter.convert(image, grid_size=16, color_count=32, saturation=0.0))
    assert 0 <= few < many <= 100
    assert changed < many                       # 调整越多，还原度越低


def test_converter_crop():
    image = Image.new("RGB", (100, 100), "white")
    picture = converter.convert(image, grid_size=20, color_count=4, crop=(0, 0, 100, 50))
    assert (picture.width, picture.height) == (20, 10)


def test_library_pictures_are_valid():
    for key in library.LIBRARY:
        picture = library.load(key)
        widths = {len(row) for row in picture.numbers}
        assert len(widths) == 1, key
        assert set(picture.flat_numbers()) == set(range(1, picture.color_count + 1)), key
        assert len(set(picture.palette)) == picture.color_count, key   # 不能有两个号码同一种颜色


def test_library_categories_cover_every_picture():
    in_categories = [key for keys in library.CATEGORIES.values() for key in keys]
    assert sorted(in_categories) == sorted(library.LIBRARY)
    assert library.keys_in("all") == list(library.LIBRARY)


def test_storage_round_trip(tmp_path):
    store = ProjectStore(tmp_path)
    meta = store.create(small_picture(), "测试", "import")
    _, game = store.load(meta["id"], BLOCK_WRONG)
    game.bucket(1)
    store.save(meta, game)
    _, again = store.load(meta["id"], BLOCK_WRONG)
    assert again.painted == game.painted
    assert again.history == game.history
    assert store.list()[0]["progress"] > 0
    store.restart(meta["id"], BLOCK_WRONG)
    _, fresh = store.load(meta["id"], BLOCK_WRONG)
    assert fresh.painted == [0] * 9 and fresh.history == []
    store.delete(meta["id"])
    assert store.list() == []


def test_settings_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    assert Settings.load(path) == Settings()
    Settings(language="en", grid_limit=512).save(path)
    loaded = Settings.load(path)
    assert loaded.language == "en" and loaded.grid_limit == 512


def test_exports(tmp_path):
    game = Game(library.load("mushroom"))
    for number in range(1, game.picture.color_count + 1):
        game.bucket(number)
    export.export_png(game, tmp_path / "a.png")
    export.export_gif(game, tmp_path / "a.gif")
    export.export_mp4(game, tmp_path / "a.mp4")
    for name in ("a.png", "a.gif", "a.mp4"):
        assert (tmp_path / name).stat().st_size > 1000


def test_sound_effects(tmp_path):
    paths = audio.ensure_effects(tmp_path)
    assert len(paths["pop"]) == len(audio.POP_NOTES)
    for name in ("wrong", "color_done", "complete"):
        assert Path(paths[name]).stat().st_size > 1000


def test_music_track(tmp_path):
    track = audio.MUSIC_TRACKS[0]
    path = audio.ensure_music(tmp_path, track)
    import wave
    with wave.open(path) as file:
        seconds = file.getnframes() / file.getframerate()
    assert 40 < seconds < 150


def test_redo():
    game = Game(small_picture())
    game.bucket(1)
    painted = game.painted[:]
    game.undo()
    assert game.redo() and game.painted == painted
    assert game.redo() == []
    game.undo()
    game.paint(2, 2)          # 不在一笔里（没有 begin_stroke），不记录
    game.bucket(3)            # 新的一笔会清空重画
    assert game.redo() == []


def test_redo_survives_saving(tmp_path):
    store = ProjectStore(tmp_path)
    meta = store.create(small_picture(), "测试", "import")
    _, game = store.load(meta["id"], BLOCK_WRONG)
    game.bucket(1)
    painted = game.painted[:]
    game.undo()
    store.save(meta, game)
    _, again = store.load(meta["id"], BLOCK_WRONG)   # 关掉再打开，还能重画
    assert again.redo() and again.painted == painted


def test_fill_all_in_one_stroke():
    game = Game(small_picture())
    game.paint(0, 1)
    game.begin_stroke()
    for number in (1, 2, 3):
        game.fill_number(number)
    game.end_stroke()
    assert game.is_complete()
    game.undo()                       # 一次撤销全部撤回（开始前不在笔画里填的那格不算）
    assert game.total_remaining() == 8


def test_lab_round_trip():
    colors = np.array([[255, 0, 0], [12, 200, 90], [255, 255, 255], [0, 0, 0]])
    assert np.abs(converter.lab_to_rgb(converter.rgb_to_lab(colors)).astype(int) - colors).max() <= 1


def test_similar_color_pairs():
    assert converter.similar_color_pairs([(255, 0, 0), (250, 5, 5), (0, 0, 255)]) == 1
    assert converter.similar_color_pairs([(255, 0, 0), (0, 0, 255)]) == 0


def test_clean_keeps_contrasting_detail():
    # 一大片皮肤色里有一个黑点（像瞳孔）和一个几乎同色的点（像噪点）
    image = Image.new("RGB", (160, 160), (235, 190, 160))
    for x in range(70, 80):
        for y in range(70, 80):
            image.putpixel((x, y), (20, 15, 15))
    for x in range(20, 30):
        for y in range(20, 30):
            image.putpixel((x, y), (222, 178, 150))
    picture = converter.convert(image, grid_size=16, color_count=4, style="clear")
    numbers = picture.numbers
    assert numbers[7][7] != numbers[0][0]          # 清晰风格：黑点保留
    assert numbers[2][2] == numbers[0][0]          # 低对比的点被清理


def test_smooth_style_rounds_off_spikes():
    # 一块方形色块，右边伸出一个单格的尖角
    image = Image.new("RGB", (160, 160), (240, 240, 240))
    for x in range(40, 120):
        for y in range(40, 120):
            image.putpixel((x, y), (40, 90, 200))
    for x in range(120, 130):
        for y in range(70, 80):
            image.putpixel((x, y), (40, 90, 200))
    smooth = converter.convert(image, grid_size=16, color_count=4, style="smooth")
    clear = converter.convert(image, grid_size=16, color_count=4, style="clear", clean=False)
    assert clear.numbers[7][12] != clear.numbers[0][0]       # 清晰风格保留尖角
    assert smooth.numbers[7][12] == smooth.numbers[0][0]     # 平滑风格把尖角抹平
    assert smooth.numbers[7][7] != smooth.numbers[0][0]      # 色块本身还在


def test_recommend_color_count_for_simple_art():
    picture = library.load("mushroom")
    image = Image.new("RGB", (picture.width, picture.height))
    image.putdata([picture.color_of(n) for n in picture.flat_numbers()])
    image = image.resize((picture.width * 20, picture.height * 20), Image.Resampling.NEAREST)
    count = converter.recommend_color_count(image, grid_size=32, max_colors=36)
    assert 6 <= count <= 10                        # 这张图本来就是 8 种颜色


def test_detail_and_importance_options():
    image = Image.new("RGB", (120, 80))
    image.putdata([(x * 2, y * 3, 100) for y in range(80) for x in range(120)])
    importance = np.zeros((80, 120))
    importance[20:60, 30:90] = 1
    subject = np.zeros((80, 120))
    subject[10:70, 20:100] = 1
    for detail in (0.0, 1.0):
        picture = converter.convert(image, grid_size=30, color_count=8, detail=detail,
                                    importance=importance, subject=subject, simplify_background=True,
                                    crop=(10, 0, 110, 80))
        assert (picture.width, picture.height) == (30, 24)


def test_trackpad_event_handling():
    from colornumber.ui import mac_gestures
    if not mac_gestures.available():
        return
    import AppKit

    class FakeEvent:
        def __init__(self, kind, **values):
            self.kind, self.values = kind, values
        def type(self): return self.kind
        def magnification(self): return self.values.get("magnification", 0)
        def hasPreciseScrollingDeltas(self): return self.values.get("precise", False)
        def scrollingDeltaX(self): return self.values.get("dx", 0)
        def scrollingDeltaY(self): return self.values.get("dy", 0)
        def window(self): return None
        def modifierFlags(self): return self.values.get("flags", 0)
        def isDirectionInvertedFromDevice(self): return False

    class FakeCanvas:
        def __init__(self): self.calls = []
        def gesture_zoom(self, factor): self.calls.append(("zoom", factor))
        def gesture_pan(self, dx, dy): self.calls.append(("pan", dx, dy))

    canvas = FakeCanvas()
    pinch = FakeEvent(AppKit.NSEventTypeMagnify, magnification=0.1)
    assert mac_gestures.handle_event(pinch, lambda: canvas) is None
    swipe = FakeEvent(AppKit.NSEventTypeScrollWheel, precise=True, dx=3, dy=4)
    assert mac_gestures.handle_event(swipe, lambda: canvas) is None
    wheel = FakeEvent(AppKit.NSEventTypeScrollWheel, precise=False, dy=1)
    assert mac_gestures.handle_event(wheel, lambda: canvas) is wheel      # 鼠标滚轮交给 Kivy
    assert mac_gestures.handle_event(pinch, lambda: None) is pinch        # 不在画布上
    magic = FakeEvent(AppKit.NSEventTypeScrollWheel, precise=True, dy=10,
                      flags=AppKit.NSEventModifierFlagCommand)
    assert mac_gestures.handle_event(magic, lambda: canvas) is None      # Cmd + 滚动：缩放
    assert canvas.calls[:2] == [("zoom", 1.1), ("pan", 6.0, -8.0)]
    assert canvas.calls[2][0] == "zoom" and canvas.calls[2][1] > 1


def test_music_library(tmp_path):
    import subprocess
    from colornumber.core import music
    wav = tmp_path / "song.wav"
    audio.save_wav(audio.make_color_done(), wav, audio.EFFECT_RATE)
    library = music.MusicLibrary(tmp_path / "library")
    first = library.add(wav)
    assert first["name"] == "song" and Path(first["file"]).suffix == ".wav"
    ffmpeg = music._ffmpeg()
    if ffmpeg:
        m4a = tmp_path / "phone.m4a"
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "aac", str(m4a)], check=True)
        second = library.add(m4a)
        assert Path(second["file"]).suffix == ".ogg" and Path(second["file"]).stat().st_size > 1000
    assert [t["name"] for t in library.tracks()][0] == "song"
    library.remove(first["id"])
    assert all(t["id"] != first["id"] for t in library.tracks())
    assert not Path(first["file"]).exists()


def test_save_after_delete_is_ignored(tmp_path):
    store = ProjectStore(tmp_path)
    meta = store.create(small_picture(), "test", "import")
    _, game = store.load(meta["id"], BLOCK_WRONG)
    store.delete(meta["id"])
    store.save(meta, game)               # 不报错，也不会把作品"复活"
    assert store.list() == []


def test_project_name_follows_language():
    from colornumber.core.i18n import project_name
    meta = {"name": "橘猫", "source": "library:cat"}
    assert project_name(meta, "en") == "Ginger Cat"
    assert project_name({"name": "Ginger Cat", "source": "library:cat"}, "zh") == "橘猫"
    assert project_name({"name": "我家的猫", "source": "library:cat"}, "en") == "我家的猫"   # 改过的名字不变
    assert project_name({"name": "photo", "source": "import"}, "en") == "photo"


def test_smooth_style_keeps_small_contrasting_features():
    # 浅色皮肤上一个单格的深色点（像瞳孔）：平滑风格也要保留
    image = Image.new("RGB", (160, 160), (235, 190, 160))
    for x in range(70, 80):
        for y in range(70, 80):
            image.putpixel((x, y), (20, 15, 15))
    picture = converter.convert(image, grid_size=16, color_count=4, style="smooth")
    assert picture.numbers[7][7] != picture.numbers[0][0]


def test_version_number():
    import re
    import colornumber
    assert re.fullmatch(r"\d+\.\d+\.\d+", colornumber.__version__)


def test_interface_text_fills_key_names():
    from colornumber.core import i18n
    for key in i18n.STRINGS:
        for language in i18n.LANGUAGES:
            text = i18n.tr(key, language)
            assert "{cmd}" not in text and "{alt}" not in text and "{fullscreen}" not in text, key
    # 没有给出的占位符原样保留，不会出错
    assert i18n.tr("progress", "en") == "{percent}%"


def test_hidden_pictures_are_saved(tmp_path):
    path = tmp_path / "settings.json"
    settings = Settings()
    assert settings.hidden == [] and Settings().hidden is not settings.hidden   # 每份设置有自己的列表
    settings.hidden = ["library:cat", "project:abc"]
    settings.save(path)
    assert Settings.load(path).hidden == ["library:cat", "project:abc"]


def test_web_build_exports():
    """网页版的导出：图库数据完整，图标能转成 SVG。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_web", Path(__file__).parent.parent / "packaging" / "build_web.py")
    build_web = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_web)
    data = build_web.export_library()
    assert len(data["pictures"]) == len(library.LIBRARY)
    for picture in data["pictures"]:
        assert len(picture["numbers"]) == picture["width"] * picture["height"]
        assert max(picture["numbers"]) == len(picture["palette"])
        assert picture["category"] in data["categories"]
    svg = build_web.icon_svg(["#" * 12] + ["." * 12] * 11)
    assert svg.count("<rect") == 1 and 'width="12"' in svg


def test_builtin_artworks_have_complete_credits():
    """内置名画：每幅都有图片、中英文名字、授权和署名；台北故宫的必须用院方规定的署名格式。"""
    from colornumber.core import artworks
    entries = artworks.load()
    assert len(entries) >= 20
    for entry in entries:
        assert artworks.image_path(entry).exists(), entry["file"]
        for field in ("title", "artist", "date"):
            assert set(entry[field]) == {"zh", "en"}, (entry["file"], field)
        assert entry["title"]["zh"] and entry["title"]["en"] and entry["source"].startswith("https://")
        if entry["museum"] == "npm":
            assert entry["license"] == "CC BY 4.0"
            assert entry["credit"].endswith("國立故宮博物院，台北，CC BY 4.0 @ www.npm.gov.tw"), entry["file"]
        else:
            assert entry["museum"] == "met" and entry["license"] == "CC0"
            assert "The Metropolitan Museum of Art" in entry["credit"]
        with Image.open(artworks.image_path(entry)) as image:
            assert max(image.size) <= 1000


def test_web_page_uses_existing_texts_and_icons():
    """网页里用到的文字键和图标名字都要存在，不然手机上会显示出键的名字。"""
    import re
    from colornumber.core.i18n import STRINGS
    from colornumber.core.icon_art import ICONS
    web = Path(__file__).parent.parent / "web"
    html = (web / "index.html").read_text(encoding="utf-8")
    code = "".join(path.read_text(encoding="utf-8") for path in (web / "js").glob("*.js"))
    keys = re.findall(r'data-tr(?:-placeholder)?="(\w+)"', html) + re.findall(r'\btr\("(\w+)"', code)
    keys += re.findall(r'"data-tr": "(\w+)"', code)
    assert len(keys) > 50
    assert [key for key in keys if key not in STRINGS] == []
    icons = re.findall(r'data-icon="(\w+)"', html) + re.findall(r'iconName: "(\w+)"', code)
    assert [name for name in icons if name not in ICONS] == []


def test_anime_faces_add_to_existing_analysis(monkeypatch):
    from colornumber.core import anime, vision

    # 同一张脸的很多个框只留把握最大的一个，把握太低的不要
    boxes = np.array([[10, 10, 50, 50], [12, 11, 51, 50], [60, 10, 90, 40], [0, 60, 20, 80]])
    kept = anime.keep_best(boxes, np.array([0.7, 0.9, 0.6, 0.1]), 0.4)
    assert kept == [(12, 11, 51, 50), (60, 10, 90, 40)]

    def analysis():
        return vision.Analysis(np.full((100, 120), 0.2, dtype=np.float32), np.ones((100, 120)), 1)

    def check(apple, apple_boxes, found):
        monkeypatch.setattr(vision, "_APPLE", apple)
        monkeypatch.setattr(vision, "_analyze_apple", lambda image: (analysis(), apple_boxes))
        monkeypatch.setattr(anime, "available", lambda: True)
        monkeypatch.setattr(anime, "find_faces", found)
        return vision.analyze(Image.new("RGB", (120, 100)))

    face = anime.AnimeFace((70, 20, 110, 70), [[(75, 35), (87, 35), (87, 47), (75, 47)]])
    result = check(True, [(5, 20, 45, 70)], lambda image: [face])
    assert result.faces == 2 and result.subject is not None      # 原来的结果还在
    assert result.importance[41, 81] > 0.8                       # 眼睛最重要
    assert 0.4 < result.importance[60, 95] < 0.7                 # 脸中等重要
    assert abs(result.importance[90, 5] - 0.2) < 0.01            # 其他地方不变

    same = check(True, [(68, 20, 110, 72)], lambda image: [face])
    assert same.faces == 1 and same.importance.max() < 0.21      # 已经找到的脸以原来的为准

    def broken(image):
        raise RuntimeError
    assert check(True, [], broken).faces == 1                    # 动漫识别出错，原来的照用

    windows = check(False, [], lambda image: [face])             # Windows 上没有 Vision
    assert windows.faces == 1 and windows.subject is None
    assert windows.boxes == [face.box] and result.boxes == [(5, 20, 45, 70), face.box]


def test_head_crop_covers_the_head_and_stays_inside():
    from colornumber.core import vision

    small, big = (10, 5, 30, 25), (100, 100, 200, 180)
    crops = vision.head_crops([small, big], 300, 300)
    assert crops[0] == (55, 24, 245, 208)            # 最大的脸在最前面，上面留得最多
    assert crops[1][:2] == (1, 0)                    # 不会超出图片
    assert vision.head_crops([], 300, 300) == []


def test_web_recognition_matches_the_desktop_app(monkeypatch):
    """手机版分几步识别（模型由 JavaScript 运行），结果要和电脑版一次做完的一样。"""
    import json
    import sys
    from colornumber.core import anime, vision
    monkeypatch.syspath_prepend(str(Path(__file__).parent.parent / "web" / "py"))
    sys.modules.pop("web_convert", None)
    import web_convert

    image = Image.effect_noise((200, 160), 60).convert("RGB")

    def fake_model(path, pixels):
        assert pixels.dtype == np.float32
        if path == anime.LANDMARK_MODEL:
            assert pixels.shape == (1, 3, 256, 256)
            heat = np.zeros((1, 28, 64, 64), dtype=np.float32)
            heat[0, np.arange(28), 20 + np.arange(28), 30] = 0.9
            return [heat]
        outputs = []
        for step, _start, _unit in anime.FACE_LAYERS:
            rows, columns = pixels.shape[2] // step + 1, pixels.shape[3] // step + 1
            outputs += [np.zeros((1, 1, rows, columns), np.float32), np.ones((1, 4, rows, columns), np.float32)]
        outputs[4][0, 0, 5, 6] = 0.95                                       # 第 3 层的一格里有脸
        outputs[5][0, 2:] = -1
        return outputs

    monkeypatch.setattr(anime, "_run", fake_model)
    faces = anime.find_faces(image)
    assert [face.box for face in faces] == [(71, 55, 151, 135)]

    web_convert._image = image
    def send(array):                       # JavaScript 传来的是一串数字和形状
        return memoryview(array.tobytes()), list(array.shape)
    assert web_convert.face_input().flags["C_CONTIGUOUS"]         # JavaScript 直接读内存，顺序不能乱
    count = web_convert.read_boxes([send(array) for array in fake_model(anime.FACE_MODEL, web_convert.face_input())])
    for index in range(count):
        web_convert.read_face(index, [send(fake_model(anime.LANDMARK_MODEL, web_convert.landmark_input(index))[0])])
    assert web_convert.landmark_input(0).flags["C_CONTIGUOUS"]
    result = json.loads(web_convert.finish())
    desktop = vision.empty_analysis(image)
    vision.add_anime_faces(desktop, faces)
    assert result["faces"] == 1
    assert np.array_equal(web_convert._analysis.importance, desktop.importance)
    assert result["heads"] == [list(crop) for crop in vision.head_crops(desktop.boxes, 200, 160)]
    options = web_convert._options('{"use_ai": true, "grid_size": 20}')
    assert options["importance"] is web_convert._analysis.importance
    assert "importance" not in web_convert._options('{"use_ai": false}')


def test_anime_models_find_a_face():
    """用真正的模型在一幅内置名画里找脸（没有装 onnxruntime 时跳过）。"""
    import pytest
    pytest.importorskip("onnxruntime")
    from colornumber.core import anime, artworks
    faces = anime.find_faces(converter.load_image(artworks.FOLDER / "met-436819.jpg"))
    assert len(faces) == 1
    assert anime.overlap(faces[0].box, (199, 39, 263, 104)) > 0.7
    assert len(faces[0].features) == 6


def test_easy_fill_removes_fragments_and_lookalike_colors():
    rng = np.random.default_rng(3)
    small = rng.integers(0, 40, (128, 128, 3)) + np.linspace(40, 200, 128)[None, :, None]
    image = Image.fromarray(small.astype(np.uint8)).resize((512, 512), Image.Resampling.NEAREST)
    options = {"grid_size": 128, "color_count": 30, "style": "clear", "detail": 1.0}

    def smallest_and_count(picture):
        sizes = np.bincount(converter._regions(np.array(picture.numbers)).ravel())
        return sizes[sizes > 0].min(), (sizes > 0).sum()

    plain, easy = converter.convert(image, **options), converter.convert(image, easy=True, **options)
    assert smallest_and_count(easy)[1] < smallest_and_count(plain)[1] / 2
    assert (easy.width, easy.height) == (plain.width, plain.height)

    # 每一块连着的同色格子值相同，不相连的不同
    labels = np.array([[0, 0, 1], [1, 0, 1], [1, 1, 0]])
    assert converter._regions(labels).tolist() == [[0, 0, 2], [3, 0, 2], [3, 3, 8]]

    # 很像的颜色合并，留下用得多的那种；差别大的不动
    centers = np.array([[90.0, 0, 0], [86, 0, 0], [10, 0, 0]])
    assert converter._merge_similar(np.array([[0, 0, 0, 1, 2]]), centers, 7).tolist() == [[0, 0, 0, 0, 2]]

    # 碎块并进最接近的颜色；显眼的小块够大就保留，AI 找到的脸里也多保留
    centers = np.array([[90.0, 0, 0], [80, 0, 0], [10, 0, 0]])
    labels = np.zeros((20, 20), dtype=int)
    labels[2, 2:5] = 1                  # 3 格，不显眼
    labels[10, 2:5] = 2                 # 3 格，很显眼
    labels[15, 15] = 2                  # 1 格
    face = np.zeros((20, 20), dtype=bool)
    merged = converter._merge_small(labels, centers, 12, face)
    assert merged[2, 3] == 0 and merged[10, 3] == 2 and merged[15, 15] == 0
    face[:5] = True
    assert converter._merge_small(labels, centers, 12, face)[2, 3] == 1


RECORD = {"grid": 96, "colors": 24, "style": "smooth", "strength": 50, "brightness": 110, "contrast": 100,
          "saturation": 120, "clean": True, "easy": True, "ai": False, "blur": False,
          "crop": [348, 392], "photo": [568, 1024]}


def test_import_settings_are_kept_with_the_work(tmp_path):
    from colornumber.core import import_record
    from colornumber.core.i18n import tr
    store = ProjectStore(tmp_path)
    meta = store.create(library.load("mushroom"), "photo", "import", RECORD)
    store.rename(meta["id"], "new name")
    store.restart(meta["id"], "block")
    assert store.info(meta["id"])[4] == RECORD
    rows = dict(import_record.rows(RECORD, lambda key: tr(key, "en")))
    assert rows["Crop"] == "348 × 392" and rows["Brightness"] == "110%" and rows["Easy fill"] == "On"
    assert store.info(store.create(library.load("mushroom"), "old", "import")["id"])[4] is None
    for broken in (None, [], {}, {**RECORD, "style": "x"}, {**RECORD, "grid": "96"}, {**RECORD, "colors": -1}):
        assert import_record.check(broken) is None


def test_phone_icon_has_no_black_border(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_web", Path(__file__).parent.parent / "packaging" / "build_web.py")
    build_web = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_web)
    build_web.app_icons(tmp_path)
    for name, size in (("apple-touch-icon", 180), ("icon-192", 192), ("icon-512", 512)):
        with Image.open(tmp_path / f"{name}.png") as icon:
            assert icon.mode == "RGB" and icon.size == (size, size)      # 没有透明的部分
            assert min(icon.getpixel((0, 0))) > 150


def test_thin_lines_stay_in_one_piece():
    from PIL import ImageDraw
    # 先画大再缩小，线的边缘是柔和的，和真实图片一样
    image = Image.new("RGB", (3840, 3840), (245, 245, 245))
    draw = ImageDraw.Draw(image)
    draw.rectangle((2000, 0, 3840, 3840), fill=(60, 60, 80))
    draw.line((160, 480, 1760, 2480), fill=(215, 30, 80), width=36)                      # 斜线
    draw.arc((2142, 1182, 3618, 3218), 180, 360, fill=(250, 110, 140), width=36)         # 弧线
    image = image.resize((960, 960), Image.Resampling.BOX)
    for grid in (48, 96):
        for easy in (False, True):
            picture = converter.convert(image, grid_size=grid, color_count=16, style="smooth", easy=easy)
            labels = np.array(picture.numbers) - 1
            red = converter.rgb_to_lab(picture.palette)[:, 1] > 15      # 线的颜色偏红，背景不偏
            regions = converter._regions(np.where(red[labels], 1, 0))
            for half in (slice(0, grid // 2), slice(grid * 25 // 48 + 1, grid)):
                on = red[labels[:, half]]
                pieces = np.unique(regions[:, half][on])
                assert len(pieces) == 1, (grid, easy, half, len(pieces))      # 上下左右连成一条
                assert grid * 0.4 < on.sum() < grid * 1.4, (grid, easy, on.sum())     # 没有变粗

    # 两块颜色的交界、纯色和很小的图都不算线
    edge = np.zeros((40, 40, 3))
    edge[:, 20:] = 60
    assert converter._find_lines(edge)[1] == 0
    for shape in ((1, 16, 3), (1, 1, 3), (16, 2, 3)):
        assert converter._find_lines(np.zeros(shape))[1] == 0

    # 短而弯的深色小块（头发的阴影）不算线，同样长的直线算
    hook = np.full((40, 40, 3), (90.0, 0, 0))
    hook[10:19, 20] = hook[10, 20:25] = hook[18, 16:21] = (50, 6, 6)
    assert converter._find_lines(hook)[1] == 0
    straight = np.full((40, 40, 3), (90.0, 0, 0))
    straight[10:19, 20] = (50, 6, 6)
    assert converter._find_lines(straight)[1] == 1

    # 两种不同色调的深色线头尾相接，是两条线，不会连成一种颜色
    two = np.full((40, 40, 3), (90.0, 0, 0))
    two[2:20, 20], two[20:38, 20] = (50, 12, 12), (50, 0, -12)
    found, count, _ = converter._find_lines(two)
    assert count == 2 and found[5, 20] != found[30, 20]


def test_easy_fill_uses_spare_colors_only_when_many_are_left():
    # 发黄的纸上有一些淡淡的形状：颜色都很接近，合并后会空出很多
    rng = np.random.default_rng(3)
    lab = np.full((960, 960, 3), (60.0, 8.0, 24.0)) + rng.normal(0, 1, (960, 960, 1))
    lab[200:500, 200:420] = (50, 6, 20)
    lab[560:800, 120:360] = (57, 18, 24)
    lab[300:640, 600:800] = (66, 5, 16)
    image = Image.fromarray(converter.lab_to_rgb(lab))
    picture = converter.convert(image, grid_size=48, color_count=16, easy=True)
    assert len(picture.palette) >= 4                                   # 每个形状都看得见
    assert converter.similar_color_pairs(picture.palette, 6.5) == 0    # 颜色都分得清
    assert len(picture.palette) <= 16

    # 颜色够用的图不动
    points = rng.uniform((10, -60, -60), (95, 60, 60), (4000, 3))
    weights = np.ones(len(points))
    centers = converter._palette(points, weights, 16)
    assert converter._use_spare_colors(points, weights, centers, 16) is centers
