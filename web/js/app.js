// 网页版的入口：读取数据、切换页面、首页（图库、我的作品、名画）、设置。

import { greyOf } from "./game.js";
import { getLanguage, isTextOf, loadStrings, setLanguage, tr, translatePage } from "./i18n.js";
import { ImportScreen } from "./importer.js";
import { exportButtons } from "./exporting.js";
import { Music } from "./music.js";
import { searchArt, TOPICS } from "./online.js";
import { PlayScreen } from "./play.js";
import { checkRecord, recordRows } from "./record.js";
import * as sound from "./sound.js";
import {
  askToKeepData, deleteProject, findBySource, getProject, listProjects, loadSettings, newProject,
  loadSyncState, putProject, saveProject, saveSettings, saveSyncState, newId,
} from "./store.js";
import { Sync } from "./sync.js";
import { button, confirmDialog, dialog, drawThumbnail, el, icon, loadIcons, toast } from "./ui.js";

const SYNC_INTERVAL = 60000;          // 每隔多久自动同步一次（毫秒）
const VERSION = "__VERSION__";        // build_web.py 会换成真正的版本号

class App {
  constructor() {
    this.settings = loadSettings();
    this.library = null;
    this.tab = "library";
    this.category = "all";
    this.filter = "all";
    this.artCategory = "all";
    this.online = { query: null, page: 1, items: [], more: false, status: "" };   // 在线搜索名画
    this.artworks = [];
    this.showHidden = false;
  }

  async start() {
    await Promise.all([loadStrings(), loadIcons(), this.loadLibrary(), this.loadArtworks()]);
    setLanguage(this.settings.language);
    sound.setSoundEnabled(this.settings.sound);
    sound.setSoundVolume(this.settings.soundVolume);
    // iPhone 只在手指抬起来以后才允许出声，Android 按下去就可以，所以都听
    for (const name of ["pointerdown", "pointerup", "click"]) {
      document.addEventListener(name, () => sound.unlockAudio(), { capture: true });
    }
    this.music = new Music(this.settings);

    this.play = new PlayScreen(document.querySelector("#play"), this);
    this.importer = new ImportScreen(document.querySelector("#import"), this);
    this.sync = new Sync({ list: listProjects, get: getProject, put: putProject, remove: deleteProject, newId },
      { load: loadSyncState, save: saveSyncState });
    this.setupHome();
    this.setupSettings();
    this.applyIcons();
    translatePage();
    this.showHome();
    this.music.load();
    askToKeepData();
    this.registerServiceWorker();
    this.setupSync();
  }

  async loadLibrary() {
    const response = await fetch("data/library.json");
    this.library = await response.json();
    for (const picture of this.library.pictures) picture.greys = picture.palette.map(greyOf);
  }

  // 内置名画（来自 colornumber/core/artworks.py）：不用联网，在中国大陆也能用
  async loadArtworks() {
    try {
      const response = await fetch("data/artworks.json");
      this.artworks = await response.json();
    } catch {
      this.artworks = [];
    }
  }

  // 页面里写 data-icon="名字" 的地方放上像素图标
  applyIcons() {
    for (const element of document.querySelectorAll("[data-icon]")) element.prepend(icon(element.dataset.icon));
  }

  registerServiceWorker() {
    if (!("serviceWorker" in navigator) || location.protocol === "file:") return;
    navigator.serviceWorker.register("sw.js").catch(() => {});
  }

  showScreen(name) {
    for (const screen of document.querySelectorAll(".screen")) screen.hidden = screen.id !== name;
  }

  saveSettings() {
    saveSettings(this.settings);
  }

  projectName(project) {
    // 内置图的作品如果还是默认名字，就按当前语言显示（和桌面版一样）
    if (project.source.startsWith("library:")) {
      const key = `library_${project.source.slice(8)}`;
      if (isTextOf(key, project.name) || project.defaultName) return tr(key);
    }
    return project.name;
  }

  // ---------------------------------------------------------------- 首页

