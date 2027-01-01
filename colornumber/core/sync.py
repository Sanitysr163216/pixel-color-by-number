"""
用 GitHub 账号同步作品：手机和电脑都连到同一个"私密仓库"（private repository）。

仓库里每个作品是一个文件 works/<键>.json.gz（压缩过的 JSON）。
GitHub 给每个文件一个 sha（内容的"指纹"），内容变了 sha 就会变，所以：

- 仓库里的 sha 和上次同步时不一样  →  另一台设备改过
- 本机作品的内容和上次同步时不一样  →  这台设备改过
- 两边都改过  →  见 pick_winner()：不会丢掉任何一边的进度

手机版的 web/js/sync.js 用的是同样的规则和文件格式，改这里时那边也要一起改。
这里只负责联网和存档，不涉及界面；联网比较慢，界面那边会放到后台线程里调用。
"""

import base64
import gzip
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from colornumber.core import import_record
from colornumber.core.online import _ssl_context

API = "https://api.github.com"
REPO = "color-number-sync"          # 仓库的名字，两台设备要一样
FOLDER = "works"
SUFFIX = ".json.gz"
TIMEOUT = 20                        # 秒
MAX_CELLS = 1024 * 1024             # 比这还大的图不是这个游戏做出来的
KEY_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
README = ("# Color Number sync\n\nYour Color Number works are stored here by the game. "
          "Keep this repository private.\n")


class SyncError(Exception):
    """同步失败。code 是原因，界面按它显示文字：sync_error_<code>。"""

    def __init__(self, code, detail=""):
        super().__init__(f"{code} {detail}".strip())
        self.code = code


class Conflict(Exception):
    """上传时发现文件刚被另一台设备改过：这次跳过，下次同步再处理。"""


# ---------------------------------------------------------------------------
# 和 GitHub 通信
# ---------------------------------------------------------------------------

class GitHub:
    def __init__(self, token, login=None, api=API):
        self.token = token
        self.login = login
        self.api = api

    def _request(self, method, path, body=None, raw=False):
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
            "User-Agent": "ColorNumber",
        }
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.api + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT, context=_ssl_context()) as response:
                answer = response.read()
            return answer if raw else json.loads(answer)
        except urllib.error.HTTPError as error:
            codes = {401: "token", 403: "permission", 404: "missing", 429: "busy"}
            if error.code == 403 and error.headers.get("x-ratelimit-remaining") == "0":
                raise SyncError("busy") from error
            if method == "PUT" and error.code in (409, 422):
                raise Conflict() from error
            raise SyncError(codes.get(error.code, "server"), f"HTTP {error.code}") from error
        except (OSError, ValueError) as error:      # 没有网络、超时、收到的不是 JSON……
            raise SyncError("offline", str(error)) from error

    def _repo(self, path=""):
        return f"/repos/{urllib.parse.quote(self.login)}/{REPO}{path}"

    def connect(self):
        """检查密钥和仓库能不能用，返回用户名。仓库必须是私密的：里面可能有用照片做的作品。"""
        self.login = self._request("GET", "/user")["login"]
        try:
            info = self._request("GET", self._repo())
        except SyncError as error:
            raise SyncError("repo") if error.code == "missing" else error
        if not info.get("private"):
            raise SyncError("public")
        try:                                        # 放一个说明文件，顺便确认有写入的权限
            self.put_file("README.md", README.encode("utf-8"), None, "Set up Color Number sync")
        except Conflict:
            pass                                    # 已经有了
        except SyncError as error:
            raise SyncError("permission") if error.code == "missing" else error
        return self.login

    def list_works(self):
        """返回 {键: sha}。"""
        try:
            entries = self._request("GET", self._repo(f"/contents/{FOLDER}"))
        except SyncError as error:
            if error.code != "missing":
                raise
            self._check_repo()                      # 分清楚是"还没有作品"还是"仓库不见了"
            return {}
        works = {}
        for entry in entries:
            key = entry["name"].removesuffix(SUFFIX)
            if entry["type"] == "file" and entry["name"].endswith(SUFFIX) and KEY_PATTERN.match(key):
                works[key] = entry["sha"]
        return works

    def _check_repo(self):
        try:
            self._request("GET", self._repo())
        except SyncError as error:
            raise SyncError("repo") if error.code == "missing" else error

    def get_work(self, sha):
        return unpack(self._request("GET", self._repo(f"/git/blobs/{sha}"), raw=True))

    def put_work(self, key, work, sha):
        message = f"Delete {key}" if work.get("deleted") else f"Update {key}"
        return self.put_file(f"{FOLDER}/{key}{SUFFIX}", pack(work), sha, message)

    def put_file(self, path, data, sha, message):
        """上传一个文件，返回新的 sha。sha 参数是它原来的 sha；新文件是 None。"""
        body = {"message": message, "content": base64.b64encode(data).decode("ascii")}
        if sha:
            body["sha"] = sha
        return self._request("PUT", self._repo(f"/contents/{path}"), body)["content"]["sha"]


