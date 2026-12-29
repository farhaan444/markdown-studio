// The "dark scan line": a coral line reads a sheet of paper and the words behind it settle as Markdown.

export const SAMPLE_LINES = ["# Project proposal", "", "We will **rebuild** the", "booking page in *six*", "weeks.", "", "## Goals", "- Faster checkout", "- Fewer support calls", "- Works on phones"];

const ENTER = 300;
const SWEEP = 1100;
const HOLD = 300;
const LEAVE = 150;
const STILL = 600;
// how far down the paper the line waits while the converter is still working
const WAIT_FROM = 0.06;
const WAIT_TO = 0.22;

const clamp = (x) => Math.max(0, Math.min(1, x));
const easeOut = (x) => 1 - (1 - x) ** 4;
const mix = (a, b, t) => a + (b - a) * t;
const random = (n) => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };

function box(c, x, y, w, h, r) {
  c.beginPath();
  c.roundRect(x, y, w, h, r);
}

export function createScan(canvas) {
  const context = canvas.getContext("2d");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let scene = null; // what is on the paper right now
  let frame = 0;
  let timer = 0;
  let settle = null;

  function paint() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h || !scene) return;
    const ratio = Math.min(2, devicePixelRatio || 1);
    if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
      canvas.width = Math.round(w * ratio);
      canvas.height = Math.round(h * ratio);
    }
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, w, h);
    draw(context, w, h, pose(performance.now()));
  }

  // where the paper and line are at a moment in time
  function pose(now) {
    const { phase, lines, failed, message } = scene;
    if (phase === "still") return { enter: 1, leave: 0, line: 0.45, settled: 0.45, lines, failed, message };
    const enter = easeOut(clamp((now - scene.startedAt) / ENTER));
    const idle = mix(WAIT_FROM, WAIT_TO, (1 - Math.cos((now - scene.startedAt) / 420)) / 2);
    if (phase === "waiting") return { enter, leave: 0, line: idle, settled: 0, lines, failed, message };
    const since = now - scene.revealedAt;
    const swept = clamp(since / SWEEP);
    const line = mix(scene.from, 1.03, swept);
    // after the sweep, finish settling the last characters
    const settled = line + clamp((since - SWEEP) / HOLD) * 0.3;
    return { enter, leave: clamp((since - SWEEP - HOLD) / LEAVE), line, settled, lines, failed, message };
  }

  function draw(c, w, h, p) {
    const ph = Math.max(200, Math.min(h - 60, 620));
    const pw = Math.max(160, Math.min(w - 92, ph * 0.78));
    const x = (w - pw) / 2;
    const y = (h - ph) / 2 + mix(70, 0, p.enter) - p.leave * 60;
    const alpha = p.enter * (1 - p.leave);
    const by = y + p.line * ph;
    const size = Math.min(24, pw / 20);
    const gap = Math.min(size * 2, (ph - 70) / 10.5);
    const left = x + pw * 0.09, top = y + 48;

    c.globalAlpha = alpha;
    c.fillStyle = "#F1FFFB";
    box(c, x, y, pw, ph, 18);
    c.fill();

    c.save();
    box(c, x, y, pw, ph, 18);
    c.clip();
    c.fillStyle = "#062C36";
    c.fillRect(x, y, pw, Math.max(0, by - y));

    // the unread part of the page, drawn as plain bars
    c.beginPath();
    c.rect(x, Math.max(y, by), pw, ph);
    c.clip();
    c.fillStyle = "#0A3540";
    const lines = p.lines.length ? p.lines : SAMPLE_LINES;
    lines.forEach((line, i) => {
      if (!line) return;
      const ly = top + i * gap;
      if (line.startsWith("#")) c.fillRect(left, ly - size * 0.45, pw * 0.6, size * 0.9);
      else {
        c.globalAlpha = alpha * 0.55;
        c.fillRect(left, ly - 4, pw * (0.5 + 0.3 * random(i)), 8);
        c.globalAlpha = alpha;
      }
    });
    c.restore();

    c.textBaseline = "middle";
    if (p.failed) {
      const shown = clamp((p.settled - 0.55) / 0.2);
      c.globalAlpha = shown * (1 - p.leave);
      c.fillStyle = "#FFC9BD";
      c.textAlign = "center";
      c.font = `700 ${size * 1.2}px "Familjen Grotesk", sans-serif`;
      c.fillText(p.message, x + pw / 2, y + ph / 2, pw * 0.88);
      c.textAlign = "left";
    } else {
      c.font = `600 ${size}px ui-monospace, Consolas, monospace`;
      const width = c.measureText("M").width;
      const room = Math.floor((pw * 0.84) / width);
      p.lines.forEach((line, i) => {
        const ly = top + i * gap;
        if (by < ly || ly > y + ph - 20) return;
        Array.from(line).slice(0, room).forEach((char, k) => {
          if (char === " ") return;
          const id = i * 41 + k;
          const e = easeOut(clamp(((p.settled * ph + y - ly) / ph - 0.04 * random(id + 5)) / 0.26));
          const mark = "#*|->".includes(char);
          c.save();
          c.translate(left + k * width + (random(id) - 0.5) * pw * 0.9 * (1 - e), ly - (random(id + 9) * 0.9 + 0.1) * ph * 0.2 * (1 - e));
          c.rotate((random(id + 3) - 0.5) * 5 * (1 - e));
          const grow = 1 + (1 - e) * (mark ? 1.6 : 0.5);
          c.scale(grow, grow);
          c.fillStyle = mark ? "#FFD84D" : e < 0.9 ? "#7CF5D6" : "#F1FFFB";
          c.fillText(char, 0, 0);
          c.restore();
        });
      });
    }

    if (p.line > 0 && p.line < 1) {
      c.globalAlpha = alpha;
      const glow = c.createLinearGradient(0, by - 70, 0, by);
      glow.addColorStop(0, "rgba(255,90,60,0)");
      glow.addColorStop(1, "rgba(255,90,60,0.55)");
      c.fillStyle = glow;
      c.fillRect(x - 30, by - 70, pw + 60, 70);
      c.fillStyle = "#FF5A3C";
      box(c, x - 44, by - 4, pw + 88, 8, 4);
      c.fill();
    }
    c.globalAlpha = 1;
  }

  function loop() {
    paint();
    frame = requestAnimationFrame(loop);
  }

  function stop() {
    cancelAnimationFrame(frame);
    clearTimeout(timer);
    frame = 0;
    settle?.();
    settle = null;
  }

  new ResizeObserver(paint).observe(canvas);
  document.fonts.ready.then(paint);

  return {
    still(lines) {
      stop();
      scene = { phase: "still", lines, failed: false };
      paint();
    },

    start() {
      stop();
      scene = { phase: reduced.matches ? "still" : "waiting", lines: [], failed: false, startedAt: performance.now() };
      if (reduced.matches) paint();
      else loop();
    },

    // Plays the reading of the file through, then resolves. A timer decides when it is over,
    // so the queue keeps moving even when the tab is in the background and no frames are drawn.
    finish({ ok, lines = [], reason = "" }) {
      const now = performance.now();
      const message = reason.startsWith("No text") ? "No text found" : "Could not be converted";
      Object.assign(scene, { lines, failed: !ok, message });
      if (scene.phase === "waiting") {
        scene.from = pose(now).line;
        Object.assign(scene, { phase: "reveal", revealedAt: now });
      } else {
        paint();
      }
      const wait = scene.phase === "reveal" ? SWEEP + HOLD + LEAVE : STILL;
      return new Promise((done) => {
        settle = done;
        timer = setTimeout(done, wait);
      });
    },

    stop,
  };
}