  setupHome() {
    const home = document.querySelector("#home");
    home.querySelector("#home-import").addEventListener("click", () => this.importer.choosePhoto());
    home.querySelector("#home-settings").addEventListener("click", () => this.showSettings());
    for (const tab of home.querySelectorAll("[data-tab]")) {
      tab.addEventListener("click", () => {
        this.tab = tab.dataset.tab;
        this.refreshHome();
      });
    }
    home.querySelector("#home-show-hidden").addEventListener("click", () => {
      this.showHidden = !this.showHidden;
      this.refreshHome();
    });

    const categories = home.querySelector("#home-categories");
    for (const name of ["all", ...this.library.categories]) {
      categories.append(el("button", {
        class: "chip", type: "button", "data-category": name, "data-tr": `category_${name}`,
        onclick: () => {
          this.category = name;
          this.refreshHome();
        },
      }));
    }
    const artCategories = home.querySelector("#home-art-categories");
    const artTabs = [["all", "category_all"], ["east", "art_east"], ["west", "art_west"], ["online", "web_search_online"]];
    for (const [name, key] of artTabs) {
      artCategories.append(el("button", {
        class: "chip", type: "button", "data-art-category": name, "data-tr": key,
        onclick: () => {
          this.artCategory = name;
          this.refreshHome();
        },
      }));
    }
    const search = home.querySelector("#home-search");
    search.addEventListener("submit", (event) => {
      event.preventDefault();
      const input = search.querySelector("input");
      input.blur();
      if (input.value.trim()) this.searchOnline(input.value.trim());
    });
    const filters = home.querySelector("#home-filters");
    for (const [name, key] of [["all", "filter_all"], ["in_progress", "filter_in_progress"], ["completed", "filter_completed"]]) {
      filters.append(el("button", {
        class: "chip", type: "button", "data-filter": name, "data-tr": key,
        onclick: () => {
          this.filter = name;
          this.refreshHome();
        },
      }));
    }
  }

  showHome() {
    this.showScreen("home");
    this.refreshHome();
    this.syncNow();
  }

  async refreshHome() {
    const home = document.querySelector("#home");
    for (const tab of home.querySelectorAll("[data-tab]")) tab.classList.toggle("active", tab.dataset.tab === this.tab);
    for (const chip of home.querySelectorAll("[data-category]")) chip.classList.toggle("active", chip.dataset.category === this.category);
    for (const chip of home.querySelectorAll("[data-filter]")) chip.classList.toggle("active", chip.dataset.filter === this.filter);
    for (const chip of home.querySelectorAll("[data-art-category]")) {
      chip.classList.toggle("active", chip.dataset.artCategory === this.artCategory);
    }
    home.querySelector("#home-categories").hidden = this.tab !== "library";
    home.querySelector("#home-filters").hidden = this.tab !== "works";
    home.querySelector("#home-art-categories").hidden = this.tab !== "art";
    const online = this.tab === "art" && this.artCategory === "online";
    home.querySelector("#home-search").hidden = !online;
    const credit = home.querySelector("#home-art-credit");
    credit.hidden = this.tab !== "art";
    credit.dataset.tr = online ? "web_online_credit" : "art_builtin_credit";
    credit.textContent = tr(credit.dataset.tr);

    const projects = await listProjects();
    const grid = home.querySelector("#home-grid");
    grid.replaceChildren();
    let hiddenCount = 0;
    if (this.tab === "library") {
      for (const picture of this.library.pictures) {
        if (this.category !== "all" && picture.category !== this.category) continue;
        const key = `library:${picture.key}`;
        const hidden = this.settings.hidden.includes(key);
        if (hidden) hiddenCount += 1;
        if (hidden && !this.showHidden) continue;
        const project = projects.find((item) => item.source === key);
        grid.append(this.card({
          picture, painted: project?.progress.painted, name: tr(`library_${picture.key}`),
          status: statusText(project), hidden,
          onOpen: () => this.openLibrary(picture),
          onMenu: () => this.libraryMenu(picture, key),
        }));
      }
    } else if (online) {
      this.fillOnline(grid);
    } else if (this.tab === "art") {
      for (const entry of this.artworks) {
        if (this.artCategory !== "all" && entry.category !== this.artCategory) continue;
        grid.append(this.artCard(entry));
      }
    } else {
      let shown = projects;
      if (this.filter === "in_progress") shown = shown.filter((project) => !project.completed);
      if (this.filter === "completed") shown = shown.filter((project) => project.completed);
      hiddenCount = shown.filter((project) => this.settings.hidden.includes(`project:${project.id}`)).length;
      if (!this.showHidden) shown = shown.filter((project) => !this.settings.hidden.includes(`project:${project.id}`));
      if (!shown.length) grid.append(el("p", { class: "empty", text: tr("no_works") }));
      for (const project of shown) {
        const picture = project.picture;
        picture.greys = picture.greys || picture.palette.map(greyOf);
        grid.append(this.card({
          picture, painted: project.progress.painted, name: this.projectName(project),
          status: statusText(project), hidden: this.settings.hidden.includes(`project:${project.id}`),
          onOpen: () => this.openProject(project),
          onMenu: () => this.projectMenu(project),
        }));
      }
    }
    const toggle = home.querySelector("#home-show-hidden");
    toggle.hidden = !hiddenCount && !this.showHidden;
    toggle.classList.toggle("active", this.showHidden);
    toggle.textContent = tr("show_hidden", { count: hiddenCount });
  }

