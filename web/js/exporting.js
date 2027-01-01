// 导出作品：PNG 图片、GIF 动图、视频。（桌面版对应的是 core/export.py）
// GIF 和视频按填色顺序回放整个过程。

import { Game, greyOf } from "./game.js";
import { encodeGif } from "./gif.js";
import { tr } from "./i18n.js";
import { dialog, el, toast } from "./ui.js";

const PNG_SIDE = 1024;
const VIDEO_SIDE = 720;
const FRAMES = 90;
const FPS = 30;
const HOLD = 1500;                  // 结尾停留在完成图上的毫秒数

const VIDEO_TYPES = ["video/mp4;codecs=avc1.42E01E", "video/mp4", "video/webm;codecs=vp9", "video/webm"];

function videoType() {
  if (!window.MediaRecorder || !HTMLCanvasElement.prototype.captureStream) return null;
  return VIDEO_TYPES.find((type) => MediaRecorder.isTypeSupported(type)) || null;
}

// 弹窗里的导出按钮。keepOpen：保存完还留在弹窗里，可以再导出别的格式
export function exportButtons(picture, progress, name) {
  const kinds = ["png", "gif"];
  if (videoType()) kinds.push("mp4");
  return kinds.map((kind) => ({
    label: tr(`export_${kind}`), kind: kind === "png" ? "primary" : "", keepOpen: true,
    action: () => exportPicture(picture, progress, name, kind),
  }));
}

export async function exportPicture(picture, progress, name, kind = "png") {
  const base = name.replace(/[\\/:*?"<>|]+/g, "_").trim() || "picture";
  if (kind === "png") {
    const { canvas, draw } = pictureCanvas(picture, PNG_SIDE);
    draw(progress.painted);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
    await saveFile(new File([blob], `${base}.png`, { type: "image/png" }));
    return;
  }
  const waiting = dialog({ text: tr("exporting") });
  try {
    await new Promise((resolve) => setTimeout(resolve, 60));      // 先让"正在导出"显示出来
    const frames = new Game(picture, progress).replayFrames(FRAMES);
    const file = kind === "gif" ? makeGif(picture, frames, base) : await makeVideo(picture, frames, base);
    waiting.close();
    // 做文件要好几秒，手机浏览器只允许在"刚点过屏幕"时打开分享，所以再请玩家点一下
    dialog({
      title: tr("web_export_ready"),
      buttons: [{ label: tr("cancel") }, { label: tr("web_save_file"), kind: "primary", action: () => saveFile(file) }],
    });
  } catch (error) {
    waiting.close();
    toast(tr("export_failed", { error: error.message || error }));
  }
}

function pictureCanvas(picture, side, { even = false } = {}) {
  const { width, height, palette, numbers } = picture;
  const cell = Math.max(1, Math.floor(side / Math.max(width, height)));
  const canvas = document.createElement("canvas");
  canvas.width = width * cell;
  canvas.height = height * cell;
  if (even) {                                   // 视频要求宽高都是偶数
    canvas.width += canvas.width % 2;
    canvas.height += canvas.height % 2;
  }
  const context = canvas.getContext("2d");
  context.fillStyle = "#fff";
  context.fillRect(0, 0, canvas.width, canvas.height);
  const rgb = (color) => `rgb(${color.join(",")})`;
  const colors = palette.map(rgb);
  const greys = palette.map((color) => rgb(greyOf(color)));
  let shown = null;
  const draw = (painted) => {
    for (let idx = 0; idx < numbers.length; idx++) {
      if (shown && shown[idx] === painted[idx]) continue;       // 只画变了的格子
      context.fillStyle = painted[idx] ? colors[painted[idx] - 1] : greys[numbers[idx] - 1];
      context.fillRect((idx % width) * cell, Math.floor(idx / width) * cell, cell, cell);
    }
    shown = painted;
  };
  return { canvas, draw };
}

function makeGif(picture, frames, base) {
  const { width, height, palette, numbers } = picture;
  const cell = Math.max(1, Math.floor(VIDEO_SIDE / 2 / Math.max(width, height)));
  // 调色板：前一半是颜色，后一半是没填时的灰色
  const colors = [...palette, ...palette.map(greyOf)];
  const indexed = frames.map((painted) => Uint8Array.from(painted,
    (value, idx) => (value ? value - 1 : palette.length + numbers[idx] - 1)));
  const blob = encodeGif({ width, height, colors, frames: indexed, cell, delay: 30, lastDelay: HOLD });
  return new File([blob], `${base}.gif`, { type: "image/gif" });
}

// 视频：一边在画布上回放，一边用浏览器自带的录像功能录下来（要等它放完，大约 5 秒）
async function makeVideo(picture, frames, base) {
  const { canvas, draw } = pictureCanvas(picture, VIDEO_SIDE, { even: true });
  draw(frames[0]);
  const type = videoType();
  const stream = canvas.captureStream(FPS);
  const recorder = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: 6_000_000 });
  const parts = [];
  recorder.ondataavailable = (event) => event.data.size && parts.push(event.data);
  const stopped = new Promise((resolve, reject) => {
    recorder.onstop = resolve;
    recorder.onerror = (event) => reject(event.error || new Error("MediaRecorder"));
  });
  recorder.start();
  const context = canvas.getContext("2d");
  const start = performance.now();
  await new Promise((resolve) => {
    const step = () => {
      const time = performance.now() - start;
      draw(frames[Math.min(frames.length - 1, Math.floor((time / 1000) * FPS))]);
      // 画面不变时有的浏览器不录新的帧：每次都重画一个像素，结尾才会停留足够久
      context.drawImage(canvas, 0, 0, 1, 1, 0, 0, 1, 1);
      if (time > (frames.length / FPS) * 1000 + HOLD) resolve();
      else setTimeout(step, 1000 / FPS);
    };
    step();
  });
  recorder.stop();
  await stopped;
  for (const track of stream.getTracks()) track.stop();
  if (!parts.length) throw new Error("no video data");
  const mime = type.split(";")[0];
  return new File([new Blob(parts, { type: mime })], `${base}.${mime.split("/")[1]}`, { type: mime });
}

// 手机上弹出"分享"（可以存到相册），不支持分享的浏览器直接下载
async function saveFile(file) {
  if (navigator.canShare && navigator.canShare({ files: [file] })) {
    try {
      await navigator.share({ files: [file] });
      return;
    } catch (error) {
      if (error.name === "AbortError") return;      // 玩家自己关掉了分享
    }
  }
  const url = URL.createObjectURL(file);
  const link = el("a", { href: url, download: file.name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  toast(tr("web_saved_to_downloads"));
}
