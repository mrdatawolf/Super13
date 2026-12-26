// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The sand transition: dunes rise and bury the old picture in a storm, then the
// wind strips the sand away from the new one. The times and the shape of the
// dunes match those in screens/transitions.py.

const RISES = [0.06, 0.52], CLEARS = [0.6, 0.95];
// The dunes, back to front: [starts, height, length, drift, where in its length], sizes as
// parts of the screen, and the colors of its crest, middle and foot.
const DUNES = [[0, 0.2, 0.95, 0.35, 0.1, "#b98249", "#80532a", "#4a2d14"],
               [0.12, 0.26, 1.25, 0.5, 0.62, "#cf9150", "#8a5526", "#40240e"],
               [0.26, 0.3, 1.6, 0.7, 0.35, "#e0a45c", "#96602c", "#3a200c"]];

let desert = null;                  // what's worked out once for each size

// How high a dune is: a long slope that the wind climbs, then a short drop.
function duneShape(u) {
  u -= Math.floor(u);
  return u < 0.72 ? smooth(u / 0.72) : 1 - smooth((u - 0.72) / 0.28);
}

// Where a dune's surface is at x, as parts of the screen from the top left.
function duneTop([starts, high, long, drift, phase], x, p) {
  const up = smooth((p - RISES[0] - starts * 0.3) / (RISES[1] - RISES[0] - starts * 0.3));
  return 1.04 + high - up * (1.12 + high) - high * duneShape((x - drift * p) / long + phase);
}

// Cloudy noise that repeats, for dust; or fine grains, for the dunes.
function noiseTile(size, cells, next, color, strength) {
  const c = newCanvas(size, size), g = c.getContext("2d"), image = g.createImageData(size, size);
  const grids = cells.map((n) => Array.from({ length: n * n }, next));
  for (let y = 0, at = 0; y < size; y++) for (let x = 0; x < size; x++, at += 4) {
    let v = 0, part = 0.5;
    cells.forEach((n, k) => {
      const u = x / size * n, w = y / size * n, i = Math.floor(u), j = Math.floor(w);
      const a = smooth(u - i), b = smooth(w - j), q = grids[k], s = (m, l) => q[(l % n) * n + m % n];
      v += part * ((s(i, j) * (1 - a) + s(i + 1, j) * a) * (1 - b) + (s(i, j + 1) * (1 - a) + s(i + 1, j + 1) * a) * b);
      part /= 2;
    });
    image.data.set([...color, 255 * clamp((v - 0.28) * 1.7) * strength], at);
  }
  g.putImageData(image, 0, 0);
  return c;
}

function settle(before, w, h) {
  const next = randoms(1965), s = Math.min(w, h) / 400;
  return {
    before, w, h, s,
    dust: noiseTile(192, [3, 6, 12, 24], next, [206, 146, 82], 0.95),
    grit: noiseTile(128, [64, 128], next, [255, 214, 150], 0.5),
    grains: Array.from({ length: Math.round(Math.min(1500, 750 * w * h / (800 * 360 * 4) + 450)) }, () => ({
      x: next(), y: next(), near: next(), speed: 0.7 + next() * 0.9, bob: next() * 6.3 })),
    torn: Array.from({ length: 420 }, (_, i) => ({ born: i / 420, y: next(), speed: 0.5 + next(), up: next(), life: 0.4 + next() * 0.6 })),
  };
}

// How far the wind has cleared a row, as a part of the width.
function cleared(y, p) {
  const front = -0.28 + 1.5 * clamp((p - CLEARS[0]) / (CLEARS[1] - CLEARS[0])) ** 1.25;
  return front + 0.07 * Math.sin(y * 9 + p * 14) + 0.045 * Math.sin(y * 23 - p * 31) + 0.022 * Math.sin(y * 61 + p * 47);
}

function drawDune(g, dune, p) {
  const { w, h, s } = desert, step = 6 * s, tops = [];
  for (let x = 0; x <= w + step; x += step) tops.push([x, duneTop(dune, x / w, p) * h]);
  const highest = Math.min(...tops.map(([, y]) => y));
  if (highest > h) return;
  const body = new Path2D(), crest = new Path2D();
  tops.forEach(([x, y], i) => { (i ? body.lineTo(x, y) : body.moveTo(x, y)); (i ? crest.lineTo(x, y) : crest.moveTo(x, y)); });
  body.lineTo(w + step, h); body.lineTo(0, h); body.closePath();
  const shade = g.createLinearGradient(0, highest, 0, highest + h * 1.15);
  shade.addColorStop(0, dune[5]);
  shade.addColorStop(0.3, dune[6]);
  shade.addColorStop(1, dune[7]);
  g.fillStyle = shade;
  g.fill(body);
  g.save();
  g.clip(body);
  // Ripples follow the surface, and fade into the shade.
  g.lineWidth = 1.6 * s;
  for (let i = 1; i < 17; i++) {
    const down = (i * 15 + i * i * 1.1) * s, line = new Path2D();
    if (highest + down > h) break;
    tops.forEach(([x, y], k) => {
      const wave = y + down + Math.sin(x / (34 * s) + i * 1.9) * 2.6 * s;
      if (k) line.lineTo(x, wave); else line.moveTo(x, wave);
    });
    g.strokeStyle = `rgba(30, 14, 4, ${0.34 - i * 0.014})`;
    g.stroke(line);
    g.translate(0, -2 * s);
    g.strokeStyle = `rgba(255, 214, 148, ${0.2 - i * 0.01})`;
    g.stroke(line);
    g.translate(0, 2 * s);
  }
  g.globalAlpha = 0.3;
  g.fillStyle = desert.pattern;
  g.fillRect(0, Math.max(0, highest), w, h);
  g.restore();
  g.lineWidth = 2.4 * s;
  g.strokeStyle = "rgba(255, 224, 164, .85)";
  g.stroke(crest);
}

