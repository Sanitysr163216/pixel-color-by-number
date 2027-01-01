"""
什么时候同步、同步后怎么更新界面。真正的同步在 core/sync.py，放在后台线程里做，不会卡住界面。

自动同步的时机：打开程序、回到首页、删除或改名之后、窗口重新被点到时、每隔一分钟、关闭程序时。
"""

import threading
import time

from kivy.clock import Clock

from colornumber.core.sync import Sync, SyncError
from colornumber.ui.common import tr

INTERVAL = 60            # 每隔多少秒自动同步一次
QUIT_WAIT = 8            # 关闭程序时最多等多少秒，让最后的改动传上去


class SyncManager:
    def __init__(self, app, state_path):
        self.app = app
        self.sync = Sync(app.store, state_path)
        self.busy = False
        self.error = ""              # 上次同步失败的原因（SyncError.code），成功时是空的
        self.failed = 0              # 上次有几个作品没同步成
        self.on_status = None        # 设置页面在这里登记，状态变了就刷新文字
        self._again = False
        self._trigger = Clock.create_trigger(lambda _dt: self.start(), 1)

    def request(self, *_):
        """过一秒同步。连续叫几次只会同步一次。"""
        if self.sync.connected:
            self._trigger()

    def start(self):
        if not self.sync.connected:
            return
        if self.busy:
            self._again = True
            return
        self._work(self._run)

    def connect(self, token):
        if not self.busy:
            self._work(lambda: (self.sync.connect(token), self._run())[1])

    def disconnect(self):
        self.sync.disconnect()
        self.error = ""
        self._changed()

    def finish_before_quit(self):
        """关闭程序时：还有没上传的改动就传上去，但最多等几秒。"""
        if not self.sync.connected or not self.sync.has_changes():
            return
        thread = threading.Thread(target=self._quietly, daemon=True)
        thread.start()
        thread.join(QUIT_WAIT)

    def _quietly(self):
        try:
            self._run(quitting=True)
        except SyncError:
            pass                     # 没传上去也没关系，下次打开时再传

    def status(self):
        """设置页面显示的状态文字。"""
        if self.busy:
            return tr("sync_running")
        if self.error:
            return tr(f"sync_error_{self.error}")
        if not self.sync.last:
            return ""
        text = tr("sync_done", time=time.strftime("%H:%M", time.localtime(self.sync.last)))
        return text + (" " + tr("sync_failed_some", count=self.failed) if self.failed else "")

    # ------------------------------------------------------------------

    def _run(self, quitting=False):
        open_id = self.app.open_project_id
        return self.sync.run(is_open=lambda project_id: not quitting and project_id in (open_id, self.app.open_project_id),
                             copy_name=tr("sync_copy_name"))

    def _work(self, job):
        """在后台线程里做 job，做完后回到界面线程更新。"""
        self.busy = True
        self._changed()

        def work():
            result, error = None, ""
            try:
                result = job()
            except SyncError as problem:
                error = problem.code
            except Exception as problem:            # 意外的错误也不能让"正在同步"一直转
                print(f"Sync failed: {problem!r}")
                error = "server"
            Clock.schedule_once(lambda _dt: self._done(result, error))
        threading.Thread(target=work, daemon=True).start()

    def _done(self, result, error):
        self.busy = False
        self.error = error
        if result:
            self.failed = result["failed"]
            replaced = [self.app.replace_open_project(item) for item in result["waiting"]]
            home = self.app.screens.get_screen("home")
            if (result["changed"] or any(replaced)) and self.app.screens.current == "home":
                home.refresh()
        self._changed()
        if self._again:
            self._again = False
            self.request()

    def _changed(self):
        if self.on_status:
            self.on_status()
