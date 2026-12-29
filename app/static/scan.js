// The "dark scan line": a coral line reads a sheet of paper and the words behind it settle as Markdown.

export const SAMPLE_LINES = ["# Project proposal", "", "We will **rebuild** the", "booking page in *six*", "weeks.", "", "## Goals", "- Faster checkout", "- Fewer support calls", "- Works on phones"];

const ENTER = 300;
const FILL = 1000; // the line never crosses the paper faster than this, so it can be seen
const RAMP = 300;
const SETTLE = 900;
const HOLD = 300;
const LEAVE = 150;
const FAIL = 900;
const STILL = 600;
const TICK = 100;

// MarkItDown reports no progress, so the percentage is an estimate from the file's type and size:
// [fixed milliseconds, milliseconds per megabyte]
const PACE = { PDF: [1200, 3500], Excel: [800, 5000], Word: [600, 1500], PowerPoint: [600, 800], ZIP: [1500, 2000] };

export function expectedTime({ kind, size = 0 }) {
  const [fixed, perMegabyte] = PACE[kind] ?? [500, 600];
  return fixed + (perMegabyte * size) / 1024 / 1024;
}

// steady up to 90%, then ever slower; it only reaches 100% when the converter has really finished
export function estimate(elapsed, expected) {
  const x = elapsed / expected;
  const paced = x < 1 ? 0.9 * x : 0.9 + 0.09 * (1 - Math.exp(-(x - 1) / 2));
  return Math.min(paced, (0.9 * elapsed) / FILL);
}

const clamp = (x) => Math.max(0, Math.min(1, x));
const easeOut = (x) => 1 - (1 - x) ** 4;
const mix = (a, b, t) => a + (b - a) * t;
const random = (n) => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };

function box(c, x, y, w, h, r) {
  c.beginPath();
  c.roundRect(x, y, w, h, r);
}

export function createScan(canvas, onProgress = () => {}) {
  const context = canvas.getContext("2d");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let scene = null; // what is on the paper right now
  let frame = 0;
  let ticker = 0;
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

  // how far through the file we are, from 0 to 1
  function fraction(now) {
    if (scene.phase === "filling") return estimate(now - scene.startedAt, scene.expected);
    if (scene.phase === "finishing") return mix(scene.from, 1, clamp((now - scene.finishedAt) / scene.ramp));
    return scene.from ?? 0;
  }

  // where the paper and line are at a moment in time
  function pose(now) {
    const { phase, lines, failed, message } = scene;
    const base = { leave: 0, lines, failed, message, percent: null, shown: 0, now };
    if (phase === "still") return { ...base, enter: 1, line: 0.45, settled: 0.45 };
    const enter = reduced.matches ? 1 : easeOut(clamp((now - scene.startedAt) / ENTER));
    const done = fraction(now);
    if (phase === "filling") return { ...base, enter, line: done, settled: 0, percent: percentOf(done) };
    const since = now - scene.finishedAt;
    if (phase === "failed") return { ...base, enter, line: done, settled: 0, shown: clamp(since / 250), leave: clamp((since - FAIL + LEAVE) / LEAVE) };
    if (reduced.matches) return { ...base, enter, line: 1, settled: 1.3 };
    // the finishing touch: once the line is at the bottom, the characters fly into place
    const after = since - scene.ramp;
    return {
      ...base, enter, line: done,
      settled: clamp(after / SETTLE) * 1.3,
      percent: after < 150 ? percentOf(done) : null,
      leave: clamp((after - SETTLE - HOLD) / LEAVE),
    };
  }

  function percentOf(done) {
    return done >= 1 ? 100 : Math.min(99, Math.floor(done * 100));
  }

  function report(now) {
    if (scene.phase === "filling") onProgress(percentOf(fraction(now)));
    else if (scene.phase === "finishing") onProgress(percentOf(reduced.matches ? 1 : fraction(now)));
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
    // small marks drifting up from the line, so a long wait still looks alive
    if (p.percent !== null && p.percent < 100 && !reduced.matches) {
      c.font = `600 ${size * 0.8}px ui-monospace, Consolas, monospace`;
      for (let i = 0; i < 18; i++) {
        const rise = (p.now * (0.03 + 0.03 * random(i + 1)) + random(i + 7) * 140) % 140;
        const my = by - 14 - rise;
        if (my < y + 20) continue;
        c.globalAlpha = alpha * (1 - rise / 140);
        c.fillStyle = i % 4 ? "#7CF5D6" : "#FFD84D";
        c.fillText("#*-|>_01"[i % 8], left + random(i + 3) * pw * 0.8, my);
      }
      c.globalAlpha = alpha;
    }

    if (p.failed) {
      c.globalAlpha = p.shown * (1 - p.leave);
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
        if (ly > y + ph - 20) return;
        Array.from(line).slice(0, room).forEach((char, k) => {
          if (char === " ") return;
          const id = i * 41 + k;
          const e = easeOut(clamp(((p.settled * ph + y - ly) / ph - 0.04 * random(id + 5)) / 0.26));
          if (e === 0) return;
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
    if (p.percent !== null) {
      c.globalAlpha = alpha;
      c.fillStyle = "#FF5A3C";
      box(c, x + pw / 2 - 44, by - 19, 88, 38, 19);
      c.fill();
      c.fillStyle = "#1D0600";
      c.font = '700 21px "Familjen Grotesk", sans-serif';
      c.textAlign = "center";
      c.fillText(`${p.percent}%`, x + pw / 2, by + 1);
      c.textAlign = "left";
    }
    c.globalAlpha = 1;
  }

  function loop() {
    paint();
    frame = requestAnimationFrame(loop);
  }

  function stop() {
    cancelAnimationFrame(frame);
    clearInterval(ticker);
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

    start(file) {
      stop();
      scene = { phase: "filling", lines: [], failed: false, startedAt: performance.now(), expected: expectedTime(file) };
      onProgress(0);
      // a timer reports the percentage even when no frames are drawn (reduced motion, background tab)
      ticker = setInterval(() => {
        report(performance.now());
        if (reduced.matches) paint();
      }, TICK);
      if (reduced.matches) paint();
      else loop();
    },

    // Plays the rest of the file through, then resolves. A timer decides when it is over,
    // so the queue keeps moving even when the tab is in the background and no frames are drawn.
    finish({ ok, lines = [], reason = "" }) {
      const now = performance.now();
      const message = reason.startsWith("No text") ? "No text found" : "Could not be converted";
      const from = fraction(now);
      // a quick file still takes a moment to reach the bottom, so the line is seen to travel
      const ramp = Math.max(RAMP, FILL - (now - scene.startedAt));
      Object.assign(scene, { phase: ok ? "finishing" : "failed", lines, failed: !ok, message, from, ramp, finishedAt: now });
      if (reduced.matches) {
        if (ok) onProgress(100);
        paint();
      }
      const wait = reduced.matches ? STILL : ok ? ramp + SETTLE + HOLD + LEAVE : FAIL;
      return new Promise((done) => {
        settle = done;
        timer = setTimeout(() => {
          if (ok) onProgress(100);
          clearInterval(ticker);
          done();
        }, wait);
      });
    },

    stop,
  };
}
