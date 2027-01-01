// 填色页面：上面是返回、进度、撤销、重画、提示；中间是画布；下面是工具和颜色栏。
// （桌面版对应的是 ui/game_screen.py）

import { Board } from "./board.js";
import { confetti } from "./confetti.js";
import { exportButtons } from "./exporting.js";
import { Game } from "./game.js";
import { tr } from "./i18n.js";
import * as sound from "./sound.js";
import { saveProject } from "./store.js";
import { button, confirmDialog, dialog, el, longPress, toast } from "./ui.js";

const SAVE_DELAY = 1000;        // 停笔 1 秒后自动保存
const RETRY_DELAY = 5000;       // 没存上时，过 5 秒再试
const BRUSH_SIZES = [1, 3, 5];

export class PlayScreen {
  // app: {settings, showHome(), projectName(project)}
  constructor(root, app) {
    this.root = root;
    this.app = app;
    this.project = null;
    this.game = null;
    this.swatches = new Map();
    this.saveTimer = null;
    this.wasComplete = false;

    this.board = new Board(root.querySelector("#board"), {
      cellsChanged: (changed) => this.cellsChanged(changed),
      strokeEnded: () => this.strokeEnded(),
      picked: (number) => {           // 吸管：选中这一格的颜色，然后回到画笔
        this.select(number);
        this.setTool("brush");
      },
      nothingPainted: (zoomedOut) => this.explainNothing(zoomedOut),
    });
    this.buildToolbar();
    root.querySelector("#play-back").addEventListener("click", () => this.goBack());
    root.querySelector("#play-undo").addEventListener("click", () => this.undo());
    root.querySelector("#play-redo").addEventListener("click", () => this.redo());
    root.querySelector("#play-hint").addEventListener("click", () => (this.game?.isComplete() ? this.showCompletion() : this.hint()));

    // 切到别的 App 或关掉页面前，马上保存
    document.addEventListener("visibilitychange", () => document.hidden && this.saveNow());
    window.addEventListener("pagehide", () => this.saveNow());
  }

  buildToolbar() {
    const bar = this.root.querySelector("#tools");
    this.toolButtons = {};
    for (const [tool, iconName, label] of [["brush", "brush", "tool_brush"], ["wand", "wand", "tool_wand"],
      ["picker", "picker", "tool_picker"], ["move", "move", "tool_move"]]) {
      const item = button("", { iconName, kind: "tool", onClick: () => this.setTool(tool), title: tr(label) });
      item.append(el("span", { class: "tool-label", "data-tr": label, text: tr(label) }));
      this.toolButtons[tool] = item;
      bar.append(item);
    }
    const bucket = button("", { iconName: "bucket", kind: "tool long-press", title: tr("tool_bucket") });
    bucket.append(el("span", { class: "tool-label", "data-tr": "tool_bucket", text: tr("tool_bucket") }));
    longPress(bucket, { onTap: () => this.bucket(), onLong: () => this.askFillAll() });
    bar.append(bucket);
    const fit = button("", { iconName: "fit", kind: "tool", onClick: () => this.board.fit(), title: tr("fit_view") });
    fit.append(el("span", { class: "tool-label", "data-tr": "fit_view", text: tr("fit_view") }));
    bar.append(fit);

    // 笔刷大小：浮在画布左下角，用画笔时才显示
    this.brushBar = el("div", { class: "brush-sizes" });
    this.brushButtons = {};
    for (const size of BRUSH_SIZES) {
      this.brushButtons[size] = button("", {
        iconName: `size_${size}`, kind: "icon-only", title: `${size} × ${size}`, onClick: () => this.setBrush(size),
      });
      this.brushBar.append(this.brushButtons[size]);
    }
    // 没存上时，画布上方一直显示这一条，存上了才消失
    this.saveWarning = el("div", { class: "save-warning", role: "alert", "data-tr": "web_save_failed", text: tr("web_save_failed") });
    this.saveWarning.hidden = true;
    this.root.querySelector(".board-box").append(this.brushBar, this.saveWarning);
  }

  // ---------------------------------------------------------------- 打开和保存

  open(project) {
    this.project = project;
    this.game = new Game(project.picture, project.progress, this.app.settings.wrongMode);
    this.saved = this.game.painted.slice();      // 存档里的样子，用来判断有没有新填的格子
    this.saveWarning.hidden = true;
    this.wasComplete = this.game.isComplete();
    this.root.querySelector("#play-title").textContent = this.app.projectName(project);
    this.board.load(this.game);
    this.setTool("brush");
    this.setBrush(1);
    this.buildPalette();
    this.select(this.game.nextUnfinishedNumber(this.game.colorCount) || 1);
    this.updateProgress();
  }

