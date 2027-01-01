// 生成 GIF 动图。填色图的颜色很少（最多 64 种），正好可以直接用 GIF 的调色板，颜色一点都不会变。
//
// GIF 里每一帧存的是"每个像素用第几号颜色"，再用 LZW 压缩：
// 见过的一串编号会记进字典，下次再出现时只写它在字典里的号码。

class Bytes {
  constructor() {
    this.parts = [];
    this.buffer = [];
  }

  push(...values) {
    this.buffer.push(...values);
    if (this.buffer.length > 30000) this.flush();
  }

  short(value) { this.push(value & 255, value >> 8); }

  text(value) { this.push(...[...value].map((letter) => letter.charCodeAt(0))); }

  flush() {
    this.parts.push(new Uint8Array(this.buffer));
    this.buffer = [];
  }

  blob(type) {
    this.flush();
    return new Blob(this.parts, { type });
  }
}

function lzw(out, pixels, minCodeSize) {
  const clear = 1 << minCodeSize;
  const end = clear + 1;
  let codeSize = minCodeSize + 1;
  let next = end + 1;
  let table = new Map();
  let bits = 0;
  let bitCount = 0;
  let block = [];
  const write = (code) => {
    bits |= code << bitCount;
    bitCount += codeSize;
    while (bitCount >= 8) {
      block.push(bits & 255);
      bits >>= 8;
      bitCount -= 8;
      if (block.length === 255) {
        out.push(255, ...block);
        block = [];
      }
    }
  };
  out.push(minCodeSize);
  write(clear);
  let prefix = pixels[0];
  for (let i = 1; i < pixels.length; i++) {
    const key = prefix * 256 + pixels[i];
    const known = table.get(key);
    if (known !== undefined) {
      prefix = known;
      continue;
    }
    write(prefix);
    if (next < 4096) {
      if (next === 1 << codeSize) codeSize += 1;      // 号码变长了，要多用一位
      table.set(key, next++);
    } else {
      write(clear);                                   // 字典满了，从头开始
      table = new Map();
      codeSize = minCodeSize + 1;
      next = end + 1;
    }
    prefix = pixels[i];
  }
  write(prefix);
  write(end);
  if (bitCount > 0) block.push(bits & 255);
  if (block.length) out.push(block.length, ...block);
  out.push(0);
}

// frames 是一组"每格第几号颜色"的数组；cell 是每格几个像素；最后一帧多停一会儿。
// 除了第一帧，只存和上一帧不一样的那一块，文件小很多
export function encodeGif({ width, height, colors, frames, cell, delay, lastDelay }) {
  const out = new Bytes();
  const bits = Math.max(2, Math.ceil(Math.log2(colors.length)));
  out.text("GIF89a");
  out.short(width * cell);
  out.short(height * cell);
  out.push(0x80 | (bits - 1), 0, 0);
  for (let i = 0; i < 1 << bits; i++) out.push(...(colors[i] || [0, 0, 0]));
  out.push(0x21, 0xff, 11);
  out.text("NETSCAPE2.0");                            // 一直循环播放
  out.push(3, 1, 0, 0, 0);

  let previous = null;
  frames.forEach((frame, index) => {
    let [left, top, right, bottom] = [0, 0, width - 1, height - 1];
    if (previous) {
      [left, top, right, bottom] = [width, height, -1, -1];
      for (let i = 0; i < frame.length; i++) {
        if (frame[i] === previous[i]) continue;
        const x = i % width;
        const y = Math.floor(i / width);
        left = Math.min(left, x);
        right = Math.max(right, x);
        top = Math.min(top, y);
        bottom = Math.max(bottom, y);
      }
      if (right < 0) [left, top, right, bottom] = [0, 0, 0, 0];    // 没有变化：只存一格
    }
    previous = frame;
    const w = (right - left + 1) * cell;
    const h = (bottom - top + 1) * cell;
    const pixels = new Uint8Array(w * h);
    for (let y = 0; y < h; y++) {
      const row = (top + Math.floor(y / cell)) * width;
      for (let x = 0; x < w; x++) pixels[y * w + x] = frame[row + left + Math.floor(x / cell)];
    }
    out.push(0x21, 0xf9, 4, 4);                       // 4：下一帧画在这一帧上面
    out.short(Math.round((index === frames.length - 1 ? lastDelay : delay) / 10));
    out.push(0, 0, 0x2c);
    for (const value of [left * cell, top * cell, w, h]) out.short(value);
    out.push(0);
    lzw(out, pixels, bits);
  });
  out.push(0x3b);
  return out.blob("image/gif");
}
