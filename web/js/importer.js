// 导入照片页面：选一张照片，调格子数、颜色数和风格，预览转换结果，然后开始填色。
// 转换在后台线程里用 Pyodide 运行桌面版的 converter.py（见 convert-worker.js）。

import { tr } from "./i18n.js";
import { Cropper, ZoomView } from "./preview.js";
import { newProject } from "./store.js";
import { toast } from "./ui.js";

// 滑块：名字 → [选项的键, 默认值]。亮度这几个显示成百分比，100 就是不变
const SLIDERS = {
  grid: ["grid_size", 48],
  colors: ["color_count", 16],
  strength: ["strength", 50],
  brightness: ["brightness", 100],
  contrast: ["contrast", 100],
  saturation: ["saturation", 100],
};
const RECOMMEND_DELAY = 700;        // 停下来这么多毫秒以后才算推荐的颜色数，免得拖滑块时卡

// 和后台线程说话：每个请求有一个编号，结果回来时按编号找到对应的 Promise
class Converter {
  constructor(onProgress) {
    this.worker = null;
    this.nextId = 1;
    this.pending = new Map();
    this.onProgress = onProgress;
  }

  call(action, data) {
    if (!this.worker) {
      this.worker = new Worker("js/convert-worker.js");
      this.worker.onmessage = (event) => {
        const { id, type, stage, result, error } = event.data;
        if (type === "progress") {
          this.onProgress(stage);
          return;
        }
        const request = this.pending.get(id);
        this.pending.delete(id);
        if (error) request.reject(new Error(error));
        else request.resolve(result);
      };
    }
    return new Promise((resolve, reject) => {
      const id = this.nextId++;
      this.pending.set(id, { resolve, reject });
      this.worker.postMessage({ id, action, data }, data instanceof ArrayBuffer ? [data] : []);
    });
  }
}

export class ImportScreen {
  // app: {showHome(), openProject(project), settings, saveSettings()}
  constructor(root, app) {
    this.root = root;
    this.app = app;
    this.converter = new Converter((stage) => this.showStage(stage));
    this.style = app.settings.convertStyle;
    this.clean = true;
    this.picture = null;
    this.photoId = 0;
    this.heads = [];
    this.busy = false;
    this.again = false;

    const find = (selector) => root.querySelector(selector);
    this.input = find("#photo-input");
    this.input.addEventListener("change", () => {
      const file = this.input.files[0];
      this.input.value = "";
      if (file) this.load(file);
    });
    find("#import-back").addEventListener("click", () => this.leave());
    find("#import-choose").addEventListener("click", () => this.input.click());
    find("#import-start").addEventListener("click", () => this.start());
    find("#import-use-recommended").addEventListener("click", () => {
      if (this.recommended) this.setSlider("colors", this.recommended);
    });
    find("#import-defaults").addEventListener("click", () => this.resetDefaults());
    find("#import-clean").addEventListener("click", () => {
      this.clean = !this.clean;
      this.updateChips();
      this.convert();
    });
    find("#import-easy").addEventListener("click", () => {
      this.app.settings.easyFill = !this.app.settings.easyFill;
      this.app.saveSettings();
      this.updateChips();
      this.convert();
    });
    find("#import-ai").addEventListener("click", () => this.toggleAi());
    find("#import-head").addEventListener("click", () => this.cropToHead());
    this.setupSliders();
    for (const chip of root.querySelectorAll("[data-style]")) {
      chip.addEventListener("click", () => this.setStyle(chip.dataset.style));
    }

    // 上面的大图：预览、按住看原图、裁剪
    this.box = find(".import-preview");
    this.zoom = new ZoomView(this.box, find("#import-view"));
    this.cropper = new Cropper(find("#import-crop"), () => {
      this.zoom.reset();
      this.convert();
    });
    find("#import-crop-toggle").addEventListener("click", () => this.showCropper(!this.cropping));
    find("#import-crop-reset").addEventListener("click", () => {
      this.cropper.reset();
      this.convert();
    });
    const compare = find("#import-compare");
    const showOriginal = (on) => this.box.classList.toggle("original", on);
    compare.addEventListener("pointerdown", () => showOriginal(true));
    for (const name of ["pointerup", "pointerleave", "pointercancel"]) {
      compare.addEventListener(name, () => showOriginal(false));
    }
    compare.addEventListener("contextmenu", (event) => event.preventDefault());
  }

