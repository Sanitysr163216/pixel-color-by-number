// 存档：作品存在浏览器的 IndexedDB 里（空间比 localStorage 大很多），设置存在 localStorage 里。
//
// 一个作品（project）是这样的对象：
// {id, name, source, created, updated, picture: {width, height, palette, numbers},
//  progress: {painted, history, redo}, completed, ratio}
// source 是 "library:<图的键>" 或 "import"。

const DB_NAME = "colornumber";
const STORE = "projects";
const MUSIC = "music";              // 自己导入的音乐：{id, name, type, data, added}
let database = null;

function open() {
  if (database) return Promise.resolve(database);
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 2);
    request.onupgradeneeded = () => {
      // 旧版本的存档只有作品表：保留它，缺哪个表就补哪个
      for (const name of [STORE, MUSIC]) {
        if (!request.result.objectStoreNames.contains(name)) request.result.createObjectStore(name, { keyPath: "id" });
      }
    };
    request.onsuccess = () => {
      database = request.result;
      database.onversionchange = () => {        // 另一个标签页打开了更新的版本：让开，不要挡住它
        database.close();
        database = null;
      };
      database.onclose = () => { database = null; };   // 浏览器自己断开了：下次用时重新打开
      resolve(database);
    };
    request.onerror = () => reject(request.error);
  });
}

// 在一个"事务"里对一个表做一件事，返回结果
async function run(mode, action, table = STORE) {
  let transaction;
  try {
    transaction = (await open()).transaction(table, mode);
  } catch {
    database = null;                  // iPhone 从后台回来时，连接有时会断：重新打开再试一次
    transaction = (await open()).transaction(table, mode);
  }
  return new Promise((resolve, reject) => {
    const request = action(transaction.objectStore(table));
    transaction.oncomplete = () => resolve(request ? request.result : undefined);
    transaction.onerror = () => reject(transaction.error);
    transaction.onabort = () => reject(transaction.error);      // 空间不够时，有的浏览器只报"中止"
  });
}

export async function listProjects() {
  const projects = await run("readonly", (store) => store.getAll());
  return projects.sort((a, b) => b.updated - a.updated);      // 最近玩的在前面
}

export function getProject(id) {
  return run("readonly", (store) => store.get(id));
}

export function saveProject(project) {
  project.updated = Date.now();
  return run("readwrite", (store) => store.put(project));
}

// 存同步来的作品：保留原来的修改时间
export function putProject(project) {
  return run("readwrite", (store) => store.put(project));
}

export function deleteProject(id) {
  return run("readwrite", (store) => store.delete(id));
}

export async function findBySource(source) {
  const projects = await listProjects();
  return projects.find((project) => project.source === source) || null;
}

export function newId() {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
}

export function newProject(picture, name, source) {
  return {
    id: newId(), name, source, picture,
    created: Date.now(), updated: Date.now(),
    progress: { painted: new Array(picture.numbers.length).fill(0), history: [], redo: [] },
    completed: false, ratio: 0,
  };
}

// ---------------------------------------------------------------- 我的音乐

export async function listMusic() {
  const entries = await run("readonly", (store) => store.getAll(), MUSIC);
  return entries.sort((a, b) => a.added - b.added).map(({ id, name }) => ({ id, name }));   // 不把整首歌都留在内存里
}

export function getMusic(id) {
  return run("readonly", (store) => store.get(id), MUSIC);
}

export async function addMusic(name, data, type) {
  const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
  await run("readwrite", (store) => store.put({ id, name, data, type, added: Date.now() }), MUSIC);
  return { id, name };
}

export function deleteMusic(id) {
  return run("readwrite", (store) => store.delete(id), MUSIC);
}

// 请浏览器不要在空间紧张时自动清掉存档（加到主屏幕的网页 App 一般会被允许）
export function askToKeepData() {
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
}

// ---------------------------------------------------------------- 设置

const SETTINGS_KEY = "colornumber-settings";

export function loadSettings() {
  const defaults = {
    language: (navigator.language || "en").toLowerCase().startsWith("zh") ? "zh" : "en",
    wrongMode: "block",
    sound: true,
    soundVolume: 0.8,
    music: false,             // 手机上默认关：要用流量下载，也会打断正在听的歌
    musicVolume: 0.5,
    musicSource: "all",       // "all"、"featured" 精选、"synth" 合成、"mine" 我的音乐
    gridLimit: 128,           // 导入照片时的上限
    colorLimit: 36,
    convertStyle: "smooth",
    easyFill: true,           // 合并相近颜色和碎块：手机屏幕小，默认打开
    animeFaces: true,         // 导入照片时识别动漫脸
    hidden: [],
  };
  try {
    return { ...defaults, ...JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}") };
  } catch {
    return defaults;
  }
}

export function saveSettings(settings) {
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  } catch {
    // 隐私模式下可能存不了：这次照常玩，只是下次打开会恢复默认设置
  }
}

// ---------------------------------------------------------------- 同步的记录（GitHub 密钥、上次同步的情况）

const SYNC_KEY = "colornumber-sync";

export function loadSyncState() {
  try {
    return JSON.parse(localStorage.getItem(SYNC_KEY) || "{}");
  } catch {
    return {};
  }
}

export function saveSyncState(state) {
  try {
    localStorage.setItem(SYNC_KEY, JSON.stringify(state));
  } catch {
    // 存不了的话，下次打开要重新连接
  }
}