  card({ picture, painted, name, status, hidden, onOpen, onMenu }) {
    const thumbnail = el("canvas", { class: "thumbnail" });
    drawThumbnail(thumbnail, picture, painted, picture.greys);
    const more = el("button", { class: "more", type: "button", "aria-label": "…", text: "…" });
    more.addEventListener("click", (event) => {
      event.stopPropagation();
      onMenu();
    });
    const card = el("div", { class: hidden ? "card hidden-card" : "card", role: "button", tabindex: "0" }, [
      el("div", { class: "thumbnail-box" }, [thumbnail]),
      el("div", { class: "card-row" }, [
        el("div", { class: "card-text" }, [el("strong", { text: name }), el("small", { text: status })]),
        more,
      ]),
    ]);
    card.addEventListener("click", onOpen);
    return card;
  }

  // ---------------------------------------------------------------- 名画

  artText(entry, field) {
    return entry[field][getLanguage()] || entry[field].en;
  }

  artCard(entry) {
    const details = [this.artText(entry, "artist"), this.artText(entry, "date")].filter(Boolean).join(", ");
    const card = this.pictureCard(`art/thumbs/${entry.file}`, this.artText(entry, "title"), details);
    card.addEventListener("click", () => this.artDialog(entry));
    return card;
  }

  // 一张名画的卡片：图、名字、作者和年代
  pictureCard(src, title, details) {
    return el("div", { class: "card", role: "button", tabindex: "0" }, [
      el("div", { class: "thumbnail-box" }, [el("img", { class: "thumbnail photo", src, alt: "", loading: "lazy" })]),
      el("div", { class: "card-row" }, [
        el("div", { class: "card-text" }, [el("strong", { text: title }), el("small", { text: details })]),
      ]),
    ]);
  }

  // 显示完整的署名（台北故宫的画必须照院方的格式署名），然后做成填色图
  artDialog(entry) {
    const title = this.artText(entry, "title");
    const details = [this.artText(entry, "artist"), this.artText(entry, "date")].filter(Boolean).join(", ");
    const credit = el("div", { class: "credit" }, [
      el("p", { class: "credit", text: entry.credit }),
      el("p", { class: "credit", text: tr(`art_license_${entry.museum}`) }),
      el("p", { class: "credit", text: tr("art_changes") }),
      el("p", { class: "credit" }, [el("a", { href: entry.source, target: "_blank", rel: "noopener", text: tr("art_source") })]),
    ]);
    dialog({
      title, text: details, content: credit,
      buttons: [
        { label: tr("cancel") },
        { label: tr("online_use"), kind: "primary", action: () => this.importArtwork(`art/${entry.file}`, title) },
      ],
    });
  }

  // ---------------------------------------------------------------- 在线搜索名画

  async searchOnline(query, page = 1) {
    const request = { query, page, items: page > 1 ? this.online.items : [], more: false, status: tr("online_loading") };
    this.online = request;
    this.refreshHome();
    try {
      const { items, more } = await searchArt(query, page);
      request.items = [...request.items, ...items];
      request.more = more;
      request.status = request.items.length ? "" : tr("online_no_results");
    } catch {
      request.status = tr("web_online_error");
      if (page > 1) {
        request.page -= 1;              // 加载更多失败：还可以再点一次
        request.more = request.items.length > 0;
      }
    }
    if (this.online === request && this.tab === "art" && this.artCategory === "online") {
      const grid = document.querySelector("#home-grid");
      const scroll = grid.scrollTop;
      await this.refreshHome();
      grid.scrollTop = page > 1 ? scroll : 0;
    }
  }

