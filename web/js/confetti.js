// 彩带庆祝效果：一堆彩色小方块从上往下飘落、旋转。（桌面版对应的是 ui/confetti.py）

const COLORS = ["#f25966", "#fabf40", "#59bf73", "#4d8cf2", "#b373e6", "#ff8cbf"];
const between = (low, high) => low + Math.random() * (high - low);

// 盖在 box 上面，不挡手指；放完自己消失
export function confetti(box, { count = 120, duration = 3500 } = {}) {
  const ratio = window.devicePixelRatio || 1;
  const width = box.clientWidth;
  const height = box.clientHeight;
  const canvas = document.createElement("canvas");
  canvas.className = "confetti";
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  box.append(canvas);
  const context = canvas.getContext("2d");
  const pieces = Array.from({ length: count }, () => ({
    x: between(0, width), y: between(-height * 0.5, 0), vx: between(-40, 40), vy: between(120, 260),
    angle: between(0, 6.3), spin: between(-6, 6), wobble: between(0, 6.3),
    w: between(6, 12), h: between(10, 18), color: COLORS[Math.floor(Math.random() * COLORS.length)],
  }));
  const start = performance.now();
  let last = start;
  const step = (now) => {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, width, height);
    for (const piece of pieces) {
      piece.wobble += dt * 4;
      piece.x += (piece.vx + Math.sin(piece.wobble) * 40) * dt;
      piece.y += piece.vy * dt;
      piece.angle += piece.spin * dt;
      context.setTransform(ratio, 0, 0, ratio, piece.x * ratio, piece.y * ratio);
      context.rotate(piece.angle);
      context.fillStyle = piece.color;
      context.fillRect(-piece.w / 2, -piece.h / 2, piece.w, piece.h);
    }
    if (now - start < duration && canvas.isConnected) requestAnimationFrame(step);
    else canvas.remove();
  };
  requestAnimationFrame(step);
}