# ---------------------------------------------------------------------------
# 作品的格式
# ---------------------------------------------------------------------------

def pack(work):
    text = json.dumps(work, ensure_ascii=False, separators=(",", ":"))
    return gzip.compress(text.encode("utf-8"), mtime=0)


def unpack(data):
    """读出一个作品。内容不对（比如文件被手动改坏了）时返回 None。"""
    try:
        work = json.loads(gzip.decompress(data))
        if work.get("deleted"):
            return {"deleted": True, "updated": float(work["updated"])}
        picture, progress = work["picture"], work["progress"]
        numbers, palette, painted = picture["numbers"], picture["palette"], progress["painted"]
        size, colors = len(numbers), len(palette)
        good = (isinstance(work["name"], str) and isinstance(work["source"], str)
                and 0 < size <= MAX_CELLS and picture["width"] > 0 and size % picture["width"] == 0
                and len(painted) == size
                and all(len(color) == 3 and all(0 <= part <= 255 for part in color) for color in palette)
                and all(type(n) is int and 1 <= n <= colors for n in numbers)
                and all(type(n) is int and 0 <= n <= colors for n in painted))
        if not good:
            return None
        for name in ("history", "redo"):
            strokes = progress.get(name) or []
            fits = all(len(stroke) % 3 == 0 and all(0 <= idx < size for idx in stroke[::3])
                       and all(0 <= value <= colors for value in stroke[1::3] + stroke[2::3])
                       for stroke in strokes)
            progress[name] = strokes if fits else []     # 撤销记录坏了就不要了，作品本身还能用
        work["updated"] = float(work["updated"])
        work["created"] = float(work["created"])
        record = import_record.check(work.pop("import", None))
        if record:
            work["import"] = record
        return work
    except (OSError, EOFError, ValueError, KeyError, TypeError, AttributeError):
        return None


def fingerprint(work):
    """作品内容的指纹：名字、图和填色进度都没变，指纹就不变。"""
    picture = work["picture"]
    content = [work["name"], picture["width"], [list(color) for color in picture["palette"]],
               picture["numbers"], work["progress"]["painted"]]
    return hashlib.sha256(json.dumps(content, separators=(",", ":")).encode("utf-8")).hexdigest()


def contains(big, small):
    """small 里填过的每一格，big 里也填了同样的颜色：那么只留 big 什么都不会丢。"""
    if big["picture"]["numbers"] != small["picture"]["numbers"]:
        return False
    return all(b == a or b == 0 for a, b in zip(big["progress"]["painted"], small["progress"]["painted"]))


def pick_winner(local, remote):
    """
    两边都改过同一个作品时留哪一个。返回 (留下的是 "local" 还是 "remote", 另一份要不要存成副本)。
    一边的进度包含另一边时留多的那份；否则留最近填过的，另一份存成副本。
    """
    if contains(remote, local):
        return "remote", False
    if contains(local, remote):
        return "local", False
    return ("local" if local["updated"] >= remote["updated"] else "remote"), True


# ---------------------------------------------------------------------------
# 同步
# ---------------------------------------------------------------------------

