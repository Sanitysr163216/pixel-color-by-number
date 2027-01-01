// 导入页面上面的大图：预览可以缩放和拖动；点"裁剪"后换成原图和裁剪框。

const HANDLE = 32;          // 手指离四角多近算抓住了角（CSS 像素）

export function photoPoint(element, event) {
  const rect = element.getBoundingClientRect();
  return [event.clientX - rect.left, event.clientY - rect.top];
}

// 两根手指缩放、一根手指拖动、点两下回到原来的大小。box 是外框，view 是里面要缩放的东西
export class ZoomView {
  constructor(box, view) {
    this.box = box;
    this.view = view;
    this.pointers = new Map();
    this.lastTap = 0;
    this.reset();
    view.addEventListener("pointerdown", (event) => this.down(event));
    view.addEventListener("pointermove", (event) => this.move(event));
    view.addEventListener("pointerup", (event) => this.up(event));
    view.addEventListener("pointercancel", (event) => this.pointers.delete(event.pointerId));
    view.addEventListener("wheel", (event) => {
      event.preventDefault();
      this.zoomAt(...photoPoint(box, event), Math.exp(-event.deltaY * (event.ctrlKey ? 0.01 : 0.002)));
    }, { passive: false });
  }

  reset() {
    this.scale = 1;
    this.x = 0;
    this.y = 0;
    this.apply();
  }

  apply() {
    // 不能把图拖出画面
    const limitX = (this.box.clientWidth * (this.scale - 1)) / 2;
    const limitY = (this.box.clientHeight * (this.scale - 1)) / 2;
    this.x = Math.max(-limitX, Math.min(limitX, this.x));
    this.y = Math.max(-limitY, Math.min(limitY, this.y));
    this.view.style.transform = `translate(${this.x}px, ${this.y}px) scale(${this.scale})`;
  }

  zoomAt(x, y, factor) {
    const scale = Math.max(1, Math.min(12, this.scale * factor));
    const ratio = scale / this.scale;
    const dx = x - this.box.clientWidth / 2;
    const dy = y - this.box.clientHeight / 2;
    this.x = dx + (this.x - dx) * ratio;
    this.y = dy + (this.y - dy) * ratio;
    this.scale = scale;
    this.apply();
  }

  middle() {
    const points = [...this.pointers.values()];
    const [a, b = a] = points;
    return { x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, distance: Math.hypot(a[0] - b[0], a[1] - b[1]) };
  }

  down(event) {
    if (this.pointers.size >= 2) return;
    this.view.setPointerCapture(event.pointerId);
    this.pointers.set(event.pointerId, photoPoint(this.box, event));
    this.last = this.middle();
    this.moved = this.pointers.size > 1;
    this.start = this.last;
  }

  move(event) {
    if (!this.pointers.has(event.pointerId)) return;
    this.pointers.set(event.pointerId, photoPoint(this.box, event));
    const now = this.middle();
    if (Math.hypot(now.x - this.start.x, now.y - this.start.y) > 8) this.moved = true;
    this.x += now.x - this.last.x;
    this.y += now.y - this.last.y;
    if (this.pointers.size === 2 && this.last.distance > 10) this.zoomAt(now.x, now.y, now.distance / this.last.distance);
    else this.apply();
    this.last = now;
  }

  up(event) {
    if (!this.pointers.delete(event.pointerId)) return;
    if (this.pointers.size) {
      this.last = this.middle();
      return;
    }
    if (this.moved) return;
    const now = performance.now();
    if (now - this.lastTap < 300) this.reset();
    this.lastTap = now;
  }
}

// 裁剪框：拖中间移动，拖四角调整大小。crop 是 [左, 上, 右, 下]，单位是照片的像素
export class Cropper {
  constructor(canvas, onChange) {
    this.canvas = canvas;
    this.onChange = onChange;
    this.mode = null;
    canvas.addEventListener("pointerdown", (event) => this.down(event));
    canvas.addEventListener("pointermove", (event) => this.move(event));
    for (const name of ["pointerup", "pointercancel"]) {
      canvas.addEventListener(name, () => {
        if (this.mode) this.onChange();
        this.mode = null;
      });
    }
    new ResizeObserver(() => this.draw()).observe(canvas.parentElement);
  }