  // 每个滑块旁边的数字可以直接输入
  setupSliders() {
    this.sliders = {};
    for (const name of Object.keys(SLIDERS)) {
      const slider = this.root.querySelector(`#import-${name}`);
      const number = this.root.querySelector(`#import-${name}-value`);
      slider.addEventListener("input", () => { number.value = slider.value; });
      slider.addEventListener("change", () => this.convert());
      number.addEventListener("focus", () => number.select());
      number.addEventListener("keydown", (event) => event.key === "Enter" && number.blur());
      number.addEventListener("change", () => {
        if (number.value !== "") slider.value = number.value;     // 浏览器会限制在允许的范围内
        number.value = slider.value;
        this.convert();
      });
      this.sliders[name] = { slider, number };
    }
  }

  value(name) {
    return Number(this.sliders[name].slider.value);
  }

  setSlider(name, value, { convert = true } = {}) {
    const { slider, number } = this.sliders[name];
    slider.value = value;
    number.value = slider.value;
    if (convert) this.convert();
  }

  // 首页点"导入照片"：直接打开手机的相册 / 文件选择
  choosePhoto() {
    this.input.click();
  }

  leave() {
    this.photoId += 1;              // 还没做完的转换作废
    this.photoSize = null;
    clearTimeout(this.recommendTimer);
    this.app.showHome();
  }

  setStyle(style) {
    this.style = style;
    this.app.settings.convertStyle = style;      // 记住选择，下次导入还用它
    this.app.saveSettings();
    this.updateChips();
    this.convert();
  }

  updateChips() {
    for (const chip of this.root.querySelectorAll("[data-style]")) {
      chip.classList.toggle("active", chip.dataset.style === this.style);
    }
    this.root.querySelector("#import-clean").classList.toggle("active", this.clean);
    this.root.querySelector("#import-easy").classList.toggle("active", this.app.settings.easyFill);
    const { animeFaces } = this.app.settings;
    this.root.querySelector("#import-ai").classList.toggle("active", animeFaces);
    this.root.querySelector("#import-ai-status").hidden = !animeFaces;
    this.root.querySelector("#import-head").hidden = !animeFaces || !this.image || !this.heads.length;
    const row = this.root.querySelector("#import-strength-row");
    row.querySelector("span").textContent = tr(this.style === "clear" ? "detail" : "smoothness");
    row.hidden = this.style === "classic";       // 经典风格没有这个选项
  }

  // 设置里改了上限时，滑块也跟着变
  updateLimits() {
    for (const [name, limit] of [["grid", this.app.settings.gridLimit], ["colors", this.app.settings.colorLimit]]) {
      this.sliders[name].slider.max = this.sliders[name].number.max = limit;
      this.setSlider(name, this.value(name), { convert: false });
    }
  }

  resetDefaults() {
    for (const [name, [, value]] of Object.entries(SLIDERS)) this.setSlider(name, value, { convert: false });
    this.clean = true;
    this.app.settings.easyFill = true;       // setStyle 会保存设置
    if (this.cropper.image) this.cropper.reset();
    this.setStyle("smooth");
  }

  // ---------------------------------------------------------------- 动漫脸识别

  toggleAi() {
    this.app.settings.animeFaces = !this.app.settings.animeFaces;
    this.app.saveSettings();
    this.updateChips();
    if (this.app.settings.animeFaces && !this.analyzed) this.analyze();
    else if (this.heads.length) this.convert();
  }

  // 在后台找动漫脸。第一次要下载识别工具，这期间照常可以预览和调整；失败了也不影响转换
  async analyze() {
    if (!this.photoSize || this.analyzing === this.photoId) return;
    const photoId = this.photoId;
    this.analyzing = photoId;
    const status = this.root.querySelector("#import-ai-status");
    status.textContent = tr(this.recognizerReady ? "web_ai_looking" : "web_ai_loading");
    try {
      const { faces, heads } = await this.converter.call("analyze");
      this.recognizerReady = true;
      if (photoId !== this.photoId) return;
      this.analyzed = true;
      this.heads = heads;
      status.textContent = tr(faces ? "web_ai_found" : "web_ai_none", { faces });
      this.updateChips();
      if (faces && this.app.settings.animeFaces) this.convert();
    } catch {
      if (photoId === this.photoId) status.textContent = tr("web_ai_failed");
    } finally {
      if (this.analyzing === photoId) this.analyzing = null;
    }
  }

  // 把裁剪框移到头部。先裁最大的脸，再点一次换到下一张
  cropToHead() {
    this.cropper.crop = [...this.heads[this.nextHead % this.heads.length]];
    this.nextHead += 1;
    this.cropper.draw();
    this.zoom.reset();
    this.convert();
  }

