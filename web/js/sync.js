// 用 GitHub 账号同步作品：手机和电脑都连到同一个"私密仓库"。
// 规则和文件格式跟 colornumber/core/sync.py 完全一样（说明也写在那里），改这里时那边也要一起改。
//
// 不直接用界面和 IndexedDB：存档由外面传进来（见 app.js），所以也能在 Node 里测试。

import { checkRecord } from "./record.js";

const API = "https://api.github.com";
const REPO = "color-number-sync";
const FOLDER = "works";
const SUFFIX = ".json.gz";
const TIMEOUT = 30000;
const MAX_CELLS = 1024 * 1024;
const KEY_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;
const README = "# Color Number sync\n\nYour Color Number works are stored here by the game. Keep this repository private.\n";

// 同步失败。code 是原因，界面按它显示文字：sync_error_<code>
export class SyncError extends Error {
  constructor(code, detail = "") {
    super(`${code} ${detail}`.trim());
    this.code = code;
  }
}

// 上传时发现文件刚被另一台设备改过：这次跳过，下次同步再处理
class Conflict extends Error {}

// ---------------------------------------------------------------- 和 GitHub 通信

class GitHub {
  constructor(token, login, api) {
    Object.assign(this, { token, login, api });
  }

  async request(method, path, body, raw = false) {
    const headers = {
      Authorization: `Bearer ${this.token}`,
      Accept: raw ? "application/vnd.github.raw+json" : "application/vnd.github+json",
    };
    if (body) headers["Content-Type"] = "application/json";
    const stop = new AbortController();
    const timer = setTimeout(() => stop.abort(), TIMEOUT);
    let response;
    let answer;
    try {
      // no-store：不要用浏览器存着的旧回答
      response = await fetch(this.api + path, {
        method, headers, body: body && JSON.stringify(body), cache: "no-store", signal: stop.signal,
      });
      if (response.ok) answer = raw ? await response.arrayBuffer() : await response.json();
    } catch (error) {
      throw new SyncError("offline", error.message);
    } finally {
      clearTimeout(timer);
    }
    if (response.ok) return answer;
    const { status } = response;
    if (status === 403 && response.headers.get("x-ratelimit-remaining") === "0") throw new SyncError("busy");
    if (method === "PUT" && (status === 409 || status === 422)) throw new Conflict();
    throw new SyncError({ 401: "token", 403: "permission", 404: "missing", 429: "busy" }[status] || "server", `HTTP ${status}`);
  }

  repo(path = "") {
    return `/repos/${encodeURIComponent(this.login)}/${REPO}${path}`;
  }

  async repoInfo() {
    try {
      return await this.request("GET", this.repo());
    } catch (error) {
      throw error.code === "missing" ? new SyncError("repo") : error;
    }
  }

  async connect() {
    this.login = (await this.request("GET", "/user")).login;
    if (!(await this.repoInfo()).private) throw new SyncError("public");
    try {                                     // 放一个说明文件，顺便确认有写入的权限
      await this.putFile("README.md", new TextEncoder().encode(README), null, "Set up Color Number sync");
    } catch (error) {
      if (error.code === "missing") throw new SyncError("permission");
      if (!(error instanceof Conflict)) throw error;
    }
    return this.login;
  }

  // 返回 Map：键 → sha
  async listWorks() {
    let entries;
    try {
      entries = await this.request("GET", this.repo(`/contents/${FOLDER}`));
    } catch (error) {
      if (error.code !== "missing") throw error;
      await this.repoInfo();                  // 分清楚是"还没有作品"还是"仓库不见了"
      return new Map();
    }
    const works = new Map();
    for (const entry of entries) {
      if (entry.type !== "file" || !entry.name.endsWith(SUFFIX)) continue;
      const key = entry.name.slice(0, -SUFFIX.length);
      if (KEY_PATTERN.test(key)) works.set(key, entry.sha);
    }
    return works;
  }

  async getWork(sha) {
    return unpack(await this.request("GET", this.repo(`/git/blobs/${sha}`), null, true));
  }

