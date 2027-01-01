"""
同步的测试：电脑（core/sync.py）和手机（web/js/sync.js，在 Node 里运行）通过假 GitHub 互相同步。
每个测试都跑两遍：另一台设备是电脑，以及另一台设备是手机。
"""

import json
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

from colornumber.core.game import Game
from colornumber.core.picture import Picture
from colornumber.core.storage import ProjectStore
from colornumber.core.sync import Sync, SyncError, unpack

sys.path.insert(0, str(Path(__file__).parent))
from fake_github import TOKEN, FakeGitHub  # noqa: E402

NODE = shutil.which("node")
PICTURE = Picture(palette=[(255, 0, 0), (0, 0, 255)], numbers=[[1, 1, 2], [2, 1, 2]])


class Computer:
    def __init__(self, folder, api):
        self.store = ProjectStore(folder / "projects")
        self.sync = Sync(self.store, folder / "sync.json", api)

    def connect(self, token=TOKEN):
        self.sync.connect(token)

    def run(self, **options):
        return self.sync.run(**options)

    def add(self, name, source="import", record=None):
        return self.store.create(PICTURE, name, source, record)["id"]

    def records(self):
        return {meta["name"]: meta.get("import") for meta in self.store.list()}

    def _meta(self, name):
        return next(meta for meta in self.store.list() if meta["name"] == name)

    def paint(self, name, cells):
        time.sleep(0.01)                        # 保证修改时间比之前的晚
        meta, game = self.store.load(self._meta(name)["id"], "allow")
        game.begin_stroke()
        for idx, value in cells.items():
            game._set(idx, value)
        game.end_stroke()
        self.store.save(meta, game)

    def delete(self, name):
        project_id = self._meta(name)["id"]
        self.store.delete(project_id)
        self.sync.mark_deleted(project_id)

    def works(self):
        return {meta["name"]: self.store.load(meta["id"], "allow")[1].painted for meta in self.store.list()}


class Phone:
    def __init__(self, folder, api):
        self.file, self.api, self.count = folder / "phone.json", api, 0

    def _call(self, *args):
        script = Path(__file__).parent / "sync_device.mjs"
        done = subprocess.run([NODE, script, self.file, self.api, *args], capture_output=True, encoding="utf-8")
        assert done.returncode == 0, done.stderr
        answer = json.loads(done.stdout)
        if "error" in answer:
            raise SyncError(answer["error"])
        return answer

    def connect(self, token=TOKEN):
        self._call("connect", token)

    def run(self):
        return self._call("sync")

    def add(self, name, source="import", record=None):
        self.count += 1
        now = time.time() * 1000
        self._call("add", json.dumps({
            "id": f"web{self.count}", "name": name, "source": source, "created": now, "updated": now,
            "picture": {**PICTURE.to_dict(), "height": 2}, "progress": {"painted": [0] * 6, "history": [], "redo": []},
            "completed": False, "ratio": 0, **({"import": record} if record else {})}))

    def records(self):
        return {work["name"]: work.get("import") for work in self._call("list")["projects"]}

    def paint(self, name, cells):
        time.sleep(0.01)
        self._call("paint", name, ",".join(f"{i}={v}" for i, v in cells.items()), str(time.time() * 1000))

    def delete(self, name):
        self._call("delete", name)

    def works(self):
        return {work["name"]: work["progress"]["painted"] for work in self._call("list")["projects"]}


@pytest.fixture
def github():
    fake = FakeGitHub().start()
    yield fake
    fake.stop()


@pytest.fixture(params=["computer", "phone"])
def devices(request, github, tmp_path):
    """两台已经连接好的设备：第一台是电脑，第二台是电脑或手机。"""
    if request.param == "phone" and not NODE:
        pytest.skip("Node is not installed")
    folders = [tmp_path / "first", tmp_path / "second"]
    for folder in folders:
        folder.mkdir()
    first = Computer(folders[0], github.url)
    second = (Computer if request.param == "computer" else Phone)(folders[1], github.url)
    first.connect()
    second.connect()
    return first, second


def both(devices):
    """两台设备轮流同步，直到都拿到对方的改动。"""
    first, second = devices
    for device in (first, second, first, second):
        device.run()


def test_works_travel_both_ways(devices):
    first, second = devices
    first.add("来自电脑")
    first.paint("来自电脑", {0: 1})
    second.add("来自手机")
    second.paint("来自手机", {2: 2})
    both(devices)
    assert first.works() == second.works() == {"来自电脑": [1, 0, 0, 0, 0, 0], "来自手机": [0, 0, 2, 0, 0, 0]}
    second.paint("来自电脑", {1: 1})             # 在另一台设备上接着填
    both(devices)
    assert first.works()["来自电脑"] == [1, 1, 0, 0, 0, 0]


def test_nothing_is_uploaded_when_nothing_changed(devices, github):
    first, _second = devices
    first.add("A")
    both(devices)
    count = len(github.writes)
    both(devices)
    assert len(github.writes) == count


def test_conflict_keeps_the_newest_and_a_copy(devices):
    first, second = devices
    first.add("A")
    both(devices)
    first.paint("A", {0: 1})
    second.paint("A", {1: 1})                  # 后填的
    both(devices)
    assert first.works() == second.works() == {"A": [0, 1, 0, 0, 0, 0], "A (copy)": [1, 0, 0, 0, 0, 0]}