  showCropper(on) {
    this.cropping = on;
    this.root.querySelector("#import-view").hidden = on;
    this.root.querySelector("#import-compare").hidden = on;
    this.root.querySelector("#import-crop").hidden = !on;
    this.root.querySelector("#import-crop-reset").hidden = !on;
    const toggle = this.root.querySelector("#import-crop-toggle");
    toggle.textContent = tr(on ? "web_crop_done" : "web_crop");
    toggle.classList.toggle("active", on);
    if (on) this.cropper.draw();
    else if (this.picture) this.showPicture(this.picture);
  }

  showStage(stage) {
    const status = this.root.querySelector("#import-status");
    const messages = {
      python: "web_loading_converter",
      packages: "web_loading_converter",
      code: "web_loading_converter",
      ready: "web_converting",
    };
    if (messages[stage]) status.textContent = tr(messages[stage]);
  }

  async load(file, name = file.name.replace(/\.[^.]+$/, "")) {
    this.app.showScreen("import");
    this.photoId += 1;
    const photoId = this.photoId;
    this.picture = null;
    this.photoSize = null;
    this.recommended = 0;
    this.recommendKey = null;
    this.image = null;
    this.heads = [];                // 每张脸"裁到头部"的范围
    this.nextHead = 0;
    this.analyzed = false;
    this.root.querySelector("#import-ai-status").textContent = "";
    this.updateLimits();
    this.updateChips();
    this.showCropper(false);
    this.zoom.reset();
    this.root.querySelector("#import-crop-toggle").hidden = true;
    this.root.querySelector("#import-recommend").hidden = true;
    this.root.querySelector("#import-start").disabled = true;
    this.root.querySelector("#import-name").value = name;
    this.root.querySelector(".import-controls").scrollTop = 0;
    this.clearPreview();
    this.root.querySelector("#import-status").textContent = tr("web_converting");
    try {
      const image = await decodeImage(file);
      const bytes = await this.photoBytes(file, image);
      const size = await this.converter.call("load", bytes);
      if (photoId !== this.photoId) return;
      this.photoSize = size;
      this.image = image;
      if (image) this.cropper.setImage(image, size.width, size.height);
      this.root.querySelector("#import-crop-toggle").hidden = !image;
      await this.convert();
      if (photoId === this.photoId && this.app.settings.animeFaces) this.analyze();
    } catch (error) {
      if (photoId !== this.photoId) return;
      this.root.querySelector("#import-status").textContent = tr("web_convert_failed");
      toast(String(error.message || error).slice(-160));
    }
  }