  scheduleSave() {
    clearTimeout(this.saveTimer);
    this.saveTimer = setTimeout(() => this.saveNow(), SAVE_DELAY);
  }

  // 返回有没有存上。没存上（比如手机空间满了）就提醒，并且过几秒再试
  async saveNow() {
    clearTimeout(this.saveTimer);
    const { project, game } = this;
    if (!project || !game || this.replacing) return true;
    const painted = game.painted.slice();
    project.progress = game.toJSON();
    project.ratio = game.progress();
    project.completed = game.isComplete();
    let stored = true;
    try {
      await saveProject(project);
    } catch (error) {
      console.error(error);
      stored = false;
    }
    if (this.game !== game) return stored;       // 存的时候已经离开或者换了图
    this.saveWarning.hidden = stored;
    if (stored) {
      this.saved = painted;
    } else {
      clearTimeout(this.saveTimer);
      this.saveTimer = setTimeout(() => this.saveNow(), RETRY_DELAY);
    }
    return stored;
  }

  // 存档以后有没有新填的格子
  hasUnsaved() {
    return Boolean(this.game) && this.game.painted.some((value, i) => value !== this.saved[i]);
  }

  // 同步时把正开着的图换成另一台设备的进度。write() 负责写进存档，返回有没有写成。
  // 刚好又填了新的格子、或者正在画，就先不换。换的时候锁住画布，避免这一瞬间填的格子丢掉
  async replace(id, write, load) {
    if (this.project?.id !== id || this.game.stroke || this.board.locked || this.hasUnsaved()) return false;
    this.replacing = true;
    this.board.locked = true;
    try {
      if (!(await write())) return false;
      this.open(await load(id));
      return true;
    } finally {
      this.board.locked = false;
      this.replacing = false;
    }
  }

  async goBack() {
    if (this.board.locked || this.leaving) return;
    this.leaving = true;              // 存的时候又点了一次返回：不用理
    const stored = await this.saveNow();
    this.leaving = false;
    if (stored) this.leave();
    else this.askLeave();
  }

  // 没存上还要返回：让玩家自己决定
  askLeave() {
    dialog({
      title: tr("web_leave_title"), text: tr("web_leave_text"),
      buttons: [
        { label: tr("web_save_again"), kind: "primary", action: () => this.goBack() },
        { label: tr("web_leave_anyway"), kind: "danger", action: () => this.leave() },
        { label: tr("cancel") },
      ],
    });
  }

  leave() {
    clearTimeout(this.saveTimer);
    this.project = null;
    this.game = null;
    this.app.showHome();
  }

  setTool(tool) {
    this.board.tool = tool;
    for (const [name, item] of Object.entries(this.toolButtons)) item.classList.toggle("active", name === tool);
    this.brushBar.hidden = tool !== "brush";
  }

  setBrush(size) {
    this.board.brush = size;
    for (const [value, item] of Object.entries(this.brushButtons)) item.classList.toggle("active", Number(value) === size);
  }

  // ---------------------------------------------------------------- 颜色栏

  buildPalette() {
    const palette = this.root.querySelector("#palette");
    palette.replaceChildren();
    this.swatches.clear();
    this.game.picture.palette.forEach((color, index) => {
      const number = index + 1;
      const [r, g, b] = color;
      const light = 0.299 * r + 0.587 * g + 0.114 * b > 150;
      const swatch = el("button", { class: "swatch", type: "button", onclick: () => this.select(number) }, [
        el("span", { class: "swatch-color", style: `background: rgb(${r}, ${g}, ${b}); color: ${light ? "#222" : "#fff"}` },
          [el("span", { class: "swatch-number", text: String(number) })]),
        el("span", { class: "swatch-bar" }, [el("span", { class: "swatch-fill" })]),
      ]);
      palette.append(swatch);
      this.swatches.set(number, swatch);
      this.updateSwatch(number);
    });
  }

  updateSwatch(number) {
    const swatch = this.swatches.get(number);
    const total = this.game.cellsByNumber[number].length;
    const remaining = this.game.remainingCount(number);
    swatch.classList.toggle("done", remaining === 0);
    swatch.querySelector(".swatch-fill").style.width = `${(100 * (total - remaining)) / Math.max(1, total)}%`;
  }

  select(number) {
    this.board.select(number);
    for (const [n, swatch] of this.swatches) swatch.classList.toggle("selected", n === number);
    this.swatches.get(number)?.scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" });
  }