def test_conflict_without_loss_makes_no_copy(devices):
    first, second = devices
    first.add("A")
    both(devices)
    first.paint("A", {0: 1, 1: 1})
    second.paint("A", {0: 1})                  # 后填的，但另一边已经包含了它
    both(devices)
    assert first.works() == second.works() == {"A": [1, 1, 0, 0, 0, 0]}


def test_library_picture_is_one_work(devices):
    first, second = devices
    first.add("Mushroom", "library:mushroom")
    first.paint("Mushroom", {0: 1})
    first.run()
    second.add("Mushroom", "library:mushroom")     # 另一台设备只是打开看了一下
    both(devices)
    assert first.works() == second.works() == {"Mushroom": [1, 0, 0, 0, 0, 0]}


def test_untouched_library_picture_is_not_uploaded(devices, github):
    devices[1].add("Mushroom", "library:mushroom")
    both(devices)
    assert github.writes == ["README.md"] and devices[0].works() == {}


def test_delete_travels_and_can_start_again(devices):
    for source in ("import", "library:mushroom"):
        for deleter in devices:
            devices[0].add("A", source)
            devices[0].paint("A", {0: 1})
            both(devices)
            deleter.delete("A")
            both(devices)
            assert devices[0].works() == devices[1].works() == {}


def test_painting_beats_deleting(devices):
    first, second = devices
    first.add("A")
    both(devices)
    for deleter, painter in ((first, second), (second, first)):
        deleter.delete("A")
        painter.paint("A", {0: 1, 2: 2} if painter is second else {1: 1})
        both(devices)
        assert first.works() == second.works() and "A" in first.works()


def test_lost_files_never_delete_works(devices, github):
    """仓库被清空、或者 GitHub 给了旧列表时，本机的作品不能丢，也不能退回旧进度。"""
    first, second = devices
    first.add("A")
    both(devices)
    old = github.listing()
    first.paint("A", {0: 1})
    both(devices)
    for stale in (old, []):
        github.stale = stale
        for device in devices:
            device.run()
        github.stale = None
        both(devices)
        assert first.works() == second.works() == {"A": [1, 0, 0, 0, 0, 0]}
    github.files.clear()
    both(devices)
    assert first.works() == second.works() == {"A": [1, 0, 0, 0, 0, 0]}


def test_broken_file_is_skipped(devices, github):
    first, second = devices
    first.add("A")
    both(devices)
    github.files["works/bad.json.gz"] = b"not a work"
    github.blobs[github.sha(b"not a work")] = b"not a work"
    first.paint("A", {0: 1})
    both(devices)
    assert second.works() == {"A": [1, 0, 0, 0, 0, 0]}
    assert first.run()["failed"] == second.run()["failed"] == 1


def test_connect_problems(devices, github):
    for device in devices:
        for setting, value, code in (("private", False, "public"), ("exists", False, "repo"),
                                     ("writable", False, "permission")):
            good = getattr(github, setting)
            setattr(github, setting, value)
            with pytest.raises(SyncError) as error:
                device.connect()
            assert error.value.code == code
            setattr(github, setting, good)
        for token in ("github_pat_wrong_0123456789", "short", "有中文的密钥有中文的密钥有中文的密钥"):
            with pytest.raises(SyncError) as error:
                device.connect(token)
            assert error.value.code == "token"


def test_open_work_waits_for_the_screen(github, tmp_path):
    devices = []
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        devices.append(Computer(tmp_path / name, github.url))
        devices[-1].connect()
    first, second = devices
    first.add("A")
    both(devices)
    second.paint("A", {0: 1})
    second.run()
    result = first.run(is_open=lambda _id: True)
    assert first.works() == {"A": [0] * 6} and len(result["waiting"]) == 1
    assert first.sync.finish(result["waiting"][0])
    assert first.works() == {"A": [1, 0, 0, 0, 0, 0]}
    assert not first.sync.finish({**result["waiting"][0], "seen": 1})      # 刚被改过：不写


def test_history_and_state_file(github, tmp_path):
    computer = Computer(tmp_path, github.url)
    computer.connect()
    computer.add("A")
    computer.paint("A", {0: 1})
    computer.run()
    name = next(name for name in github.files if name.startswith("works/"))
    work = unpack(github.files[name])
    assert work["progress"]["history"] == [[0, 0, 1]] and Game(PICTURE, work["progress"]["painted"]).is_correct(0)
    if sys.platform != "win32":
        assert stat.S_IMODE((tmp_path / "sync.json").stat().st_mode) == 0o600      # 密钥别人读不到
    assert TOKEN not in str(github.files)
    computer.sync.disconnect()
    assert TOKEN not in (tmp_path / "sync.json").read_text() and len(computer.works()) == 1


def test_import_settings_travel(devices, github):
    """导入参数跟着作品同步；旧版本的设备传来的没有参数时，留着本机的。"""
    record = {"grid": 96, "colors": 24, "style": "clear", "strength": 50, "brightness": 110, "contrast": 100,
              "saturation": 120, "clean": True, "easy": True, "ai": False, "blur": False,
              "crop": None, "photo": [568, 1024]}
    first, second = devices
    first.add("a", record=record)
    second.add("b", record=record)
    first.run(), second.run(), first.run()
    assert first.records() == second.records() == {"a": record, "b": record}

    store = first.store
    project_id = next(meta["id"] for meta in store.list() if meta["name"] == "a")
    work = store.export_work(project_id)
    work.pop("import")
    store.import_work(project_id, work)
    assert first.records()["a"] == record
