"""
填色页面：上面是按钮，中间是画布，左边是工具，下面是颜色栏。
"""

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ListProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen
from kivy.uix.widget import Widget

from colornumber.ui.common import (ACCENT, Chip, Dialog, LongPressButton, RoundButton,  # noqa: F401
                                   confirm, contrast_text_color, tr)
from colornumber.ui.confetti import Confetti  # noqa: F401  （KV 里用到）
from colornumber.ui.exporting import export_game, export_kinds
from colornumber.ui.icons import IconButton, IconChip, IconLongPressButton  # noqa: F401  （KV 里用到）
from colornumber.ui.paint_canvas import PaintCanvas  # noqa: F401  （KV 里用到）

AUTOSAVE_DELAY = 1.5   # 停笔 1.5 秒后自动保存

Builder.load_string("""
<SectionLabel@Label>:
    color: 0.50, 0.50, 0.55, 1
    font_size: "12sp"
    bold: True
    size_hint_y: None
    height: "18dp"
    text_size: self.size
    halign: "left"
    valign: "bottom"

<GameScreen>:
    canvas.before:
        Color:
            rgba: 0.97, 0.96, 0.94, 1
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: "10dp"
        spacing: "8dp"

        # 顶部：返回、名字、进度、撤销、提示
        BoxLayout:
            size_hint_y: None
            height: "44dp"
            spacing: "8dp"
            RoundButton:
                text: app.tr("back", app.lang)
                size_hint_x: None
                width: "90dp"
                on_release: root.go_back()
            Label:
                text: root.title
                color: 0.2, 0.2, 0.25, 1
                font_size: "18sp"
                bold: True
                shorten: True
                text_size: self.size
                halign: "left"
                valign: "middle"
            Label:
                text: app.tr("progress", app.lang, percent=root.percent)
                color: 0.3, 0.52, 0.95, 1
                font_size: "18sp"
                bold: True
                size_hint_x: None
                width: "70dp"
            IconButton:
                icon: "undo"
                text: app.tr("undo", app.lang)
                size_hint_x: None
                width: "100dp"
                disabled: not root.can_undo
                opacity: 1 if root.can_undo else 0.45
                on_release: root.undo()
            IconButton:
                icon: "redo"
                text: app.tr("redo", app.lang)
                size_hint_x: None
                width: "100dp"
                disabled: not root.can_redo
                opacity: 1 if root.can_redo else 0.45
                on_release: root.redo()
            RoundButton:
                text: app.tr("finished_menu" if root.complete else "hint", app.lang)
                primary: True
                size_hint_x: None
                width: "90dp"
                on_release: root.show_completion() if root.complete else root.hint()

        BoxLayout:
            spacing: "8dp"

            # 左边：工具栏，分成"工具 / 笔刷大小 / 填充 / 视图"四组
            BoxLayout:
                orientation: "vertical"
                size_hint_x: None
                width: "112dp"
                spacing: "6dp"

                SectionLabel:
                    text: app.tr("section_tools", app.lang)
                IconChip:
                    id: tool_brush
                    icon: "brush"
                    text: app.tr("tool_brush", app.lang)
                    group: "tool"
                    state: "down"
                    on_state: if self.state == "down": root.tool = "brush"
                IconChip:
                    id: tool_wand
                    icon: "wand"
                    text: app.tr("tool_wand", app.lang)
                    group: "tool"
                    on_state: if self.state == "down": root.tool = "wand"
                IconChip:
                    id: tool_move
                    icon: "move"
                    text: app.tr("tool_move", app.lang)
                    group: "tool"
                    on_state: if self.state == "down": root.tool = "move"

                # 笔刷大小只对画笔有用：用别的工具时变淡，点一下就切回画笔
                SectionLabel:
                    text: app.tr("brush_size", app.lang)
                BoxLayout:
                    size_hint_y: None
                    height: "34dp"
                    spacing: "4dp"
                    opacity: 1 if root.tool == "brush" else 0.45
                    IconChip:
                        id: brush_1
                        icon: "size_1"
                        group: "brush"
                        state: "down"
                        height: "34dp"
                        on_state: if self.state == "down": root.set_brush(1)
                        on_press: root.set_tool("brush")
                    IconChip:
                        id: brush_3
                        icon: "size_3"
                        group: "brush"
                        height: "34dp"
                        on_state: if self.state == "down": root.set_brush(3)
                        on_press: root.set_tool("brush")
                    IconChip:
                        id: brush_5
                        icon: "size_5"
                        group: "brush"
                        height: "34dp"
                        on_state: if self.state == "down": root.set_brush(5)
                        on_press: root.set_tool("brush")

                SectionLabel:
                    text: app.tr("section_fill", app.lang)
                IconLongPressButton:
                    icon: "bucket"
                    text: app.tr("tool_bucket", app.lang)
                    height: "36dp"
                    on_release: root.bucket()
                    on_long_press: root.ask_fill_all()
                Label:
                    text: app.tr("bucket_hint", app.lang)
                    color: 0.5, 0.5, 0.55, 1
                    font_size: "11sp"
                    size_hint_y: None
                    height: "14dp"

                SectionLabel:
                    text: app.tr("section_view", app.lang)
                BoxLayout:
                    size_hint_y: None
                    height: "34dp"
                    spacing: "4dp"
                    IconButton:
                        icon: "zoom_in"
                        height: "34dp"
                        on_release: canvas_widget.zoom_at(canvas_widget.center_x, canvas_widget.center_y, 1.4)
                    IconButton:
                        icon: "zoom_out"
                        height: "34dp"
                        on_release: canvas_widget.zoom_at(canvas_widget.center_x, canvas_widget.center_y, 1 / 1.4)
                    IconButton:
                        icon: "fit"
                        height: "34dp"
                        on_release: canvas_widget.fit()

                Widget:
                IconButton:
                    icon: "help"
                    text: app.tr("shortcuts", app.lang)
                    height: "36dp"
                    font_size: "14sp"
                    on_release: root.show_shortcuts()

            FloatLayout:
                PaintCanvas:
                    id: canvas_widget
                    pos: self.parent.pos
                    size: self.parent.size
                    on_cells_changed: root.on_cells_changed(*args[1:])
                    on_stroke_end: root.on_stroke_end()
                    on_pick: root.pick(args[1])
                Confetti:
                    id: confetti
                    pos: self.parent.pos
                    size: self.parent.size
                # 回放时提示可以跳过
                Label:
                    text: app.tr("skip_replay", app.lang)
                    opacity: 1 if root.replaying else 0
                    font_size: "14sp"
                    color: 1, 1, 1, 1
                    size_hint: None, None
                    size: self.texture_size[0] + dp(28), dp(32)
                    center_x: self.parent.center_x
                    y: self.parent.y + dp(14)
                    canvas.before:
                        Color:
                            rgba: 0.15, 0.15, 0.2, 0.75
                        RoundedRectangle:
                            pos: self.pos
                            size: self.size
                            radius: [dp(16)]

        # 下面：颜色栏
        ScrollView:
            size_hint_y: None
            height: "84dp"
            do_scroll_y: False
            bar_width: "4dp"
            BoxLayout:
                id: palette
                size_hint_x: None
                width: self.minimum_width
                spacing: "8dp"
                padding: "4dp"
""")


