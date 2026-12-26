// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The rain transition for screens with room for detail: the old picture runs
// down the glass and is gone, then a wiper clears the glass and leaves the new
// one. Everything depends only on the time, so a slow phone just draws fewer
// frames. All sizes here are in the canvas's own pixels.

const WIND = 0.07;              // how far the rain leans, in radians
const SHARPEST = 2;             // canvas pixels to a CSS pixel, at most
const TOO_SLOW = 0.034;         // seconds a frame may take before using fewer

let wet = null;                 // what was prepared for the picture being washed
let sharpness = SHARPEST;
let pace = { last: 0, frames: 0, total: 0 };

// The same numbers every time, so each drop keeps its place between frames.
function randoms(seed) {
  return () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };
}

const clamp = (n) => Math.max(0, Math.min(1, n));
const smooth = (n) => { n = clamp(n); return n * n * (3 - 2 * n); };

function newCanvas(w, h) {
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w));
  c.height = Math.max(1, Math.round(h));
  return c;
}

// The picture or name in card as a canvas, and where it goes. Null until the
// picture has loaded.
function copyCard(card, dpr) {
  const el = card.firstChild, r = el.getBoundingClientRect();
  if (!r.width || (el.tagName === "IMG" && !(el.complete && el.naturalWidth))) return null;
  const c = newCanvas(r.width * dpr, r.height * dpr), g = c.getContext("2d");
  if (el.tagName === "IMG") {
    g.imageSmoothingEnabled = !el.classList.contains("pixels");
    g.drawImage(el, 0, 0, c.width, c.height);
    if (el.classList.contains("dark")) {        // turn dark ink light, as the page does
      g.globalCompositeOperation = "difference";
      g.fillStyle = "#fff";
      g.fillRect(0, 0, c.width, c.height);
      g.globalCompositeOperation = "destination-in";
      g.drawImage(el, 0, 0, c.width, c.height);
    }
  } else {
    const style = getComputedStyle(el), size = parseFloat(style.fontSize) * dpr;
    g.font = `900 condensed ${size}px ${style.fontFamily}`;
    g.fillStyle = style.color;
    g.textAlign = "center";
    g.textBaseline = "middle";
    el.textContent.split("\n").forEach((line, i) => g.fillText(line, c.width / 2, size * (i + 0.5)));
  }
  return { picture: c, x: Math.round(r.x * dpr), y: Math.round(r.y * dpr) };
}

// A falling drop, blurred by its speed.
function streakSprite() {
  const c = newCanvas(8, 128), g = c.getContext("2d");
  const along = g.createLinearGradient(0, 0, 0, 128), across = g.createLinearGradient(0, 0, 8, 0);
  along.addColorStop(0, "rgba(170, 205, 255, 0)");
  along.addColorStop(0.75, "rgba(190, 220, 255, .6)");
  along.addColorStop(0.97, "rgba(235, 246, 255, 1)");
  along.addColorStop(1, "rgba(235, 246, 255, 0)");
  g.fillStyle = along;
  g.fillRect(0, 0, 8, 128);
  across.addColorStop(0, "rgba(0, 0, 0, 0)");
  across.addColorStop(0.5, "#000");
  across.addColorStop(1, "rgba(0, 0, 0, 0)");
  g.globalCompositeOperation = "destination-in";
  g.fillStyle = across;
  g.fillRect(0, 0, 8, 128);
  return c;
}

// A drop sitting on the glass. It shows the world upside down, so it's
// brightest along the bottom.
function beadSprite(light) {
  const c = newCanvas(64, 64), g = c.getContext("2d");
  const fill = (x, y, r0, r1, stops) => {
    const s = g.createRadialGradient(x, y, r0, x, y, r1);
    for (const [at, alpha] of stops) s.addColorStop(at, `rgba(${light}, ${alpha})`);
    g.fillStyle = s;
    g.fillRect(0, 0, 64, 64);
  };
  g.beginPath();
  g.arc(32, 32, 29, 0, 7);
  g.clip();
  g.fillStyle = "rgba(6, 10, 18, .55)";
  g.fillRect(0, 0, 64, 64);
  fill(32, 24, 18, 38, [[0, 0], [0.6, 0.16], [1, 0.85]]);
  fill(23, 19, 0, 8, [[0, 0.95], [0.4, 0.5], [1, 0]]);
  return c;
}