class Sync:
    """
    store 是 ProjectStore。state_path 是记录密钥和上次同步情况的文件：
    works 里每个键对应 {sha, updated, print（指纹）, local（本机作品编号）, seen（本机修改时间）, ...}
    """

    def __init__(self, store, state_path, api=API):
        self.store = store
        self.path = Path(state_path)
        self.api = api
        self.lock = threading.RLock()       # 保护 state：界面和后台线程都会改它
        self.running = threading.Lock()     # 同一时间只同步一次
        self.state = {"token": "", "login": "", "last": 0, "works": {}}
        try:
            self.state.update(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass

    @property
    def connected(self):
        return bool(self.state["token"])

    @property
    def login(self):
        return self.state["login"]

    @property
    def last(self):
        return self.state["last"]

    def _save_state(self):
        with self.lock:
            temp = self.path.with_suffix(".tmp")
            temp.unlink(missing_ok=True)
            # 里面有密钥，所以只让自己的用户能读（0o600；Windows 上用户文件夹本来就是这样）
            with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
                json.dump(self.state, file)
            temp.replace(self.path)

    def connect(self, token):
        """第一次连接。密钥或仓库有问题时抛出 SyncError。"""
        token = token.strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{20,255}", token):
            raise SyncError("token")
        login = GitHub(token, api=self.api).connect()
        with self.running, self.lock:
            self.state = {"token": token, "login": login, "last": 0, "works": {}}
            self._save_state()

    def disconnect(self):
        """忘掉密钥。两边的作品都留着。"""
        with self.lock:
            self.state = {"token": "", "login": "", "last": 0, "works": {}}
            self._save_state()

    def mark_deleted(self, project_id):
        """玩家删除了一个作品：记下来，下次同步时在仓库里也标成已删除。"""
        with self.lock:
            for entry in self.state["works"].values():
                if entry.get("local") == project_id:
                    entry["local"] = None
                    entry["delete"] = True
                    self._save_state()

    def has_changes(self):
        """本机有没有还没上传的改动。"""
        with self.lock:
            works = self.state["works"]
            seen = {entry.get("local"): entry.get("seen") for entry in works.values()}
            return any(entry.get("delete") for entry in works.values()) or any(
                seen.get(meta["id"]) != meta["updated"] and (meta["id"] in seen or meta["progress"] > 0)
                for meta in self.store.list())

    def _local_keys(self, works):
        """给每个本机作品找到它在仓库里的键，返回 {键: meta}。"""
        ids = {meta["id"] for meta in self.store.list()}
        known = {entry["local"]: key for key, entry in works.items() if entry.get("local") in ids}
        keys = {}
        for meta in self.store.list():              # 最近填过的在前面
            key = known.get(meta["id"])
            if key is None:
                key = meta["id"]
                if meta["source"].startswith("library:"):
                    # 内置图在两台设备上编号不同，但应该当成同一个作品，所以用图的名字做键
                    shared = "library-" + meta["source"].split(":", 1)[1]
                    if shared not in known.values() and shared not in keys:
                        key = shared
            if KEY_PATTERN.match(key):
                keys[key] = meta
        return keys

    def run(self, is_open=lambda project_id: False, copy_name="{name} (copy)"):
        """
        同步一次。返回 {"changed": 本机作品有没有变, "waiting": [...], "failed": 没同步成的数量}。
        正开着的作品不在这里替换，放进 waiting，由界面检查后调用 finish()。
        """
        with self.running:
            result = self._run_once(is_open, copy_name)
            if result.pop("copied", False):         # 刚存了副本：马上再来一轮，把它也传上去
                again = self._run_once(is_open, copy_name)
                result.update(waiting=again["waiting"], failed=again["failed"])
            return result

    def _run_once(self, is_open, copy_name):
        with self.lock:
            token, login, state = self.state["token"], self.state["login"], self.state
        result = {"changed": False, "waiting": [], "failed": 0}
        if not token:
            return result
        github = GitHub(token, login, self.api)
        remote = github.list_works()
        local = self._local_keys(state["works"])
        for key in sorted({*remote, *local, *(k for k, e in state["works"].items() if e.get("delete"))}):
            if self.state is not state:         # 同步到一半时断开了连接
                return result
            try:
                self._sync_one(github, state["works"], key, local.get(key), remote.get(key),
                               is_open, copy_name, result)
            except Conflict:
                result["failed"] += 1
            except FileNotFoundError:
                pass                            # 刚好在这时候被玩家删除了
            finally:
                with self.lock:
                    if self.state is state:
                        self._save_state()
        with self.lock:
            if self.state is state:
                state["last"] = time.time()
                self._save_state()
        return result

    def _sync_one(self, github, works, key, meta, sha, is_open, copy_name, result):
        entry = works.get(key)
        remote_changed = sha is not None and (entry is None or entry["sha"] != sha)

        if meta is None:
            if entry and entry.get("delete") and not remote_changed:
                if sha is not None:
                    updated = self._next_time(entry, time.time() * 1000)
                    new_sha = github.put_work(key, {"format": 1, "deleted": True, "updated": updated}, sha)
                    works[key] = {"sha": new_sha, "updated": updated, "deleted": True, "local": None}
                else:
                    del works[key]
                return
            if sha is None or (entry and entry.get("deleted") and not remote_changed):
                return
            work = github.get_work(sha)
            if work is None:
                result["failed"] += 1
            elif entry and work["updated"] < entry["updated"]:
                pass                                # GitHub 给的是还没刷新的旧列表，下次再看
            elif work.get("deleted"):
                works[key] = {"sha": sha, "updated": work["updated"], "deleted": True, "local": None}
            else:
                new_id = key if not key.startswith("library-") and not self.store.exists(key) else uuid.uuid4().hex[:12]
                self._write(works, key, sha, work, new_id, None)
                result["changed"] = True
            return

        # 修改时间没变就不用打开文件比较内容
        same = entry is not None and not entry.get("deleted")
        if same and entry.get("seen") == meta["updated"] and not remote_changed and sha is not None:
            return
        mine = self.store.export_work(meta["id"])
        mine_print = fingerprint(mine)
        local_changed = not same or entry["print"] != mine_print

        if not remote_changed:
            if sha is not None and not local_changed:
                entry.update(seen=mine["seen"], local=meta["id"])
                entry.pop("delete", None)
                return
            if not same and meta["source"].startswith("library:") \
                    and not any(mine["progress"]["painted"]):
                return                              # 只是打开看了一下的内置图，不用上传
            self._upload(github, works, key, sha, mine, mine_print)
            return

        theirs = github.get_work(sha)
        if theirs is None:
            result["failed"] += 1
            return
        if same and theirs["updated"] < entry["updated"]:
            return
        if theirs.get("deleted"):
            if local_changed:
                self._upload(github, works, key, sha, mine, mine_print, theirs["updated"])   # 删除之后又填过：留着
            elif not is_open(meta["id"]):
                with self.store.lock:
                    if self.store.updated(meta["id"]) != mine["seen"]:
                        return
                    self.store.delete(meta["id"])
                works[key] = {"sha": sha, "updated": theirs["updated"], "deleted": True, "local": None}
                result["changed"] = True
            return
        if fingerprint(theirs) == mine_print:
            works[key] = self._entry(sha, theirs, mine_print, meta["id"], mine["seen"])
            return
        if not local_changed:
            winner, copy = "remote", False
        else:
            winner, copy = pick_winner(mine, theirs)
        if winner == "remote":
            if is_open(meta["id"]):
                if copy:                            # 正在填的图先不动，等离开以后再处理
                    return
                result["waiting"].append({"key": key, "sha": sha, "work": theirs, "id": meta["id"],
                                          "seen": mine["seen"], "painted": mine["progress"]["painted"]})
                return
            if self._write(works, key, sha, theirs, meta["id"], mine["seen"]):
                if copy:
                    self._save_copy(mine, copy_name)
                    result["copied"] = True
                result["changed"] = True
        else:
            if copy:
                self._save_copy(theirs, copy_name)
                result["changed"] = result["copied"] = True
            self._upload(github, works, key, sha, mine, mine_print, theirs["updated"])

    def finish(self, item):
        """把 run() 留在 waiting 里的作品写进存档（界面确认过它没有新的改动）。成功返回 True。"""
        with self.lock:
            done = self._write(self.state["works"], item["key"], item["sha"], item["work"], item["id"], item["seen"])
            if done:
                self._save_state()
            return done

    @staticmethod
    def _next_time(entry, updated, other=0):
        """两台设备的时钟可能不一样准，所以保证每次上传的时间都比上一版晚。"""
        return max(updated, other + 1, entry["updated"] + 1 if entry else 0)

    @staticmethod
    def _entry(sha, work, print_, local, seen):
        return {"sha": sha, "updated": work["updated"], "print": print_, "local": local, "seen": seen}

    def _upload(self, github, works, key, sha, mine, mine_print, other=0):
        seen = mine.pop("seen")
        mine["updated"] = self._next_time(works.get(key), mine["updated"], other)
        new_sha = github.put_work(key, mine, sha)
        with self.lock:
            works[key] = self._entry(new_sha, mine, mine_print, mine.pop("id"), seen)
            if not self.store.exists(works[key]["local"]):      # 上传的时候玩家把它删除了
                works[key].update(local=None, delete=True)

    def _write(self, works, key, sha, work, project_id, seen):
        """把仓库里的作品写进本机存档。seen 和现在的修改时间不同，说明刚被改过，就不写。"""
        with self.store.lock:
            if seen is not None and self.store.updated(project_id) != seen:
                return False
            new_seen = self.store.import_work(project_id, work)
        works[key] = self._entry(sha, work, fingerprint(work), project_id, new_seen)
        return True

    def _save_copy(self, work, copy_name):
        copy = {**work, "name": copy_name.format(name=work["name"]), "source": "import"}
        self.store.import_work(uuid.uuid4().hex[:12], copy)