class ColorSwatch(ButtonBehavior, Widget):
    """颜色栏里的一个颜色：色块、编号、剩余进度，填完打勾。"""

    number = NumericProperty(1)
    rgb = ListProperty([255, 255, 255])
    total = NumericProperty(1)
    remaining = NumericProperty(1)
    selected = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (None, None)
        self.size = (dp(62), dp(74))
        self._label = Label(font_size="17sp", bold=True)
        self.add_widget(self._label)
        self.bind(pos=self._redraw, size=self._redraw, rgb=self._redraw, total=self._redraw,
                  remaining=self._redraw, selected=self._redraw, number=self._redraw)
        self._redraw()

    def _redraw(self, *_):
        self.canvas.before.clear()
        done = self.remaining == 0
        rgb = [value / 255 for value in self.rgb]
        box = dp(52)
        left = self.x + (self.width - box) / 2
        bottom = self.y + dp(14)
        with self.canvas.before:
            if self.selected:
                Color(*ACCENT)
                RoundedRectangle(pos=(left - dp(4), bottom - dp(4)), size=(box + dp(8), box + dp(8)),
                                 radius=[dp(14)])
                Color(1, 1, 1, 1)
                RoundedRectangle(pos=(left - dp(1.5), bottom - dp(1.5)), size=(box + dp(3), box + dp(3)),
                                 radius=[dp(12)])
            Color(*rgb, 0.45 if done else 1)
            RoundedRectangle(pos=(left, bottom), size=(box, box), radius=[dp(10)])
            # 下面的进度条
            Color(0.85, 0.85, 0.88, 1)
            RoundedRectangle(pos=(left, self.y + dp(3)), size=(box, dp(5)), radius=[dp(2.5)])
            filled = 1 - self.remaining / max(1, self.total)
            Color(*ACCENT)
            RoundedRectangle(pos=(left, self.y + dp(3)), size=(box * filled, dp(5)), radius=[dp(2.5)])
            if done:
                Color(*contrast_text_color(self.rgb))
                cx, cy = left + box / 2, bottom + box / 2
                Line(points=[cx - dp(12), cy, cx - dp(3), cy - dp(9), cx + dp(13), cy + dp(10)],
                     width=dp(2.5), cap="round", joint="round")
        self._label.text = "" if done else str(self.number)
        self._label.color = contrast_text_color(self.rgb)
        self._label.center = (left + box / 2, bottom + box / 2)