function prepare(before, w, h, dpr) {
  const copy = copyCard(before, dpr);
  if (!copy) return null;
  const unit = Math.min(w, h) / 360, next = randoms(49);

  // Water runs in rivulets, so neighbouring strips move nearly together.
  // Returns a function of x that wanders smoothly between 0 and 1.
  const wander = (...sizes) => {
    const waves = sizes.map(([size, much]) =>
      ({ size: size * unit, much, at: Array.from({ length: Math.ceil(w / (size * unit)) + 2 }, next) }));
    const most = waves.reduce((sum, wave) => sum + wave.much, 0);
    return (x) => clamp((waves.reduce((sum, { size, much, at }) => {
      const i = Math.floor(x / size), f = smooth(x / size - i);
      return sum + much * (at[i] * (1 - f) + at[i + 1] * f);
    }, 0) / most - 0.2) * 1.67);
  };
  const strip = Math.max(1, Math.round(unit * 0.8)), strips = [];
  const wait = wander([110, 1], [37, 0.8], [15, 0.5]), run = wander([24, 1], [9, 0.8]);
  for (let x = 0; x < copy.picture.width; x += strip)
    strips.push({ x, width: Math.min(strip, copy.picture.width - x),
                  wait: wait(x), run: 0.35 + run(x) * 0.85 });

  // Far drops are thin, slow and faint; near ones long, quick and blurred.
  const rain = [];
  for (const [count, speed, long, wide, alpha] of
       [[170, 1.25, 0.09, 1.4, 0.45], [90, 1.9, 0.17, 2.2, 0.65], [16, 3, 0.4, 5.5, 0.3]])
    for (let i = 0; i < count; i++)
      rain.push({ x: next(), y: next(), speed: speed * (0.85 + next() * 0.3) * h,
                  long: long * (0.7 + next() * 0.6) * h, wide: wide * unit, alpha: alpha * (0.6 + next() * 0.4) });

  const beads = [], runners = [];
  const many = Math.min(520, Math.round(w * h / (unit * unit) / 520));
  for (let i = 0; i < many; i++)
    beads.push({ x: next() * w, y: next() * h, r: (0.9 + 4.8 * next() ** 2.5) * unit,
                 from: next() ** 0.7, warm: next() < 0.3 });
  for (let i = 0; i < 14; i++)
    runners.push({ x: next() * w, y: next() * h * 0.6, r: (3 + next() * 2.5) * unit,
                   from: 0.15 + next() * 0.6, speed: (0.25 + next() * 0.45) * h, sway: next() * 6 });
  const arcs = Array.from({ length: 26 }, () => ({ at: next(), long: 0.05 + next() * 0.16,
                                                   wide: (0.5 + next() * 1.4) * unit }));
  return { ...copy, card: before, w, h, unit, strips, rain, beads, runners, arcs,
           streak: streakSprite(), cool: beadSprite("205, 228, 255"), warm: beadSprite("255, 190, 150") };
}

// The old picture, partly washed away.
function drawWashing(g, washed) {
  const { picture, x, y, strips } = wet, tall = picture.height;
  for (const s of strips) {
    const u = clamp((washed - s.wait * 0.38) / 0.62);
    if (u >= 1) continue;
    const slide = u * u * tall * s.run, stretch = 1 + u * 1.9 * s.run;
    g.globalAlpha = 1 - smooth(u);
    g.drawImage(picture, s.x, 0, s.width, tall, x + s.x, y + slide, s.width, tall * stretch);
  }
  g.globalAlpha = 1;
}

function drawBeads(g, t, washing) {
  const put = (sprite, x, y, r, alpha) => {
    g.globalAlpha = alpha;
    g.drawImage(sprite, x - r, y - r * 1.12, r * 2, r * 2.24);
  };
  for (const b of wet.beads) {
    const grown = clamp((t / washing - b.from * 0.9) * 8);
    if (grown) put(b.warm ? wet.warm : wet.cool, b.x, b.y, b.r * (0.5 + grown / 2), grown * 0.8);
  }
  for (const d of wet.runners) {
    const age = t - d.from * washing;
    if (age <= 0) continue;
    // Drops stick and slip on their way down.
    const y = d.y + d.speed * (age + Math.sin(age * 7 + d.sway) / 9);
    const trail = Math.min(y - d.y, wet.h * 0.22);
    g.globalAlpha = 0.3;
    if (trail > 0) g.drawImage(wet.streak, d.x - d.r * 0.55, y - trail, d.r * 1.1, trail);
    put(wet.cool, d.x, y, d.r, 0.95);
  }
  g.globalAlpha = 1;
}

