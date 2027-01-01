"""
测试用的"假 GitHub"：只实现同步用到的几个接口，数据放在内存里。
也可以单独运行（python tests/fake_github.py 8125），在浏览器里试手机版的同步。
"""

import base64
import hashlib
import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = "github_pat_test_0123456789"
REPO = "/repos/tester/color-number-sync"


class FakeGitHub:
    def __init__(self, port=0):
        self.files = {}              # 路径 → 内容
        self.blobs = {}              # sha → 内容
        self.private = True
        self.exists = True
        self.writable = True
        self.stale = None            # 放一份旧列表进来，就假装 GitHub 还没刷新
        self.writes = []             # 上传过的路径
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def answer(self, status, data):
                body = data if isinstance(data, bytes) else json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Headers", "authorization, content-type, accept")
                self.send_header("Access-Control-Allow-Methods", "GET, PUT")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self):
                self.answer(200, {})

            def do_GET(self):
                self.answer(*fake.get(self.path, self.headers))

            def do_PUT(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.answer(*fake.put(self.path, self.headers, body))

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def start(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def listing(self):
        return [{"type": "file", "name": path.split("/")[1], "sha": self.sha(data)}
                for path, data in sorted(self.files.items()) if path.startswith("works/")]

    @staticmethod
    def sha(data):
        return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

    def get(self, path, headers):
        if headers.get("Authorization") != f"Bearer {TOKEN}":
            return 401, {"message": "Bad credentials"}
        if path == "/user":
            return 200, {"login": "tester"}
        if not self.exists or not path.startswith(REPO):
            return 404, {"message": "Not Found"}
        if path == REPO:
            return 200, {"private": self.private}
        if path == f"{REPO}/contents/works":
            listing = self.stale if self.stale is not None else self.listing()
            return (200, listing) if listing else (404, {"message": "This repository is empty."})
        blob = re.fullmatch(rf"{REPO}/git/blobs/(\w+)", path)
        if blob and blob[1] in self.blobs:
            return 200, self.blobs[blob[1]]
        return 404, {"message": "Not Found"}

    def put(self, path, headers, body):
        if headers.get("Authorization") != f"Bearer {TOKEN}":
            return 401, {}
        if not self.writable:
            return 403, {"message": "Resource not accessible by personal access token"}
        name = path.removeprefix(f"{REPO}/contents/")
        old = self.files.get(name)
        if old is not None and body.get("sha") is None:
            return 422, {"message": "\"sha\" wasn't supplied."}
        if body.get("sha") is not None and (old is None or self.sha(old) != body["sha"]):
            return 409, {"message": "does not match"}
        data = base64.b64decode(body["content"])
        self.files[name] = data
        self.blobs[self.sha(data)] = data
        self.writes.append(name)
        return 200, {"content": {"sha": self.sha(data)}}


if __name__ == "__main__":
    fake = FakeGitHub(int(sys.argv[1]))
    print(f"Fake GitHub at {fake.url}, token {TOKEN}", flush=True)
    fake.server.serve_forever()
