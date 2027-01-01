// 测试用：在 Node 里假装是一部手机，跑真正的 web/js/sync.js。由 test_sync.py 调用。
// 用法：node sync_device.mjs <存档文件> <服务器地址> <命令> [参数...]
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { Sync } from "../web/js/sync.js";

const [file, api, command, ...args] = process.argv.slice(2);
const device = existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : { projects: [], state: {}, next: 1 };
const find = (id) => device.projects.find((project) => project.id === id);
const remove = (id) => { device.projects = device.projects.filter((project) => project.id !== id); };
const store = {
  list: async () => [...device.projects].sort((a, b) => b.updated - a.updated),
  get: async (id) => find(id),
  put: async (project) => { remove(project.id); device.projects.push(project); },
  remove: async (id) => remove(id),
  newId: () => `phone${device.next++}`,
};
const sync = new Sync(store, { load: () => device.state, save: (state) => { device.state = state; } }, api);
let result = {};
try {
  if (command === "connect") await sync.connect(args[0]);
  if (command === "sync") result = await sync.run();
  if (command === "add") await store.put(JSON.parse(args[0]));
  if (command === "paint") {                 // paint <名字> <格子=颜色,...> <时间>
    const project = device.projects.find((item) => item.name === args[0]);
    for (const pair of args[1].split(",")) {
      const [idx, value] = pair.split("=").map(Number);
      project.progress.painted[idx] = value;
    }
    project.updated = Number(args[2]);
  }
  if (command === "delete") {
    const { id } = device.projects.find((item) => item.name === args[0]);
    remove(id);
    sync.markDeleted(id);
  }
} catch (error) {
  if (!error.code) throw error;
  result = { error: error.code };
}
writeFileSync(file, JSON.stringify(device));
console.log(JSON.stringify({ ...result, projects: await store.list() }));