// A layer of dust across the screen, moving with the wind.
function drawDust(g, size, speed, rise, t, alpha) {
  const { w, h } = desert, x = t * speed % size, y = t * rise % (size * 0.6);
  g.save();
  g.globalAlpha = alpha;
  g.translate(x, y);
  g.scale(size / 192, size * 0.6 / 192);
  g.fillStyle = desert.clouds;
  g.fillRect(-x / size * 192, -y / size / 0.6 * 192, w / size * 192, h / size / 0.6 * 192);
  g.restore();
}

// Draw the moment t seconds into it. It's length seconds long.
function drawSand(canvas, before, after, t, length) {
  const { g, w, h, dpr } = clearCanvas(canvas), p = clamp(t / length);
  if (!desert || desert.before !== before || desert.w !== w || desert.h !== h) {
    desert = settle(before, w, h);
    desert.pattern = g.createPattern(desert.grit, "repeat");
    desert.clouds = g.createPattern(desert.dust, "repeat");
  }
  const { s } = desert, clearing = p >= CLEARS[0], storm = smooth(p / 0.4) * (1 - smooth((p - 0.72) / 0.26));
  const hidden = "linear-gradient(transparent, transparent)";
  setMask(before, clearing ? hidden : "");
  // The new one is under the sand's edge, so that the edge is what uncovers it.
  const reach = (cleared(0.5, p) + 0.2) * w / dpr;
  setMask(after, clearing ? `linear-gradient(90deg, #000 ${reach}px, transparent ${reach + 60 * s / dpr}px)` : hidden);

  if (cleared(0.5, p) < 1.2) {
    for (const dune of DUNES) drawDune(g, dune, p);
    drawDust(g, 900 * s, 620 * s, 24 * s, t, 0.5 * storm);
    if (clearing) {                 // the wind takes it off in strips
      g.globalCompositeOperation = "destination-out";
      for (const [back, alpha] of [[0, 1], ...Array.from({ length: 9 }, (_, i) => [0.014 * (i + 1), 0.24])]) {
        g.globalAlpha = alpha;
        g.beginPath();
        g.moveTo(-1, 0);
        for (let y = 0; y <= h; y += 3 * s) g.lineTo((cleared(y / h, p) + back) * w, y);
        g.lineTo((cleared(1, p) + back) * w, h);
        g.lineTo(-1, h);
        g.fill();
      }
      g.globalAlpha = 1;
      g.globalCompositeOperation = "source-over";
    }
  }
  drawDust(g, 1500 * s, 1100 * s, -40 * s, t + 3, 0.42 * storm);

  // Grains, the nearer the longer and brighter.
  g.lineCap = "round";
  const shown = Math.round(desert.grains.length * storm);
  for (const [least, most, wide, long, color] of [[0, 0.5, 1.1, 9, "rgba(214, 160, 96, .55)"], [0.5, 0.86, 1.5, 24, "rgba(238, 188, 120, .55)"],
                                                  [0.86, 1.01, 2.2, 58, "rgba(255, 220, 160, .5)"]]) {
    g.beginPath();
    for (let i = 0; i < shown; i++) {
      const d = desert.grains[i];
      if (d.near < least || d.near >= most) continue;
      const x = ((d.x + t * d.speed * (0.5 + d.near)) % 1.15 - 0.08) * w;
      const y = d.y * h + Math.sin(t * 5 + d.bob) * 9 * s, l = long * s * d.speed;
      g.moveTo(x, y);
      g.lineTo(x - l, y + l * 0.07);
    }
    g.lineWidth = wide * s;
    g.strokeStyle = color;
    g.stroke();
  }
  if (clearing) {                   // sand torn off the edge
    g.fillStyle = "#f2bd76";
    for (const d of desert.torn) {
      const born = CLEARS[0] + (CLEARS[1] - CLEARS[0]) * d.born, age = (p - born) * length / (0.55 * d.life);
      if (age < 0 || age >= 1) continue;
      const x = (cleared(d.y, born) + d.speed * 0.34 * age) * w, size = (1.3 + 2 * d.up) * s;
      g.globalAlpha = 1 - age;
      g.fillRect(x, d.y * h - (60 * d.up * age - 25 * age * age) * s, size * 2.6, size);
    }
    g.globalAlpha = 1;
  }
}