  fillOnline(grid) {
    const { query, page, items, more, status } = this.online;
    grid.append(el("div", { class: "chips load-more" }, TOPICS.map(([key, words]) => el("button", {
      class: query === words ? "chip small active" : "chip small", type: "button", text: tr(key),
      onclick: () => this.searchOnline(words),
    }))));
    for (const item of items) {
      const card = this.pictureCard(item.thumbnail, item.title, item.details);
      card.addEventListener("click", () => dialog({
        title: item.title, text: item.details,
        content: el("div", { class: "credit" }, [
          el("p", { class: "credit", text: `${item.license} · ${tr("web_online_free")}` }),
          el("p", { class: "credit" }, [el("a", { href: item.page, target: "_blank", rel: "noopener", text: tr("web_online_source") })]),
        ]),
        buttons: [
          { label: tr("cancel") },
          { label: tr("online_use"), kind: "primary", action: () => this.importArtwork(item.image, item.title) },
        ],
      }));
      grid.append(card);
    }
    if (status) grid.append(el("p", { class: "empty", text: status }));
    if (more) {
      const load = button(tr("online_load_more"), { kind: "load-more", onClick: () => this.searchOnline(query, page + 1) });
      grid.append(load);
    }
  }

  async importArtwork(url, title) {
    try {
      toast(tr("online_downloading"));
      const response = await fetch(url);
      if (!response.ok) throw new Error(response.statusText);
      const file = new File([await response.blob()], `${title}.jpg`, { type: "image/jpeg" });
      this.importer.load(file, title.slice(0, 40).trim());
    } catch {
      toast(tr("web_online_error"));
    }
  }

  async openLibrary(picture) {
    const source = `library:${picture.key}`;
    let project = await findBySource(source);
    if (!project) {
      const { width, height, palette, numbers } = picture;
      project = newProject({ width, height, palette, numbers }, tr(`library_${picture.key}`), source);
      project.defaultName = true;
      if (!(await this.store(project))) return;
    }
    this.openProject(project);
  }

  // 存一个作品；没存上就说一声。返回有没有存上
  async store(project) {
    try {
      await saveProject(project);
      return true;
    } catch (error) {
      console.error(error);
      toast(tr("web_store_failed"));
      return false;
    }
  }

  async openProject(project) {
    const fresh = (await getProject(project.id)) || project;
    this.showScreen("play");
    this.play.open(fresh);
  }

  setHidden(key, hidden) {
    this.settings.hidden = this.settings.hidden.filter((item) => item !== key);
    if (hidden) this.settings.hidden.push(key);
    this.saveSettings();
    this.refreshHome();
  }

  hideButton(key) {
    const hidden = this.settings.hidden.includes(key);
    return { label: tr(hidden ? "unhide" : "hide"), action: () => this.setHidden(key, !hidden) };
  }

  libraryMenu(picture, key) {
    dialog({
      title: tr(`library_${picture.key}`),
      buttons: [
        { label: tr("open_picture"), kind: "primary", action: () => this.openLibrary(picture) },
        this.hideButton(key),
        { label: tr("cancel") },
      ],
    });
  }

  projectMenu(project) {
    const name = this.projectName(project);
    const buttons = [{ label: tr("continue"), kind: "primary", action: () => this.openProject(project) }];
    if (project.completed) {
      buttons.push(...exportButtons(project.picture, project.progress, name).map((item) => ({ ...item, kind: "" })));
    }
    buttons.push(
      { label: tr("rename"), action: () => this.rename(project) },
      { label: tr("properties"), action: () => this.showProperties(project) },
      { label: tr("restart"), action: () => confirmDialog(tr("confirm_restart", { name }), tr("restart"), () => this.restart(project)) },
      this.hideButton(`project:${project.id}`),
      {
        label: tr("delete"), kind: "danger",
        action: () => confirmDialog(tr("confirm_delete", { name }), tr("delete"), () => this.remove(project), { danger: true }),
      },
      { label: tr("cancel") },
    );
    dialog({ title: name, buttons });
  }