  async putWork(key, work, sha) {
    const message = `${work.deleted ? "Delete" : "Update"} ${key}`;
    return this.putFile(`${FOLDER}/${key}${SUFFIX}`, await pack(work), sha, message);
  }

  async putFile(path, data, sha, message) {
    const body = { message, content: base64(data) };
    if (sha) body.sha = sha;
    return (await this.request("PUT", this.repo(`/contents/${path}`), body)).content.sha;
  }
}

function base64(bytes) {
  let text = "";
  for (let i = 0; i < bytes.length; i += 8192) text += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(text);
}

// ---------------------------------------------------------------- 作品的格式

async function through(data, stream) {
  return new Uint8Array(await new Response(new Blob([data]).stream().pipeThrough(stream)).arrayBuffer());
}

function pack(work) {
  return through(JSON.stringify(work), new CompressionStream("gzip"));
}

// 读出一个作品。内容不对（比如文件被手动改坏了）时返回 null
async function unpack(data) {
  try {
    const work = JSON.parse(new TextDecoder().decode(await through(data, new DecompressionStream("gzip"))));
    if (!Number.isFinite(work.updated)) return null;
    if (work.deleted) return { deleted: true, updated: work.updated };
    const { picture, progress } = work;
    const { numbers, palette, width } = picture;
    const size = numbers.length;
    const between = (low, high) => (n) => Number.isInteger(n) && n >= low && n <= high;
    const good = typeof work.name === "string" && typeof work.source === "string" && Number.isFinite(work.created)
      && size > 0 && size <= MAX_CELLS && width > 0 && size % width === 0 && progress.painted.length === size
      && palette.every((color) => color.length === 3 && color.every(between(0, 255)))
      && numbers.every(between(1, palette.length)) && progress.painted.every(between(0, palette.length));
    if (!good) return null;
    picture.height = size / width;
    const record = checkRecord(work.import);
    delete work.import;
    if (record) work.import = record;
    for (const name of ["history", "redo"]) {
      const strokes = progress[name] || [];
      const fits = strokes.every((stroke) => stroke.length % 3 === 0
        && stroke.every((n, i) => (i % 3 ? between(0, palette.length)(n) : between(0, size - 1)(n))));
      progress[name] = fits ? strokes : [];   // 撤销记录坏了就不要了，作品本身还能用
    }
    return work;
  } catch {
    return null;
  }
}