class GameScreen(Screen):
    title = ObjectProperty("")
    percent = NumericProperty(0)
    complete = BooleanProperty(False)     # 已完成时"提示"按钮变成"完成菜单"
    tool = StringProperty("brush")        # 当前工具：brush、wand 或 move
    can_undo = BooleanProperty(False)     # 有没有可以撤销的笔画
    replaying = BooleanProperty(False)    # 正在回放填色过程（显示"连点两下跳过"）
    can_redo = BooleanProperty(False)     # 有没有撤销掉、可以重画回来的笔画

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.meta = None
        self.game = None
        self._swatches = {}
        self._was_complete = False
        self._save_trigger = Clock.create_trigger(lambda _dt: self.save(), AUTOSAVE_DELAY)
        self.app = App.get_running_app()   # 程序关闭时 get_running_app() 会返回 None，所以先存下来

    @property
    def canvas_widget(self):
        return self.ids.canvas_widget

    # ------------------------------------------------------------------
    # 打开和保存
    # ------------------------------------------------------------------

    def open_project(self, meta, game):
        app = App.get_running_app()
        self.meta = meta
        self.game = game
        game.wrong_mode = app.settings.wrong_mode
        self.title = app.project_name(meta)
        self._was_complete = game.is_complete()
        self.set_tool("brush")
        self.set_brush(1)
        self._build_palette()
        first = game.next_unfinished_number(game.picture.color_count) or 1
        self.canvas_widget.selected = first
        self.canvas_widget.load_game(game)
        self._select(first)
        self._update_progress()

    def save(self):
        if self.meta is not None and self.game is not None:
            self.app.store.save(self.meta, self.game)

    def can_replace(self, painted):
        """同步时能不能换成另一台设备的进度：存档以后没有再填过，也没有正在画。"""
        return (self.game.painted == painted and self.game._stroke is None
                and not self.canvas_widget.locked)

    def go_back(self):
        if self.canvas_widget.locked:
            return                      # 回放或一键填完的动画还在进行，等它结束
        self._save_trigger.cancel()
        self.save()
        # 离开后不再拿着这张图：不然在作品集里"重新开始"或"删除"之后，
        # 关闭程序时会把旧进度又存回去
        self.meta = None
        self.game = None
        App.get_running_app().show_home()

    def set_tool(self, name):
        """用代码切换工具。（用代码改按钮状态时，同组的其他按钮要自己取消选中）"""
        for tool in ("brush", "wand", "move"):
            self.ids[f"tool_{tool}"].state = "down" if tool == name else "normal"

    def on_tool(self, _screen, name):
        self.canvas_widget.tool = name

    # ------------------------------------------------------------------
    # 颜色栏
    # ------------------------------------------------------------------

    def _build_palette(self):
        palette = self.ids.palette
        palette.clear_widgets()
        self._swatches = {}
        game = self.game
        for number in range(1, game.picture.color_count + 1):
            swatch = ColorSwatch(number=number, rgb=list(game.picture.color_of(number)),
                                 total=len(game.cells_by_number[number]),
                                 remaining=game.remaining_count(number))
            swatch.bind(on_release=lambda widget: self._select(widget.number))
            palette.add_widget(swatch)
            self._swatches[number] = swatch

    def _select(self, number):
        self.canvas_widget.selected = number
        for n, swatch in self._swatches.items():
            swatch.selected = (n == number)
        swatch = self._swatches.get(number)
        scroll = self.ids.palette.parent
        if swatch is not None and self.ids.palette.width > scroll.width:
            scroll.scroll_to(swatch, padding=dp(40), animate=True)

    def _update_progress(self):
        self.percent = int(self.game.progress() * 100)
        self.complete = self.game.is_complete()
        self._update_history_buttons()

    def _update_history_buttons(self):
        self.can_undo = bool(self.game.history)
        self.can_redo = bool(self.game.redo_stack)

    # ------------------------------------------------------------------
    # 画布传来的事件
    # ------------------------------------------------------------------

    def on_cells_changed(self, changed):
        sounds = self.app.sounds
        if any(self.game.is_correct(idx) for idx in changed):
            sounds.pop()
        elif any(self.game.is_wrong(idx) for idx in changed):
            sounds.play("wrong")
        numbers = {self.game.answer[idx] for idx in changed}
        for number in numbers:
            self._swatches[number].remaining = self.game.remaining_count(number)
        self._update_progress()

    def on_stroke_end(self):
        self._save_trigger()
        self._update_history_buttons()
        app = self.app
        app.sounds.start_stroke()
        if self.game.is_complete():
            if not self._was_complete:
                self._was_complete = True
                self.celebrate()
            return
        self._was_complete = False
        selected = self.canvas_widget.selected
        if self.game.remaining_count(selected) == 0:
            app.sounds.play("color_done")
            following = self.game.next_unfinished_number(selected)
            if following is not None:
                self._select(following)

    # ------------------------------------------------------------------
    # 按钮
    # ------------------------------------------------------------------

    def undo(self):
        if self.canvas_widget.locked:
            return
        changed = self.game.undo()
        if changed:
            self.canvas_widget.apply_action(changed)
            # 撤销可能让一个已经填完的颜色又有了空格，或者把错误的颜色撤掉
            for number, swatch in self._swatches.items():
                swatch.remaining = self.game.remaining_count(number)

    def redo(self):
        if self.canvas_widget.locked:
            return
        changed = self.game.redo()
        if changed:
            self.canvas_widget.apply_action(changed)
            for number, swatch in self._swatches.items():
                swatch.remaining = self.game.remaining_count(number)

    def pick(self, number):
        """吸管：选中点到的格子的颜色。"""
        self._select(number)

    def set_brush(self, size):
        """换笔刷大小，并切回画笔（别的工具用不到笔刷大小）。"""
        self.canvas_widget.brush = size
        for value in (1, 3, 5):
            self.ids[f"brush_{value}"].state = "down" if value == size else "normal"
        self.set_tool("brush")

    def show_shortcuts(self):
        """弹出快捷键列表：左边是按键，右边是作用。"""
        rows = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        rows.bind(minimum_height=rows.setter("height"))
        for line in tr("shortcut_list").splitlines():
            keys, action = line.split("\t")
            row = BoxLayout(spacing=dp(12), size_hint_y=None)
            labels = []
            for text, width, bold in ((keys, dp(180), True), (action, dp(184), False)):
                label = Label(text=text, bold=bold, font_size="14sp", size_hint_x=None, width=width,
                              halign="left", valign="top", text_size=(width, None),
                              color=ACCENT if bold else (0.2, 0.2, 0.25, 1))
                labels.append(label)
                row.add_widget(label)

            def fit_row(*_, row=row, labels=labels):
                # 一行的高度跟较高的那一格一样（按键说明太长会换行）
                row.height = max(label.texture_size[1] for label in labels)
                for label in labels:
                    label.text_size = (label.width, row.height)
            for label in labels:
                label.bind(texture_size=fit_row)
            rows.add_widget(row)
        Dialog("", [(tr("close"), None, "primary")], title=tr("shortcuts"), content=rows).open()

    def bucket(self):
        if self.canvas_widget.locked:
            return
        self.canvas_widget.apply_action(self.game.bucket(self.canvas_widget.selected))

    def ask_fill_all(self):
        """长按油漆桶：确认后一键填完整张图。"""
        if self.canvas_widget.locked or self.game.is_complete():
            return
        confirm(tr("confirm_fill_all", cells=self.game.total_remaining()), self.fill_all,
                yes_label=tr("fill_all"))

    def fill_all(self):
        """
        按颜色一种一种快速填满，看起来像动画；整个过程算作一笔，撤销一次就能全部撤回。
        """
        game, canvas = self.game, self.canvas_widget
        numbers = [n for n in range(1, game.picture.color_count + 1) if game.remaining_count(n) > 0]
        if not numbers:
            return
        canvas.locked = True
        game.begin_stroke()

        def step(_dt):
            number = numbers.pop(0)
            self._select(number)
            changed = game.fill_number(number)
            canvas.refresh_cells(changed)
            self.on_cells_changed(changed)
            if numbers:
                return True
            game.end_stroke()
            canvas.locked = False
            self.on_stroke_end()
            return False

        Clock.schedule_interval(step, min(0.15, 2.5 / len(numbers)))

    def hint(self):
        if self.canvas_widget.locked or self.game.is_complete():
            return
        canvas = self.canvas_widget
        row0, row1, col0, col1 = canvas.visible_range()
        idx = self.game.find_hint(canvas.selected, (row0 + row1) / 2, (col0 + col1) / 2)
        if idx is None:
            return
        number = self.game.answer[idx]
        if number != canvas.selected:
            self._select(number)
        canvas.show_hint(idx)

    # ------------------------------------------------------------------
    # 完成
    # ------------------------------------------------------------------

    def celebrate(self):
        app = App.get_running_app()
        self._save_trigger.cancel()
        self.save()
        app.sounds.play("complete")
        self.ids.confetti.burst()
        self.replay()

    def replay(self):
        """回放填色过程，然后弹出完成菜单。在画布上连点两下可以跳过。"""
        def done():
            self.replaying = False
            Clock.schedule_once(lambda _dt: self.show_completion(), 0.4)

        self.replaying = True
        self.canvas_widget.play_replay(3.0, on_done=done)

    def show_completion(self):
        if self.game is None or self.app.screens.current != "game":
            return
        game, name = self.game, self.app.project_name(self.meta)
        buttons = [(tr(f"export_{kind}"), lambda k=kind: export_game(game, name, k), "primary", False)
                   for kind in export_kinds()]
        buttons += [
            (tr("replay"), self.replay, "normal"),
            (tr("back_to_gallery"), self.go_back, "normal"),
            (tr("keep_looking"), None, "normal"),
        ]
        Dialog("", buttons, title=tr("picture_complete")).open()

    # ------------------------------------------------------------------
    # 键盘
    # ------------------------------------------------------------------

    def on_enter(self, *_):
        Window.bind(on_key_down=self._on_key_down, on_key_up=self._on_key_up)

    def on_leave(self, *_):
        Window.unbind(on_key_down=self._on_key_down, on_key_up=self._on_key_up)
        self.canvas_widget.space_pan = False

    def _on_key_down(self, _window, key, _scancode, codepoint, modifiers):
        canvas = self.canvas_widget
        command = "meta" in modifiers or "ctrl" in modifiers
        codepoint = (codepoint or "").lower()     # 按着 Shift 时有的系统给的是大写字母
        if command and codepoint == "z" and "shift" in modifiers:
            self.redo()
        elif command and codepoint == "y":
            self.redo()
        elif command and codepoint == "z":
            self.undo()
        elif codepoint in ("[", "]"):
            sizes = [1, 3, 5]
            index = sizes.index(canvas.brush) + (1 if codepoint == "]" else -1)
            self.set_brush(sizes[max(0, min(2, index))])
        elif key == 32:                       # 空格
            canvas.space_pan = True
        elif codepoint == "b":
            self.set_tool("brush")
        elif codepoint == "w":
            self.set_tool("wand")
        elif codepoint == "m":
            self.set_tool("move")
        elif codepoint == "h":
            self.hint()
        elif codepoint == "0":
            canvas.fit()
        elif codepoint in ("=", "+"):
            canvas.zoom_at(canvas.center_x, canvas.center_y, 1.25)
        elif codepoint == "-":
            canvas.zoom_at(canvas.center_x, canvas.center_y, 1 / 1.25)
        elif key in (273, 274, 275, 276):     # 方向键
            step = dp(60)
            dx = {275: -step, 276: step}.get(key, 0)
            dy = {273: -step, 274: step}.get(key, 0)
            canvas.pan(dx, dy)
        else:
            return False
        return True

    def _on_key_up(self, _window, key, *_):
        if key == 32:
            self.canvas_widget.space_pan = False
        return False