  // 作品的大小、创建时间，和导入照片时用的参数
  showProperties(project) {
    const { width, height, palette } = project.picture;
    const record = checkRecord(project.import);
    const created = new Date(project.created).toLocaleString(getLanguage() === "zh" ? "zh-CN" : "en-GB", { dateStyle: "medium", timeStyle: "short" });
    const rows = [
      [tr("info_size"), tr("info_size_value", { width, height, colors: palette.length })],
      [tr("info_created"), created],
      ...(record ? recordRows(record, tr) : []),
    ];
    const table = el("dl", { class: "properties" }, rows.flatMap(([name, value]) => [el("dt", { text: name }), el("dd", { text: value })]));
    dialog({
      title: tr("properties"), text: record ? "" : tr("info_no_record"), content: table,
      buttons: [{ label: tr("ok"), kind: "primary" }],
    });
  }

  rename(project) {
    const input = el("input", { class: "text-input", type: "text", value: this.projectName(project), maxlength: "60" });
    dialog({
      title: tr("rename"), content: input,
      buttons: [
        { label: tr("cancel") },
        {
          label: tr("ok"), kind: "primary",
          action: async () => {
            const name = input.value.trim();
            if (!name) return;
            project.name = name;
            project.defaultName = false;
            await this.store(project);
            this.refreshHome();
            this.syncNow();
          },
        },
      ],
    });
    setTimeout(() => input.focus(), 50);
  }

  async restart(project) {
    project.progress = { painted: new Array(project.picture.numbers.length).fill(0), history: [], redo: [] };
    project.completed = false;
    project.ratio = 0;
    await this.store(project);
    this.refreshHome();
    this.syncNow();
  }

  async remove(project) {
    await deleteProject(project.id);
    this.sync.markDeleted(project.id);
    this.syncNow();
    this.setHidden(`project:${project.id}`, false);
  }

  // ---------------------------------------------------------------- 设置

  setupSettings() {
    const page = document.querySelector("#settings");
    page.querySelector("#settings-back").addEventListener("click", () => this.showHome());
    const rows = page.querySelector("#settings-rows");
    // 一行选项。warn(value) 返回警告文字时，先问玩家要不要继续
    const choice = (titleKey, options, name, onChange = () => {}, warn = () => null) => {
      const chips = options.map(([value, label]) => el("button", {
        class: "chip", type: "button", ...(typeof label === "string" ? { "data-tr": label } : { text: String(label) }),
        onclick: () => {
          const apply = () => {
            this.settings[name] = value;
            this.saveSettings();
            this.refreshSettings();
            onChange(value);
          };
          const warning = warn(value);
          if (warning && this.settings[name] !== value) confirmDialog(warning, tr("ok"), apply, { title: tr("warning") });
          else apply();
        },
      }));
      this.settingRows.push(() => chips.forEach((chip, i) => chip.classList.toggle("active", options[i][0] === this.settings[name])));
      const row = el("div", { class: "setting" }, [el("h3", { "data-tr": titleKey }), el("div", { class: "chips" }, chips)]);
      rows.append(row);
      return row;
    };
    const volume = (row, labelKey, name, onChange) => {
      const slider = el("input", {
        class: "volume", type: "range", min: "0", max: "1", step: "0.05", value: String(this.settings[name]),
      });
      slider.addEventListener("input", () => {
        this.settings[name] = Number(slider.value);
        onChange();
      });
      slider.addEventListener("change", () => this.saveSettings());
      row.append(el("label", { class: "note" }, [el("span", { "data-tr": labelKey }), slider]));
    };

    this.settingRows = [];
    choice("language", [["zh", "web_language_zh"], ["en", "web_language_en"]], "language", (value) => {
      setLanguage(value);
      translatePage();
      page.querySelector("#settings-version").textContent = tr("version", { version: VERSION });
      this.refreshSettings();
      this.refreshHome();
    });
    this.setupSyncSettings(rows);
    choice("wrong_mode", [["block", "wrong_block"], ["allow", "wrong_allow"]], "wrongMode");
    choice("grid_limit", [128, 256, 512].map((value) => [value, value]), "gridLimit", undefined, (value) => (value > 128
      ? tr("grid_warning", { value, cells_wan: (value * value / 10000).toFixed(1), cells_k: Math.round(value * value / 1000) })
      : null));
    choice("color_limit", [36, 48, 64].map((value) => [value, value]), "colorLimit", undefined,
      (value) => (value > 36 ? tr("color_warning") : null));
    const soundRow = choice("sound", [[true, "on"], [false, "off"]], "sound", (value) => sound.setSoundEnabled(value));
    volume(soundRow, "sound_volume", "soundVolume", () => {
      sound.setSoundVolume(this.settings.soundVolume);
      sound.pop();
    });
    const musicRow = choice("music", [[true, "on"], [false, "off"]], "music", () => this.music.update());
    volume(musicRow, "music_volume", "musicVolume", () => this.music.updateVolume());
    const sourceRow = choice("music_source", [["all", "source_all"], ["featured", "source_featured"],
      ["synth", "source_synth"], ["mine", "source_mine"]], "musicSource", () => this.music.update());
    this.setupMusicList(sourceRow);
    rows.append(el("div", { class: "setting" }, [
      el("h3", { "data-tr": "web_install_title" }),
      el("p", { class: "note", "data-tr": "web_install_ios" }),
      el("p", { class: "note", "data-tr": "web_install_android" }),
    ]));
    // Android 的 Chrome 可以直接弹出"安装"
    window.addEventListener("beforeinstallprompt", (event) => {
      event.preventDefault();
      const install = button(tr("web_install_button"), { kind: "primary", onClick: () => event.prompt() });
      rows.append(install);
    });
    page.querySelector("#settings-version").textContent = tr("version", { version: VERSION });
  }