async function fingerprint({ name, picture, progress }) {
  const text = JSON.stringify([name, picture.width, picture.palette, picture.numbers, progress.painted]);
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(hash)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

// small 里填过的每一格，big 里也填了同样的颜色：那么只留 big 什么都不会丢
function contains(big, small) {
  const a = big.picture.numbers;
  const b = small.picture.numbers;
  return a.length === b.length && a.every((n, i) => n === b[i])
    && small.progress.painted.every((n, i) => n === 0 || n === big.progress.painted[i]);
}

// 两边都改过：返回 [留下哪一边, 另一份要不要存成副本]
export function pickWinner(local, remote) {
  if (contains(remote, local)) return ["remote", false];
  if (contains(local, remote)) return ["local", false];
  return [local.updated >= remote.updated ? "local" : "remote", true];
}

// ---------------------------------------------------------------- 同步

const EMPTY = () => ({ token: "", login: "", last: 0, works: {} });

export class Sync {
  // store: {list(), get(id), put(project), remove(id), newId()}；
  // memory: {load(), save(state)}，记录密钥和上次同步的情况
  constructor(store, memory, api = API) {
    Object.assign(this, { store, memory, api });
    this.state = { ...EMPTY(), ...memory.load() };
    this.running = null;
  }

  get connected() { return Boolean(this.state.token); }

  save() { this.memory.save(this.state); }

  async connect(text) {
    const token = text.trim();
    if (!/^[A-Za-z0-9_]{20,255}$/.test(token)) throw new SyncError("token");
    if (typeof CompressionStream === "undefined") throw new SyncError("browser");
    const login = await new GitHub(token, null, this.api).connect();
    this.state = { ...EMPTY(), token, login };
    this.save();
  }

  // 忘掉密钥。两边的作品都留着
  disconnect() {
    this.state = EMPTY();
    this.save();
  }

  // 玩家删除了一个作品：下次同步时在仓库里也标成已删除
  markDeleted(id) {
    for (const entry of Object.values(this.state.works)) {
      if (entry.local === id) {
        entry.local = null;
        entry.delete = true;
      }
    }
    this.save();
  }

  localKeys(works, projects) {
    const ids = new Set(projects.map((project) => project.id));
    const known = new Map(Object.entries(works).filter(([, entry]) => ids.has(entry.local)).map(([key, entry]) => [entry.local, key]));
    const used = new Set(known.values());
    const keys = new Map();
    for (const project of projects) {         // 最近填过的在前面
      let key = known.get(project.id);
      if (!key) {
        key = project.id;
        // 内置图在两台设备上编号不同，但应该当成同一个作品，所以用图的名字做键
        const shared = `library-${project.source.slice(8)}`;
        if (project.source.startsWith("library:") && !used.has(shared) && !keys.has(shared)) key = shared;
      }
      if (KEY_PATTERN.test(key)) keys.set(key, project);
    }
    return keys;
  }

  // 同步一次。正在同步时再叫它，会等现在这次做完
  // options: {isOpen(id), replaceOpen(id, write), copyName(name)}；
  // 正开着的作品由 replaceOpen 决定换不换：要换就调用 write() 写进存档，返回有没有换成
  run(options = {}) {
    if (!this.running) this.running = this.runTwice(options).finally(() => { this.running = null; });
    return this.running;
  }

  async runTwice(options) {
    const result = await this.runOnce(options);
    if (!result.copied) return result;
    const again = await this.runOnce(options);             // 刚存了副本：马上再来一轮，把它也传上去
    return { changed: true, failed: again.failed };
  }

  async runOnce({ isOpen = () => false, replaceOpen = async () => false, copyName = (name) => `${name} (copy)` }) {
    const result = { changed: false, failed: 0 };
    const { state } = this;
    if (!state.token) return result;
    const context = { github: new GitHub(state.token, state.login, this.api), works: state.works, isOpen, replaceOpen, copyName, result };
    const remote = await context.github.listWorks();
    const local = this.localKeys(state.works, await this.store.list());
    const deleting = Object.keys(state.works).filter((key) => state.works[key].delete);
    for (const key of [...new Set([...remote.keys(), ...local.keys(), ...deleting])].sort()) {
      if (this.state !== state) return result;             // 同步到一半时断开了连接
      try {
        await this.syncOne(context, key, local.get(key), remote.get(key));
      } catch (error) {
        if (!(error instanceof Conflict)) throw error;
        result.failed += 1;
      } finally {
        if (this.state === state) this.save();
      }
    }
    if (this.state === state) {
      state.last = Date.now();
      this.save();
    }
    return result;
  }

  async syncOne(context, key, project, sha) {
    const { github, works, isOpen, replaceOpen, copyName, result } = context;
    const entry = works[key];
    const remoteChanged = Boolean(sha) && (!entry || entry.sha !== sha);

    if (!project) {
      if (entry?.delete && !remoteChanged) {
        if (sha) {
          const updated = nextTime(entry, Date.now());
          works[key] = { sha: await github.putWork(key, { format: 1, deleted: true, updated }, sha), updated, deleted: true, local: null };
        } else delete works[key];
        return;
      }
      if (!sha || (entry?.deleted && !remoteChanged)) return;
      const work = await github.getWork(sha);
      if (!work) result.failed += 1;
      else if (entry && work.updated < entry.updated) return;      // 还没刷新的旧列表，下次再看
      else if (work.deleted) works[key] = { sha, updated: work.updated, deleted: true, local: null };
      else {
        const id = key.startsWith("library-") || (await this.store.get(key)) ? this.store.newId() : key;
        await this.write(context, key, sha, work, id, null);
        result.changed = true;
      }
      return;
    }

    // 修改时间没变就不用比较内容
    const same = Boolean(entry) && !entry.deleted;
    if (same && entry.seen === project.updated && sha && !remoteChanged) return;
    const mine = exportWork(project);
    const print = await fingerprint(mine);
    const localChanged = !same || entry.print !== print;

    if (!remoteChanged) {
      if (sha && !localChanged) {
        entry.seen = project.updated;
        entry.local = project.id;
        delete entry.delete;
        return;
      }
      // 只是打开看了一下的内置图，不用上传
      if (!same && project.source.startsWith("library:") && !mine.progress.painted.some(Boolean)) return;
      await this.upload(context, key, sha, project, mine, print);
      return;
    }

    const theirs = await github.getWork(sha);
    if (!theirs) {
      result.failed += 1;
      return;
    }
    if (same && theirs.updated < entry.updated) return;
    if (theirs.deleted) {
      if (localChanged) await this.upload(context, key, sha, project, mine, print, theirs.updated);   // 删除之后又填过：留着
      else if (!isOpen(project.id) && (await this.store.get(project.id))?.updated === project.updated) {
        await this.store.remove(project.id);
        works[key] = { sha, updated: theirs.updated, deleted: true, local: null };
        result.changed = true;
      }
      return;
    }
    if ((await fingerprint(theirs)) === print) {
      works[key] = { sha, updated: theirs.updated, print, local: project.id, seen: project.updated };
      return;
    }
    const [winner, copy] = localChanged ? pickWinner(mine, theirs) : ["remote", false];
    if (winner === "remote") {
      const write = () => this.write(context, key, sha, theirs, project.id, project.updated);
      const open = isOpen(project.id);
      if (open && copy) return;                // 正在填的图先不动，等离开以后再处理
      if (!(open ? await replaceOpen(project.id, write) : await write())) return;
      if (copy) {
        await this.saveCopy(mine, copyName);
        result.copied = true;
      }
      result.changed = true;
    } else {
      if (copy) {
        await this.saveCopy(theirs, copyName);
        result.changed = true;
        result.copied = true;
      }
      await this.upload(context, key, sha, project, mine, print, theirs.updated);
    }
  }

  async upload({ github, works }, key, sha, project, mine, print, other = 0) {
    mine.updated = nextTime(works[key], mine.updated, other);
    const newSha = await github.putWork(key, mine, sha);
    works[key] = { sha: newSha, updated: mine.updated, print, local: project.id, seen: project.updated };
    if (!(await this.store.get(project.id))) Object.assign(works[key], { local: null, delete: true });   // 上传时玩家把它删除了
  }

  // 把仓库里的作品写进本机。seen 和现在的修改时间不同，说明刚被改过，就不写
  async write({ works }, key, sha, work, id, seen) {
    if (seen !== null && (await this.store.get(id))?.updated !== seen) return false;
    const project = importWork(work, id);
    // 旧版本的设备传来的没有导入参数：留着本机的
    const old = project.import ? null : await this.store.get(id);
    if (old?.import) project.import = old.import;
    await this.store.put(project);
    works[key] = { sha, updated: work.updated, print: await fingerprint(work), local: id, seen: work.updated };
    return true;
  }

  saveCopy(work, copyName) {
    return this.store.put(importWork({ ...work, name: copyName(work.name), source: "import" }, this.store.newId()));
  }
}

// 两台设备的时钟可能不一样准，所以保证每次上传的时间都比上一版晚
function nextTime(entry, updated, other = 0) {
  return Math.max(updated, other + 1, entry ? entry.updated + 1 : 0);
}

function exportWork({ name, source, created, updated, picture, progress, import: record }) {
  const { width, height, palette, numbers } = picture;
  return {
    format: 1, name, source, created, updated,
    picture: { width, height, palette, numbers },
    progress: { painted: progress.painted, history: progress.history || [], redo: progress.redo || [] },
    ...(record ? { import: record } : {}),
  };
}

function importWork({ name, source, created, updated, picture, progress, import: record }, id) {
  const { width, height, palette, numbers } = picture;
  const right = numbers.reduce((count, answer, i) => count + (progress.painted[i] === answer ? 1 : 0), 0);
  return {
    id, name, source, created, updated,
    picture: { width, height, palette, numbers },
    progress: { painted: progress.painted, history: progress.history, redo: progress.redo },
    completed: right === numbers.length, ratio: right / numbers.length,
    ...(record ? { import: record } : {}),
  };
}