function drawFalling(g, t, strength) {
  if (strength <= 0) return;
  const { w, h, rain, streak } = wet, lean = Math.tan(WIND) * h;
  g.save();
  g.rotate(WIND);
  for (const r of rain) {
    const y = (r.y * (h + r.long) + t * r.speed) % (h * 1.15 + r.long);
    g.globalAlpha = r.alpha * strength;
    g.drawImage(streak, r.x * (w + 2 * lean), y - r.long - lean, r.wide, r.long);
  }
  g.restore();
}

// The wiper turns about a point below the screen. Returns that point, and the
// blade's angle when it's done of the way across.
function wiper(w, h, done) {
  const x = w / 2, y = h + w * 0.32, edge = Math.atan2(y - h, x) - 0.06;
  return { x, y, start: Math.PI + edge, angle: Math.PI + edge + (Math.PI - 2 * edge) * done,
           reach: 2 * (w + h) };
}

// The corners of the part that's been wiped.
function wiped({ x, y, start, angle, reach }) {
  const corners = [[x, y]];
  for (let a = angle; ; a -= 0.5) {
    const at = Math.max(a, start);
    corners.push([x + Math.cos(at) * reach, y + Math.sin(at) * reach]);
    if (a <= start) return corners;
  }
}

function drawBlade(g, { x, y, start, angle, reach }) {
  const { w, h, unit, arcs } = wet;
  const near = Math.min(h * 0.2, w * 0.2), far = Math.hypot(w / 2, y) - near;
  // Thin lines of water left behind, which drain away.
  for (const a of arcs) {
    const r = near + a.at * far;
    g.lineWidth = a.wide;
    for (let part = 0; part < 4; part++) {
      const from = Math.max(start, angle - a.long * (part + 1) / 4), to = angle - a.long * part / 4;
      if (from >= to) break;
      g.strokeStyle = `rgba(205, 228, 255, ${0.34 * (1 - part / 4)})`;
      g.beginPath();
      g.arc(x, y, r, from, to);
      g.stroke();
    }
  }
  const line = (ahead, width, style) => {
    const dx = -Math.sin(angle) * ahead * unit, dy = Math.cos(angle) * ahead * unit;
    g.lineWidth = width * unit;
    g.strokeStyle = style;
    g.beginPath();
    g.moveTo(x + dx, y + dy);
    g.lineTo(x + dx + Math.cos(angle) * reach, y + dy + Math.sin(angle) * reach);
    g.stroke();
  };
  line(12, 16, "rgba(190, 220, 255, .07)");     // water pushed along in front
  line(8, 9, "rgba(200, 226, 255, .14)");
  line(5, 3, "rgba(225, 240, 255, .55)");
  line(0, 8, "#07090c");                        // the rubber, and light along its edge
  line(-3.6, 1, "rgba(150, 175, 205, .55)");
}

// Draw the moment t seconds into the rain, which is length seconds long.
function drawRain(canvas, before, after, t, length) {
  const now = performance.now() / 1000, took = now - pace.last;
  pace.last = now;
  if (took < 0.5 && sharpness > 1) {
    pace.total += took;
    if (++pace.frames === 15) {
      if (pace.total / 15 > TOO_SLOW) sharpness = 1;
      pace.frames = pace.total = 0;
    }
  }
  const dpr = Math.min(sharpness, devicePixelRatio || 1);
  const w = Math.round(innerWidth * dpr), h = Math.round(innerHeight * dpr);
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  if (!wet || wet.card !== before || wet.w !== w || wet.h !== h) wet = prepare(before, w, h, dpr);
  const g = canvas.getContext("2d");
  g.clearRect(0, 0, w, h);
  after.style.clipPath = "inset(0 100% 0 0)";
  if (!wet) return;             // the old picture is still loading: leave it up
  show(before, false);          // it's drawn here instead
  const washing = length * 0.625, wiping = length - washing;
  if (t < washing) drawWashing(g, t / washing);
  drawBeads(g, t, washing);
  const blade = t > washing ? wiper(w, h, smooth((t - washing) / (wiping * 0.94))) : null;
  if (blade) {
    const corners = wiped(blade);
    after.style.clipPath =
      `polygon(${corners.map(([x, y]) => `${(x / dpr).toFixed(1)}px ${(y / dpr).toFixed(1)}px`).join(", ")})`;
    g.globalCompositeOperation = "destination-out";
    g.fillStyle = "#000";
    g.beginPath();
    for (const [x, y] of corners) g.lineTo(x, y);
    g.fill();
    g.globalCompositeOperation = "source-over";
  }
  drawFalling(g, t, Math.min(1, t / 0.5, (length - t) / 0.6));
  if (blade) drawBlade(g, blade);
}