  // Python 认识常见的格式。iPhone 的 HEIC 它打不开，但 Safari 可以，就先让浏览器转成 JPEG
  async photoBytes(file, image) {
    if (!image || /^image\/(jpeg|png|webp|gif|bmp)$/.test(file.type)) return file.arrayBuffer();
    const scale = Math.min(1, 1600 / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(image.naturalWidth * scale);
    canvas.height = Math.round(image.naturalHeight * scale);
    const context = canvas.getContext("2d");
    context.fillStyle = "#fff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.95));
    return blob.arrayBuffer();
  }

  // 现在的全部选项，名字和 converter.convert 的参数一样
  convertOptions() {
    return {
      grid_size: this.value("grid"),
      color_count: this.value("colors"),
      style: this.style,
      detail: this.value("strength") / 100,
      smoothness: this.value("strength") / 100,
      brightness: this.value("brightness") / 100,
      contrast: this.value("contrast") / 100,
      saturation: this.value("saturation") / 100,
      clean: this.clean,
      easy: this.app.settings.easyFill,
      use_ai: this.app.settings.animeFaces && this.heads.length > 0,
      crop: this.image ? this.cropper.crop.map(Math.round) : null,
    };
  }

  // 这次转换用的参数，和作品一起保存（见 record.js）
  record(options) {
    const { width, height } = this.photoSize;
    const percent = (value) => Math.round(value * 100);
    const [left, top, right, bottom] = options.crop || [0, 0, width, height];
    const crop = [right - left, bottom - top];
    return {
      grid: options.grid_size, colors: options.color_count, style: options.style,
      strength: percent(options.smoothness), brightness: percent(options.brightness),
      contrast: percent(options.contrast), saturation: percent(options.saturation),
      clean: options.clean, easy: options.easy, ai: options.use_ai, blur: false,
      crop: crop[0] === width && crop[1] === height ? null : crop, photo: [width, height],
    };
  }

  // 转换：正在转换时又改了选项，等这次做完再按最新的选项做一次
  async convert() {
    if (!this.photoSize) return;
    clearTimeout(this.recommendTimer);
    this.root.querySelector("#import-start").disabled = true;     // 等新的结果出来再开始
    if (this.busy) {
      this.again = true;
      return;
    }
    this.busy = true;
    this.root.querySelector("#import-status").textContent = tr("web_converting");
    try {
      do {
        this.again = false;
        const photoId = this.photoId;
        const options = this.convertOptions();
        const picture = await this.converter.call("convert", options);
        if (photoId !== this.photoId || this.again) continue;
        picture.crop = options.crop;
        picture.record = this.record(options);
        picture.adjusted = [options.brightness, options.contrast, options.saturation].some((value) => value !== 1);
        this.showPicture(picture);
        this.recommendTimer = setTimeout(() => this.recommend(photoId), RECOMMEND_DELAY);
      } while (this.again && this.photoSize);
    } catch (error) {
      this.root.querySelector("#import-status").textContent = tr("web_convert_failed");
      toast(String(error.message || error).slice(-160));
    } finally {
      this.busy = false;
    }
  }

  // 推荐的颜色数：颜色数以外的选项变了才重新算
  async recommend(photoId) {
    const { color_count: _count, clean: _clean, easy: _easy, ...options } = this.convertOptions();
    options.max_colors = this.app.settings.colorLimit;
    const key = JSON.stringify([photoId, options]);
    if (key === this.recommendKey) return;
    this.recommendKey = key;
    try {
      const count = await this.converter.call("recommend", options);
      if (photoId !== this.photoId || key !== this.recommendKey) return;
      this.recommended = count;
      const row = this.root.querySelector("#import-recommend");
      row.querySelector("span").textContent = tr("recommended_colors", { count });
      row.hidden = false;
    } catch {
      this.recommendKey = null;       // 推荐失败不影响转换
    }
  }

  clearPreview() {
    for (const canvas of this.root.querySelectorAll("#import-view canvas")) {
      canvas.getContext("2d").clearRect(0, 0, canvas.width, canvas.height);
    }
  }

  // 预览：每格画成一样大的方块；原图（按住时显示）画成一样的大小，方便对比
  showPicture(picture) {
    this.picture = picture;
    const ratio = window.devicePixelRatio || 1;
    const cell = Math.max(1, Math.floor(
      Math.min(this.box.clientWidth / picture.width, this.box.clientHeight / picture.height) * ratio));
    const [canvas, original] = this.root.querySelectorAll("#import-view canvas");
    for (const item of [canvas, original]) {
      item.width = picture.width * cell;
      item.height = picture.height * cell;
      const shrink = Math.min(1, (this.box.clientWidth * ratio) / item.width, (this.box.clientHeight * ratio) / item.height);
      item.style.width = `${(item.width / ratio) * shrink}px`;
      item.style.height = `${(item.height / ratio) * shrink}px`;
    }
    const context = canvas.getContext("2d");
    picture.numbers.forEach((number, idx) => {
      const [r, g, b] = picture.palette[number - 1];
      context.fillStyle = `rgb(${r}, ${g}, ${b})`;
      context.fillRect((idx % picture.width) * cell, Math.floor(idx / picture.width) * cell, cell, cell);
    });
    if (this.image && picture.crop) {
      const scale = this.image.naturalWidth / this.photoSize.width;
      const [left, top, right, bottom] = picture.crop;
      original.getContext("2d").drawImage(this.image, left * scale, top * scale, (right - left) * scale,
        (bottom - top) * scale, 0, 0, original.width, original.height);
    }
    let text = tr("preview_info", { width: picture.width, height: picture.height, colors: picture.palette.length });
    text += ` ${tr("fidelity", { score: picture.fidelity })}`;
    if (picture.adjusted) text += tr("fidelity_adjusted");
    if (picture.similar) text += ` ${tr("similar_warning", { pairs: picture.similar })}`;
    this.root.querySelector("#import-status").textContent = text;
    this.root.querySelector("#import-start").disabled = this.again;
  }

  async start() {
    if (!this.picture || this.busy) return;
    clearTimeout(this.recommendTimer);
    const name = this.root.querySelector("#import-name").value.trim() || tr("import_photo");
    const { width, height, palette, numbers } = this.picture;
    const project = newProject({ width, height, palette, numbers }, name, "import");
    project.import = this.picture.record;
    if (!(await this.app.store(project))) return;      // 没存上：留在这一页，参数还在
    this.photoSize = null;
    this.app.openProject(project);
  }
}

// 让浏览器打开图片（裁剪和对比时显示）。打不开就返回 null，不影响转换
function decodeImage(file) {
  return new Promise((resolve) => {
    const image = new Image();
    const url = URL.createObjectURL(file);
    image.onload = () => {
      resolve(image);
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    };
    image.onerror = () => {
      URL.revokeObjectURL(url);
      resolve(null);
    };
    image.src = url;
  });
}