  setImage(image, width, height) {
    this.image = image;
    this.width = width;
    this.height = height;
    this.reset();
  }

  reset() {
    this.crop = [0, 0, this.width, this.height];
    this.draw();
  }

  // 照片显示在哪里，四周留一点空，角上的方块才好抓
  place() {
    const box = this.canvas.parentElement;
    const scale = Math.min((box.clientWidth - 32) / this.width, (box.clientHeight - 32) / this.height);
    return { scale, x: (box.clientWidth - this.width * scale) / 2, y: (box.clientHeight - this.height * scale) / 2 };
  }

  draw() {
    const box = this.canvas.parentElement;
    if (!this.image || this.canvas.hidden || !box.clientWidth) return;
    const ratio = window.devicePixelRatio || 1;
    this.canvas.width = box.clientWidth * ratio;
    this.canvas.height = box.clientHeight * ratio;
    const context = this.canvas.getContext("2d");
    context.scale(ratio, ratio);
    const { scale, x, y } = this.place();
    const [left, top, right, bottom] = this.crop;
    const width = this.width * scale;
    const height = this.height * scale;
    const [cx, cy, cw, ch] = [x + left * scale, y + top * scale, (right - left) * scale, (bottom - top) * scale];
    context.drawImage(this.image, x, y, width, height);
    context.fillStyle = "rgba(0, 0, 0, 0.5)";           // 裁剪框外面变暗
    context.beginPath();
    context.rect(x, y, width, height);
    context.rect(cx, cy, cw, ch);
    context.fill("evenodd");
    context.strokeStyle = "#fff";
    context.lineWidth = 2;
    context.strokeRect(cx, cy, cw, ch);
    context.fillStyle = "#fff";
    for (const [hx, hy] of [[cx, cy], [cx + cw, cy], [cx, cy + ch], [cx + cw, cy + ch]]) {
      context.fillRect(hx - 8, hy - 8, 16, 16);
    }
  }

  down(event) {
    if (!this.image || this.mode) return;
    event.preventDefault();
    const [px, py] = photoPoint(this.canvas, event);
    const { scale, x, y } = this.place();
    const [left, top, right, bottom] = this.crop;
    const screen = { l: x + left * scale, t: y + top * scale, r: x + right * scale, b: y + bottom * scale };
    // 找最近的角；框很小的时候几个角会挤在一起，所以要比较距离
    let best = HANDLE;
    let mode = null;
    for (const corner of ["lt", "rt", "lb", "rb"]) {
      const distance = Math.hypot(px - screen[corner[0]], py - screen[corner[1]]);
      if (distance < best) [best, mode] = [distance, corner];
    }
    if (!mode && px > screen.l && px < screen.r && py > screen.t && py < screen.b) mode = "move";
    if (!mode) return;
    this.mode = mode;
    this.pointer = event.pointerId;
    this.start = { px, py, crop: [...this.crop] };
    this.canvas.setPointerCapture(event.pointerId);
  }

  move(event) {
    if (!this.mode || event.pointerId !== this.pointer) return;
    const [px, py] = photoPoint(this.canvas, event);
    const { scale } = this.place();
    let dx = (px - this.start.px) / scale;
    let dy = (py - this.start.py) / scale;
    let [left, top, right, bottom] = this.start.crop;
    const minimum = Math.max(8, Math.min(this.width, this.height) * 0.05);
    if (this.mode === "move") {
      dx = Math.max(-left, Math.min(this.width - right, dx));
      dy = Math.max(-top, Math.min(this.height - bottom, dy));
      [left, right, top, bottom] = [left + dx, right + dx, top + dy, bottom + dy];
    } else {
      if (this.mode[0] === "l") left = Math.max(0, Math.min(right - minimum, left + dx));
      else right = Math.min(this.width, Math.max(left + minimum, right + dx));
      if (this.mode[1] === "t") top = Math.max(0, Math.min(bottom - minimum, top + dy));
      else bottom = Math.min(this.height, Math.max(top + minimum, bottom + dy));
    }
    this.crop = [left, top, right, bottom];
    this.draw();
  }
}