  updateProgress() {
    this.root.querySelector("#play-percent").textContent = tr("progress", { percent: Math.floor(this.game.progress() * 100) });
    this.root.querySelector("#play-undo").disabled = !this.game.history.length;
    this.root.querySelector("#play-redo").disabled = !this.game.redoStack.length;
    const done = this.game.isComplete();
    const hint = this.root.querySelector("#play-hint");
    hint.querySelector("span:last-child").textContent = tr(done ? "finished_menu" : "hint");
  }

  // ---------------------------------------------------------------- 画布传来的事件

  cellsChanged(changed) {
    if (changed.some((idx) => this.game.isCorrect(idx))) sound.pop();
    else if (changed.some((idx) => this.game.isWrong(idx))) sound.wrong();
    const numbers = new Set(changed.map((idx) => this.game.answer[idx]));
    for (const number of numbers) this.updateSwatch(number);
    this.updateProgress();
  }

  strokeEnded() {
    this.scheduleSave();
    sound.startStroke();
    this.updateProgress();
    if (this.game.isComplete()) {
      if (!this.wasComplete) {
        this.wasComplete = true;
        this.celebrate();
      }
      return;
    }
    this.wasComplete = false;
    const selected = this.board.selected;
    if (this.game.remainingCount(selected) === 0) {
      sound.colorDone();
      const following = this.game.nextUnfinishedNumber(selected);
      if (following !== null) this.select(following);
    }
  }

  // 画了一笔却一格都没填上：说明原因，免得以为坏了（几秒内只说一次）
  explainNothing(zoomedOut) {
    const done = this.game.isComplete();
    if ((!done && !zoomedOut) || Date.now() - (this.explained || 0) < 4000) return;
    this.explained = Date.now();
    toast(done ? tr("web_already_complete") : tr("web_nothing_here", { number: this.board.selected }));
  }

  // ---------------------------------------------------------------- 按钮

  apply(changed) {
    if (!changed.length) return;
    this.board.refreshCells(changed);
    for (let n = 1; n <= this.game.colorCount; n++) this.updateSwatch(n);
    this.updateProgress();
    this.scheduleSave();
  }

  undo() {
    if (!this.board.locked) this.apply(this.game.undo());
  }

  redo() {
    if (!this.board.locked) this.apply(this.game.redo());
  }

  bucket() {
    if (this.board.locked) return;
    const changed = this.game.bucket(this.board.selected);
    if (changed.length) {
      this.board.refreshCells(changed);
      this.cellsChanged(changed);
      this.strokeEnded();
    }
  }

  // 长按油漆桶：确认后按颜色一种一种快速填满，整个过程算一笔
  askFillAll() {
    if (this.board.locked || this.game.isComplete()) return;
    confirmDialog(tr("confirm_fill_all", { cells: this.game.totalRemaining() }), tr("fill_all"), () => this.fillAll());
  }

  fillAll() {
    const numbers = [];
    for (let n = 1; n <= this.game.colorCount; n++) if (this.game.remainingCount(n) > 0) numbers.push(n);
    if (!numbers.length) return;
    this.board.locked = true;
    this.game.beginStroke();
    const step = () => {
      const number = numbers.shift();
      this.select(number);
      const changed = this.game.fillNumber(number);
      this.board.refreshCells(changed);
      this.cellsChanged(changed);
      if (numbers.length) {
        setTimeout(step, Math.min(150, 2500 / (numbers.length + 1)));
        return;
      }
      this.game.endStroke();
      this.board.locked = false;
      this.strokeEnded();
    };
    step();
  }

  hint() {
    if (this.board.locked || this.game.isComplete()) return;
    const [row, col] = this.board.visibleCenter();
    const idx = this.game.findHint(this.board.selected, row, col);
    if (idx === null) return;
    const number = this.game.answer[idx];
    if (number !== this.board.selected) this.select(number);
    this.board.showHint(idx);
  }

  // ---------------------------------------------------------------- 完成

  celebrate() {
    this.saveNow();
    sound.complete();
    this.board.fit();
    confetti(this.root.querySelector(".board-box"));
    this.replay();
  }

  // 回放填色过程，然后弹出完成菜单。在画布上连点两下可以跳过
  replay() {
    toast(tr("skip_replay"));
    this.board.playReplay(this.game.replayFrames(90), 2800, () => setTimeout(() => this.showCompletion(), 400));
  }

  showCompletion() {
    if (!this.game) return;
    dialog({
      title: tr("picture_complete"),
      buttons: [
        ...exportButtons(this.game.picture, this.game.toJSON(), this.app.projectName(this.project)),
        { label: tr("replay"), action: () => this.replay() },
        { label: tr("back_to_gallery"), action: () => this.goBack() },
        { label: tr("keep_looking") },
      ],
    });
  }
}
