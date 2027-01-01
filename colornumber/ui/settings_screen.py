"""
设置页面：语言、填错模式、格子和颜色上限、声音、同步。
"""

import threading
import webbrowser
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput

from colornumber.core.game import ALLOW_WRONG, BLOCK_WRONG
from colornumber.core.music import AUDIO_TYPES, PLAYABLE, can_convert
from colornumber.core.settings import COLOR_LIMIT_CHOICES, GRID_LIMIT_CHOICES
from colornumber.ui.common import BACKGROUND, TEXT, TEXT_LIGHT, Chip, Dialog, RoundButton, confirm, message, tr
from colornumber.ui.icons import IconButton
from colornumber.ui.pickers import pick_files


class SettingsScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            Color(*BACKGROUND)
            self._bg = Rectangle()
        self.bind(pos=self._update_bg, size=self._update_bg)
        App.get_running_app().bind(lang=lambda *_: self.build())
        self.build()

    def _update_bg(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size

    def build(self):
        """（重新）建立整个页面。换语言时也调用它。"""
        app = App.get_running_app()
        settings = app.settings
        self.clear_widgets()
        root = BoxLayout(orientation="vertical", padding=dp(24), spacing=dp(14))

        header = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(10))
        back = RoundButton(text=tr("back"), size_hint_x=None, width=dp(90))
        back.bind(on_release=lambda _b: app.show_home())
        header.add_widget(back)
        title = Label(text=tr("settings"), color=TEXT, font_size="22sp", bold=True,
                      halign="left", valign="middle")
        title.bind(size=lambda widget, value: setattr(widget, "text_size", value))
        header.add_widget(title)
        version = Label(text=tr("version", version=app.version), color=TEXT_LIGHT, font_size="14sp",
                        size_hint_x=None, width=dp(160), halign="right", valign="middle")
        version.bind(size=lambda widget, value: setattr(widget, "text_size", value))
        header.add_widget(version)
        root.add_widget(header)

        rows = BoxLayout(orientation="vertical", spacing=dp(18), size_hint_y=None)
        rows.bind(minimum_height=rows.setter("height"))

        rows.add_widget(self._choice_row(
            "language", [("zh", "中文"), ("en", "English")], settings.language,
            lambda value, _revert: app.set_language(value)))
        self._sync_rows = BoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        self._sync_rows.bind(minimum_height=self._sync_rows.setter("height"))
        rows.add_widget(self._sync_rows)
        self._sync_shown = None
        app.sync.on_status = self._refresh_sync
        self._refresh_sync()
        rows.add_widget(self._choice_row(
            "wrong_mode", [(BLOCK_WRONG, tr("wrong_block")), (ALLOW_WRONG, tr("wrong_allow"))],
            settings.wrong_mode, lambda value, _revert: app.update_setting("wrong_mode", value)))
        rows.add_widget(self._choice_row(
            "grid_limit", [(value, str(value)) for value in GRID_LIMIT_CHOICES],
            settings.grid_limit, self._choose_grid_limit))
        rows.add_widget(self._choice_row(
            "color_limit", [(value, str(value)) for value in COLOR_LIMIT_CHOICES],
            settings.color_limit, self._choose_color_limit))
        rows.add_widget(self._choice_row(
            "sound", [(True, tr("on")), (False, tr("off"))], settings.sound,
            lambda value, _revert: app.update_setting("sound", value)))
        rows.add_widget(self._slider_row("sound_volume", settings.sound_volume))
        rows.add_widget(self._choice_row(
            "music", [(True, tr("on")), (False, tr("off"))], settings.music,
            lambda value, _revert: app.update_setting("music", value)))
        rows.add_widget(self._slider_row("music_volume", settings.music_volume))
        rows.add_widget(self._choice_row(
            "music_source", [("all", tr("source_all")), ("featured", tr("source_featured")),
                             ("synth", tr("source_synth")), ("mine", tr("source_mine"))],
            settings.music_source, self._choose_music_source))
        rows.add_widget(self._now_playing_row())
        self._track_list = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        self._track_list.bind(minimum_height=self._track_list.setter("height"))
        rows.add_widget(self._track_list)
        self._fill_track_list()
        app.sounds.on_list_change = self._fill_track_list
        rows.add_widget(self._my_music_row())

        # 重新建立页面时（比如点歌单打开了音乐），保持原来滚动到的位置
        old_scroll = getattr(self, "_scroll", None)
        self._scroll = ScrollView()
        self._scroll.add_widget(rows)
        if old_scroll is not None:
            self._scroll.scroll_y = old_scroll.scroll_y
        root.add_widget(self._scroll)
        self.add_widget(root)

    def _title(self, key):
        return Label(text=tr(key), color=TEXT, font_size="16sp", size_hint_x=None,
                     width=dp(220), halign="left", valign="middle", text_size=(dp(220), None))

    def _slider_row(self, key, value):
        """音量滑块：拖动时马上生效。"""
        app = App.get_running_app()
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        row.add_widget(self._title(key))
        slider = Slider(min=0, max=1, value=value, size_hint_x=None, width=dp(320),
                        cursor_size=(dp(20), dp(20)))
        slider.bind(value=lambda _s, v: app.update_setting(key, round(v, 2)))
        row.add_widget(slider)
        row.add_widget(Label())
        return row

    def _now_playing_row(self):
        """显示正在播放的曲子，可以换下一首。"""
        app = App.get_running_app()
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        row.add_widget(Label(size_hint_x=None, width=dp(220)))
        label = Label(color=TEXT, font_size="15sp", halign="left", valign="middle")
        label.bind(size=lambda widget, value: setattr(widget, "text_size", value))

        def show(key=None):
            key = key or app.sounds.current_track
            title = app.track_title(key)
            if not app.settings.music:
                label.text = tr("music_is_off")
            elif title:
                label.text = tr("now_playing", track=title)
            elif app.settings.music_source == "mine" and not app.music_library.tracks():
                label.text = tr("no_my_music")
            else:
                label.text = tr("nothing_playing")

        def track_changed(key=None):
            show(key)
            self._fill_track_list()

        app.sounds.on_track_change = track_changed
        show()
        button = RoundButton(text=tr("next_track"), size_hint_x=None, width=dp(110))
        button.bind(on_release=lambda _b: app.sounds.next_track())
        row.add_widget(button)
        row.add_widget(label)
        return row

    def _my_music_row(self):
        """"我的音乐"：导入按钮和状态文字。"""
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        row.add_widget(self._title("my_music"))
        button = RoundButton(text=tr("import_music"), primary=True, size_hint_x=None, width=dp(150))
        button.bind(on_release=lambda _b: pick_audio(self._import_music))
        row.add_widget(button)
        count = len(App.get_running_app().music_library.tracks())
        self._music_status = Label(text=tr("my_music_count", count=count), color=TEXT, font_size="14sp",
                                   halign="left", valign="middle")
        self._music_status.bind(size=lambda widget, value: setattr(widget, "text_size", value))
        row.add_widget(self._music_status)
        return row

    # ------------------------------------------------------------------
    # 同步：没连接时显示输入密钥的框，连接后显示状态
    # ------------------------------------------------------------------

    def _refresh_sync(self):
        manager = App.get_running_app().sync
        if self._sync_shown != manager.sync.connected:      # 连接或断开了：换一组按钮
            self._sync_shown = manager.sync.connected
            self._build_sync(manager)
        self._sync_status.text = manager.status() or (
            "" if manager.sync.connected else tr("sync_about"))
        self._sync_button.disabled = manager.busy

    def _build_sync(self, manager):
        self._sync_rows.clear_widgets()
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        row.add_widget(self._title("sync_title"))
        if manager.sync.connected:
            self._sync_button = RoundButton(text=tr("sync_now"), primary=True, size_hint_x=None, width=dp(130))
            self._sync_button.bind(on_release=lambda _b: manager.start())
            other = RoundButton(text=tr("sync_disconnect"), size_hint_x=None, width=dp(130))
            other.bind(on_release=lambda _b: confirm(tr("sync_confirm_disconnect"), manager.disconnect,
                                                     tr("sync_disconnect")))
            name = Label(text=tr("sync_account", login=manager.sync.login), color=TEXT, font_size="14sp",
                         halign="left", valign="middle")
            name.bind(size=lambda widget, value: setattr(widget, "text_size", value))
            for widget in (self._sync_button, other, name):
                row.add_widget(widget)
        else:
            field = TextInput(hint_text=tr("sync_token"), password=True, multiline=False, font_size="15sp",
                              padding=(dp(10), dp(10)), size_hint_x=None, width=dp(300))
            self._sync_button = RoundButton(text=tr("sync_connect"), primary=True, size_hint_x=None, width=dp(110))

            def connect(_widget):
                if field.text.strip():
                    manager.connect(field.text)

            field.bind(on_text_validate=connect)
            self._sync_button.bind(on_release=connect)
            guide = RoundButton(text=tr("sync_guide"), size_hint_x=None, width=dp(150))
            guide.bind(on_release=lambda _b: webbrowser.open(tr("sync_guide_url")))
            for widget in (field, self._sync_button, guide, Label()):
                row.add_widget(widget)
        self._sync_rows.add_widget(row)
        line = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        line.add_widget(Label(size_hint_x=None, width=dp(220)))
        self._sync_status = Label(color=TEXT_LIGHT, font_size="14sp", halign="left", valign="top")
        self._sync_status.bind(size=lambda widget, value: setattr(widget, "text_size", value))
        line.add_widget(self._sync_status)
        self._sync_rows.add_widget(line)

    # ------------------------------------------------------------------
    # 歌单：当前曲库里的所有曲子，点一首就播放它
    # ------------------------------------------------------------------

    def _choose_music_source(self, value, _revert):
        App.get_running_app().update_setting("music_source", value)
        self._fill_track_list()

    def _fill_track_list(self):
        app = App.get_running_app()
        self._track_list.clear_widgets()
        playing = app.sounds.current_track if app.settings.music else None
        for key in app.sounds.tracks():
            self._track_list.add_widget(self._track_row(key, key == playing))

    def _track_row(self, key, playing):
        app = App.get_running_app()
        info = app.sounds.track_info(key)
        title = app.track_title(key)
        if info["source"] == "synth":
            title = f"{title} · {tr('source_synth')}"
        row = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(8))
        row.add_widget(Label(size_hint_x=None, width=dp(220)))
        button = IconButton(icon="playing" if playing else "play", text=title, primary=playing,
                            size_hint_y=None, height=dp(34), font_size="14sp")
        button.bind(on_release=lambda _b: self._play(key))
        row.add_widget(button)
        if info["source"] == "mine":                 # 自己导入的音乐可以删除
            track_id = key.split(":", 1)[1]
            track = next((t for t in app.music_library.tracks() if t["id"] == track_id), None)
            if track is not None:
                delete = RoundButton(text=tr("delete"), size_hint=(None, None), size=(dp(80), dp(34)),
                                     font_size="13sp")
                delete.bind(on_release=lambda _b: confirm(
                    tr("confirm_delete_music", name=track["name"]),
                    lambda: self._delete_music(track), tr("delete"), danger=True))
                row.add_widget(delete)
        return row

    def _play(self, key):
        """点了歌单里的一首：音乐关着的话先打开，再放这一首。"""
        app = App.get_running_app()
        if not app.settings.music:
            app.update_setting("music", True)
            app.sounds.play_track(key)
            self.build()                             # 让"背景音乐"那一行显示"开"
        else:
            app.sounds.play_track(key)

    def _import_music(self, paths):
        """在后台导入（可能要转换格式），导入完刷新页面。"""
        app = App.get_running_app()
        self._music_status.text = tr("importing_music")

        def work():
            added, failed = [], []
            for path in paths:
                try:
                    added.append(app.music_library.add(path))
                except Exception:      # 打不开或转换失败的文件记下来告诉玩家
                    failed.append(Path(path).name)
            Clock.schedule_once(lambda _dt: done(added, failed))

        def done(added, failed):
            for track in added:
                app.sounds.add_track(f"mine:{track['id']}", track["file"], "mine", title=track["name"])
            self.build()
            if failed:
                message(tr("import_music_failed", files="\n".join(failed)))

        threading.Thread(target=work, daemon=True).start()

    def _delete_music(self, track):
        app = App.get_running_app()
        app.sounds.remove_track(f"mine:{track['id']}")
        app.music_library.remove(track["id"])
        self.build()

    def _choice_row(self, title_key, options, current, on_choose):
        """
        一行设置：左边标题，右边几个选项按钮。
        on_choose(value, revert) 在玩家选了新选项时调用；调用 revert() 可以退回原来的选项。
        """
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        row.add_widget(self._title(title_key))
        group = f"settings_{title_key}"
        chips = {}
        state = {"current": current, "syncing": False}

        def revert():
            state["syncing"] = True
            chips[state["current"]].state = "down"
            state["syncing"] = False

        def on_state(chip, value):
            if value != "down" or state["syncing"]:
                return
            if chip.value == state["current"]:
                return
            previous = state["current"]
            state["current"] = chip.value

            def undo_choice():
                state["current"] = previous
                revert()

            on_choose(chip.value, undo_choice)

        for value, label in options:
            chip = Chip(text=label, group=group, size_hint_x=None)
            chip.texture_update()                                   # 先量出文字有多宽
            chip.width = max(dp(90), chip.texture_size[0] + dp(36))  # 两边各留 18dp
            chip.value = value
            chip.state = "down" if value == current else "normal"
            chip.bind(state=on_state)
            chips[value] = chip
            row.add_widget(chip)
        row.add_widget(Label())
        return row

    def _choose_grid_limit(self, value, revert):
        app = App.get_running_app()
        if value <= 128:
            app.update_setting("grid_limit", value)
            return
        cells = value * value
        confirm(tr("grid_warning", value=value, cells_wan=round(cells / 10000, 1),
                   cells_k=round(cells / 1000)),
                lambda: app.update_setting("grid_limit", value), title=tr("warning"), on_no=revert)

    def _choose_color_limit(self, value, revert):
        app = App.get_running_app()
        if value <= 36:
            app.update_setting("color_limit", value)
            return
        confirm(tr("color_warning"), lambda: app.update_setting("color_limit", value),
                title=tr("warning"), on_no=revert)


# ---------------------------------------------------------------------------
# 选择音乐文件
# ---------------------------------------------------------------------------

def pick_audio(on_chosen):
    """让玩家选一首或几首音乐，选好后调用 on_chosen(路径列表)。"""
    # 没办法转换格式时（Windows 上没装 ffmpeg），只让玩家选游戏能直接播放的格式
    types = AUDIO_TYPES if can_convert() else tuple(f"*{suffix}" for suffix in sorted(PLAYABLE))
    pick_files(tr("pick_music_title"), "audio", types, on_chosen, multiple=True)