  // ---------------------------------------------------------------- 同步（见 sync.js）

  // 自动同步的时机：打开游戏、回到首页、删除或改名之后、从别的 App 切回来、恢复网络、每隔一分钟
  setupSync() {
    document.addEventListener("visibilitychange", () => this.syncNow());       // 切走时也试着传一次
    window.addEventListener("online", () => this.syncNow());
    setInterval(() => !document.hidden && this.syncNow(), SYNC_INTERVAL);
  }

  // 同步一次；action 是同步之前要先做的事（第一次连接）
  async syncNow(action = null) {
    if (!this.sync || (!action && !this.sync.connected)) return;
    if (this.syncBusy) {                      // 正在同步：做完以后再来一次
      this.syncAgain = true;
      return;
    }
    this.syncBusy = true;
    this.syncError = "";
    this.refreshSync();
    try {
      if (action) await action();
      if (this.play.hasUnsaved()) await this.play.saveNow();
      const result = await this.sync.run({
        isOpen: (id) => this.play.project?.id === id,
        replaceOpen: (id, write) => this.play.replace(id, write, getProject),
        copyName: (name) => tr("sync_copy_name", { name }),
      });
      this.syncFailed = result.failed;
      if (result.changed && !document.querySelector("#home").hidden) await this.refreshHome();
    } catch (error) {
      if (!error.code) console.error(error);
      this.syncError = typeof error.code === "string" ? error.code : "server";
    }
    this.syncBusy = false;
    this.refreshSync();
    if (this.syncAgain) {
      this.syncAgain = false;
      setTimeout(() => this.syncNow(), 1000);
    }
  }

