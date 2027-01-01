// 背景音乐：精选、合成和自己导入的曲子，随机连着放。（桌面版对应的是 ui/sound.py 和 core/music.py）
//
// 用一个 <audio> 播放，声音再经过 Web Audio 的音量控制：iPhone 上不能直接改 <audio> 的音量。
// 曲子整首下载后再放（Service Worker 会存下来），所以听过一次的曲子没有网络也能听。

import { tr } from "./i18n.js";
import { audioContext } from "./sound.js";
import { addMusic, deleteMusic, getMusic, listMusic } from "./store.js";

const SOURCE_ORDER = ["featured", "synth", "mine"];

export class Music {
  constructor(settings) {
    this.settings = settings;
    this.all = [];
    this.current = null;            // 正在放的曲子的键
    this.queue = [];
    this.request = 0;
    this.failures = 0;
    this.waitingForTap = false;     // 浏览器要求先点一下屏幕才能放音乐
    this.onChange = () => {};
    this.audio = new Audio();
    this.audio.addEventListener("ended", () => this.next());
    // 切到别的 App 时暂停，回来接着放
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) this.audio.pause();
      else if (this.settings.music && this.current) this.resume();
    });
    document.addEventListener("click", () => this.waitingForTap && this.resume(), { capture: true });
  }

  async load() {
    try {
      const response = await fetch("data/music.json");
      this.all = await response.json();
    } catch {
      this.all = [];
    }
    for (const entry of await listMusic().catch(() => [])) this.all.push(this.mine(entry));
    this.update();
  }

  mine(entry) {
    return { key: `mine:${entry.id}`, id: entry.id, source: "mine", title: entry.name };
  }

  title(track) {
    return track.titleKey ? tr(track.titleKey) : track.title;
  }

  // 当前曲库里的曲子
  tracks() {
    const source = this.settings.musicSource;
    return this.all.filter((track) => source === "all" || track.source === source)
      .sort((a, b) => SOURCE_ORDER.indexOf(a.source) - SOURCE_ORDER.indexOf(b.source));
  }

  // 按设置开关音乐；换了曲库时，正在放的曲子不在里面就换一首
  update() {
    if (!this.settings.music) {
      this.stop();
    } else if (!this.tracks().some((track) => track.key === this.current)) {
      this.stop();
      this.next();
    }
    this.onChange();
  }

  stop() {
    this.request += 1;
    this.audio.pause();
    this.waitingForTap = false;
    this.current = null;
  }

  next() {
    const keys = this.tracks().map((track) => track.key);
    if (!keys.length || !this.settings.music) return;
    this.queue = this.queue.filter((key) => keys.includes(key));
    if (!this.queue.length) {
      this.queue = keys.map((key) => [Math.random(), key]).sort((a, b) => a[0] - b[0]).map((item) => item[1]);
      if (this.queue.length > 1 && this.queue[0] === this.current) this.queue.push(this.queue.shift());
    }
    this.playTrack(this.queue.shift());
  }

  async playTrack(key) {
    const track = this.all.find((item) => item.key === key);
    if (!track) return;
    const request = ++this.request;               // 下载期间又点了别的曲子：旧的作废
    this.queue = this.queue.filter((item) => item !== key);
    this.current = key;
    this.audio.pause();
    this.onChange();
    try {
      let blob;
      if (track.source === "mine") {
        const entry = await getMusic(track.id);
        blob = new Blob([entry.data], { type: entry.type });
      } else {
        const response = await fetch(track.file);
        if (!response.ok) throw new Error(response.statusText);
        blob = await response.blob();
      }
      if (request !== this.request) return;
      if (this.audio.src) URL.revokeObjectURL(this.audio.src);
      this.audio.src = URL.createObjectURL(blob);
      this.failures = 0;
      await this.resume();
    } catch {
      if (request !== this.request) return;
      this.current = null;                        // 没网或者放不了：试试下一首，都不行就算了
      this.failures += 1;
      if (this.failures < this.tracks().length) this.next();
      else this.onChange();
    }
  }

  async resume() {
    this.connect();
    this.waitingForTap = false;
    if (!this.audio.src || document.hidden) return;
    try {
      await this.audio.play();
    } catch (error) {
      if (error.name === "NotAllowedError") this.waitingForTap = true;
      else if (error.name !== "AbortError") throw error;
    }
  }

  // 有了 AudioContext（点过屏幕以后才有）就把音乐接到音量控制上
  connect() {
    const context = audioContext();
    if (context && context.state !== "running") context.resume().catch(() => {});
    if (context && !this.gain) {
      this.gain = context.createGain();
      context.createMediaElementSource(this.audio).connect(this.gain).connect(context.destination);
    }
    this.updateVolume();
  }

  updateVolume() {
    if (this.gain) this.gain.gain.value = this.settings.musicVolume;
    else this.audio.volume = this.settings.musicVolume;
    if (this.gain) this.audio.volume = 1;
  }

  // 导入自己的音乐。返回没能导入的文件名
  async importFiles(files) {
    const failed = [];
    for (const file of files) {
      try {
        await checkPlayable(file);
        const entry = await addMusic(file.name.replace(/\.[^.]+$/, ""), await file.arrayBuffer(), file.type);
        this.all.push(this.mine(entry));
      } catch {
        failed.push(file.name);
      }
    }
    if (!this.current) this.update();
    this.onChange();
    return failed;
  }

  async remove(track) {
    await deleteMusic(track.id);
    this.all = this.all.filter((item) => item !== track);
    if (this.current === track.key) this.update();
    this.onChange();
  }
}

// 这台手机能不能放这个文件
function checkPlayable(file) {
  return new Promise((resolve, reject) => {
    const audio = new Audio();
    const url = URL.createObjectURL(file);
    const finish = (action, value) => {
      clearTimeout(timer);
      URL.revokeObjectURL(url);
      action(value);
    };
    const timer = setTimeout(() => finish(reject, new Error("timeout")), 10000);
    audio.preload = "metadata";
    audio.onloadedmetadata = () => finish(resolve);
    audio.onerror = () => finish(reject, new Error("cannot play"));
    audio.src = url;
    audio.load();
  });
}