  setupSyncSettings(rows) {
    const status = el("p", { class: "note" });
    const account = el("p", { class: "note" });
    const input = el("input", {
      class: "text-input", type: "password", autocomplete: "off", autocapitalize: "off", "data-tr-placeholder": "sync_token",
    });
    const named = (key, kind, onClick) => {
      const item = button("", { kind, onClick });
      item.append(el("span", { "data-tr": key }));
      return item;
    };
    const connect = named("sync_connect", "primary", () => {
      const token = input.value;
      if (!token.trim()) return;
      this.syncNow(async () => {
        await this.sync.connect(token);
        input.value = "";
      });
    });
    const now = named("sync_now", "primary", () => this.syncNow());
    const leave = named("sync_disconnect", "", () => confirmDialog(tr("sync_confirm_disconnect"), tr("sync_disconnect"), () => {
      this.sync.disconnect();
      this.syncError = "";
      this.refreshSync();
    }));
    const guide = el("a", { class: "note", target: "_blank", rel: "noopener", "data-tr": "sync_guide" });
    const off = el("div", {}, [input, el("div", { class: "chips sync-buttons" }, [connect, guide])]);
    const on = el("div", {}, [account, el("div", { class: "chips sync-buttons" }, [now, leave])]);
    rows.append(el("div", { class: "setting" }, [el("h3", { "data-tr": "sync_title" }), off, on, status]));

    this.refreshSync = () => {
      const { connected } = this.sync;
      const { login, last } = this.sync.state;
      off.hidden = connected;
      on.hidden = !connected;
      connect.disabled = now.disabled = Boolean(this.syncBusy);
      guide.href = tr("sync_guide_url");
      account.textContent = tr("sync_account", { login });
      if (this.syncBusy) status.textContent = tr("sync_running");
      else if (this.syncError) status.textContent = tr(`sync_error_${this.syncError}`);
      else if (!connected) status.textContent = tr("sync_about");
      else if (last) {
        const time = new Date(last).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
        status.textContent = tr("sync_done", { time }) + (this.syncFailed ? ` ${tr("sync_failed_some", { count: this.syncFailed })}` : "");
      } else status.textContent = "";
    };
    this.settingRows.push(this.refreshSync);
  }

  // 歌单：点一首就放它；自己导入的可以删除
  setupMusicList(row) {
    const status = el("span", { class: "note" });
    const next = button("", { onClick: () => this.music.next() });
    next.append(el("span", { "data-tr": "next_track" }));
    const list = el("div", { class: "tracks" });
    const input = el("input", { type: "file", accept: "audio/*,.mp3,.m4a,.aac,.wav,.flac,.ogg", multiple: "", hidden: "" });
    const count = el("p", { class: "note" });
    const add = button("", { kind: "primary", onClick: () => input.click() });
    add.append(el("span", { "data-tr": "import_music" }));
    input.addEventListener("change", async () => {
      const files = [...input.files];
      input.value = "";
      if (!files.length) return;
      count.textContent = tr("importing_music");
      const failed = await this.music.importFiles(files);
      if (failed.length) dialog({ text: tr("import_music_failed", { files: failed.join("\n") }), buttons: [{ label: tr("ok"), kind: "primary" }] });
    });
    row.append(el("div", { class: "track", style: "margin-top: 10px" }, [next]), status, list, count, add, input);

    const refresh = () => {
      const { music } = this;
      const playing = music.all.find((track) => track.key === music.current);
      const mine = music.all.filter((track) => track.source === "mine").length;
      next.disabled = !this.settings.music;
      if (!this.settings.music) status.textContent = tr("music_is_off");
      else if (playing) status.textContent = tr("now_playing", { track: music.title(playing) });
      else status.textContent = tr(this.settings.musicSource === "mine" && !mine ? "no_my_music" : "nothing_playing");
      count.textContent = tr("web_my_music_count", { count: mine });
      list.replaceChildren(...music.tracks().map((track) => {
        const active = track === playing;
        const title = track.source === "synth" ? `${music.title(track)} · ${tr("source_synth")}` : music.title(track);
        const play = button(title, { iconName: active ? "playing" : "play", kind: active ? "playing" : "", onClick: () => {
          this.settings.music = true;             // 音乐关着的话先打开
          this.saveSettings();
          music.playTrack(track.key);
          this.refreshSettings();
        } });
        const remove = track.source === "mine" ? button(tr("delete"), {
          onClick: () => confirmDialog(tr("confirm_delete_music", { name: track.title }), tr("delete"),
            () => music.remove(track), { danger: true }),
        }) : null;
        return el("div", { class: "track" }, [play, remove]);
      }));
    };
    this.settingRows.push(refresh);
    this.music.onChange = refresh;
  }

  refreshSettings() {
    for (const refresh of this.settingRows) refresh();
  }

  showSettings() {
    this.refreshSettings();
    this.showScreen("settings");
  }
}

function statusText(project) {
  if (!project || !project.ratio) return tr("not_started");
  if (project.completed) return tr("completed");
  return tr("percent_done", { percent: Math.floor(project.ratio * 100) });
}

const app = new App();
window.colorNumber = app;          // 方便在浏览器的开发者工具里查看（调试用）
app.start().catch((error) => {
  document.body.textContent = `Color Number could not start: ${error.message || error}`;
});
