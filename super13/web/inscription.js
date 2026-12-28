// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The inscription transition: letters of fire are written across the old
// picture, burning it away, then flare and cool as the new one appears. The
// script and the times match those in screens/transitions.py.

const WRITTEN = [0.03, 0.6], FLARING = [0.6, 0.74], COOLED = [0.74, 0.95];
const LETTERS = 12, ADVANCES = [1.3, 1.35, 1.9, 1.3, 1.95, 1.3];
// Each letter's strokes: [how thick, whether it's dots, curves of four points].
const SCRIPT = [
  [[1, false, [[0.02, -0.8, 0.2, -1.1, 0.34, -1, 0.24, -0.6], [0.24, -0.6, 0.1, 0.2, -0.2, 0.9, -0.85, 1.45]]], [2, false, [[0.22, -0.72, 0.5, -1.2, 0.95, -1, 0.86, -0.45], [0.86, -0.45, 0.78, 0.05, 0.42, 0.08, 0.46, -0.24]]], [1, true, [[0.4, -1.45, 0.43, -1.45, 0.46, -1.45, 0.49, -1.45], [0.8, -1.45, 0.83, -1.45, 0.86, -1.45, 0.89, -1.45], [0.6, -1.75, 0.63, -1.75, 0.66, -1.75, 0.69, -1.75]]]],
  [[1, false, [[0.75, -2.1, 0.4, -1.7, 0.3, -1.1, 0.25, -0.05]]], [2, false, [[0.22, -0.72, 0.5, -1.2, 0.95, -1, 0.86, -0.45], [0.86, -0.45, 0.78, 0.05, 0.42, 0.08, 0.46, -0.24]]]],
  [[1, false, [[0.02, -0.8, 0.2, -1.1, 0.34, -1, 0.24, -0.6], [0.24, -0.6, 0.1, 0.2, -0.2, 0.9, -0.85, 1.45]]], [2, false, [[0.22, -0.72, 0.5, -1.2, 0.95, -1, 0.86, -0.45], [0.86, -0.45, 0.78, 0.05, 0.42, 0.08, 0.46, -0.24]]], [2, false, [[0.84, -0.72, 1.12, -1.2, 1.57, -1, 1.48, -0.45], [1.48, -0.45, 1.4, 0.05, 1.04, 0.08, 1.08, -0.24]]], [1, false, [[0.7, -1.4, 0.76, -1.55, 0.84, -1.7, 0.95, -1.85]]]],
  [[2, false, [[0.95, -0.95, 0.3, -1.2, 0.05, -0.55, 0.25, -0.2], [0.25, -0.2, 0.5, 0.15, 1.05, 0.05, 0.95, -0.42]]], [1, false, [[0.45, -1.35, 0.4, -1.8, 0.95, -1.85, 0.9, -1.5], [0.9, -1.5, 0.85, -1.3, 0.62, -1.4, 0.7, -1.55]]]],
  [[1, false, [[0.75, -2.1, 0.4, -1.7, 0.3, -1.1, 0.25, -0.05]]], [2, false, [[0.22, -0.72, 0.5, -1.2, 0.95, -1, 0.86, -0.45], [0.86, -0.45, 0.78, 0.05, 0.42, 0.08, 0.46, -0.24]]], [2, false, [[0.84, -0.72, 1.12, -1.2, 1.57, -1, 1.48, -0.45], [1.48, -0.45, 1.4, 0.05, 1.04, 0.08, 1.08, -0.24]]], [1, false, [[0.2, 0.03, 0.6, 0.1, 1, -0.04, 1.55, 0]]]],
  [[1, false, [[0.02, -0.8, 0.2, -1.1, 0.34, -1, 0.24, -0.6], [0.24, -0.6, 0.1, 0.2, -0.2, 0.9, -0.85, 1.45]]], [2, false, [[0.22, -0.72, 0.5, -1.2, 0.95, -1, 0.86, -0.45], [0.86, -0.45, 0.78, 0.05, 0.42, 0.08, 0.46, -0.24]]], [1, false, [[0.7, -1.4, 0.76, -1.55, 0.84, -1.7, 0.95, -1.85]]]],
];

// The line of writing, to fit a canvas: {unit, strokes: [{begun, done, thick, points}]}.
let penned = { size: "" };
function writeScript(w, h) {
  if (penned.size === `${w}x${h}`) return penned;
  const order = Array.from({ length: LETTERS }, (_, i) => i % SCRIPT.length);
  const total = order.reduce((n, i) => n + ADVANCES[i], 0);
  const unit = Math.min(w * 0.94 / total, h / 3.9), left = (w - unit * (total - 0.4)) / 2;
  const middle = h / 2 + unit * 0.3, strokes = [];
  let along = 0;
  for (const i of order) {
    const begun = (left + along * unit) / w, each = ADVANCES[i] * unit / w / SCRIPT[i].length;
    SCRIPT[i].forEach(([thick, dots, curves], n) => {
      const runs = [];
      for (const c of curves) {
        const run = [];
        for (let k = 0; k <= 14; k++) {
          const q = k / 14, m = [(1 - q) ** 3, 3 * q * (1 - q) ** 2, 3 * q * q * (1 - q), q ** 3];
          const x = left + (along + m.reduce((s, v, j) => s + v * c[j * 2], 0)) * unit;
          const y = m.reduce((s, v, j) => s + v * c[j * 2 + 1], 0) * unit;
          run.push([x, middle + y + ((x / w - 0.5) * 2) ** 2 * unit * 0.25]);     // it's a ring, after all
        }
        if (dots || !runs.length) runs.push(run); else runs[runs.length - 1].push(...run.slice(1));
      }
      for (const points of runs) strokes.push({ begun: begun + n * each, done: begun + (n + 1.3) * each, thick, points });
    });
    along += ADVANCES[i];
  }
  return penned = { size: `${w}x${h}`, unit, strokes };
}

// Add a stroke as far as it's written, thinner towards its ends as a pen makes it.
function addStroke(g, points, share, width) {
  const last = points.length - 1, upTo = share * last;
  let from = points[0];
  for (let i = 1; i <= last && i - 1 < upTo; i++) {
    const part = Math.min(1, upTo - i + 1), [a, b] = points[i - 1], [c, e] = points[i];
    const to = [a + (c - a) * part, b + (e - b) * part];
    g.lineWidth = width * (0.35 + 0.65 * Math.sin(Math.PI * Math.min(1, (i + 1) / (last + 2))));
    g.beginPath();
    g.moveTo(...from);
    g.lineTo(...to);
    g.stroke();
    from = to;
  }
}

// Draw the moment t seconds into it. It's length seconds long.
function drawInscription(canvas, before, after, t, length) {
  const { g, w, h, dpr } = clearCanvas(canvas), p = clamp(t / length);
  const span = ([a, b]) => clamp((p - a) / (b - a)), pen = -0.04 + 1.12 * span(WRITTEN);
  const { unit, strokes } = writeScript(w, h), shown = smooth(span(COOLED));
  const writing = p < WRITTEN[1], glow = 1 - shown;
  const flare = Math.sin(Math.PI * span(FLARING));

  // The old picture is there only ahead of the pen. The mask is on its card,
  // which needn't be as wide as the screen.
  const box = before.getBoundingClientRect(), edge = pen * innerWidth - box.left;
  setMask(before, writing ? `linear-gradient(90deg, transparent ${edge}px, #000 ${edge + 34}px)` : "linear-gradient(transparent, transparent)");
  setMask(after, shown >= 1 ? "" : `linear-gradient(rgba(0, 0, 0, ${shown}), rgba(0, 0, 0, ${shown}))`);
  if (glow <= 0) return;

  g.globalCompositeOperation = "lighter";
  g.lineCap = g.lineJoin = "round";
  const x0 = pen * w, y0 = h / 2;
  if (writing) {                                // the burning edge
    const wide = 60 * dpr, light = g.createLinearGradient(x0 - wide, 0, x0 + wide * 0.8, 0);
    light.addColorStop(0, "rgba(255, 90, 0, 0)");
    light.addColorStop(0.6, "rgba(255, 130, 20, 0.35)");
    light.addColorStop(1, "rgba(255, 90, 0, 0)");
    g.fillStyle = light;
    g.fillRect(x0 - wide, 0, wide * 1.8, h);
  } else if (flare > 0) {
    const light = g.createRadialGradient(w / 2, y0, 0, w / 2, y0, w * 0.55);
    light.addColorStop(0, `rgba(255, 120, 20, ${0.3 * flare})`);
    light.addColorStop(1, "rgba(255, 90, 0, 0)");
    g.fillStyle = light;
    g.fillRect(0, 0, w, h);
  }
  const flicker = 0.9 + 0.1 * Math.sin(t * 23) * Math.sin(t * 7.3);
  for (const [wide, color, alpha] of [[0.62, "255, 80, 0", 0.1], [0.3, "255, 110, 10", 0.28], [0.13, "", 1]]) {
    for (const s of strokes) {
      if (pen <= s.begun) continue;
      const hot = Math.max(flare, 1 - (pen - s.begun) / 0.16);      // white where it's fresh
      const shade = color || `255, ${Math.round(150 + 90 * clamp(hot))}, ${Math.round(40 + 150 * clamp(hot))}`;
      g.strokeStyle = `rgba(${shade}, ${alpha * glow * flicker * (color ? 1 + flare : 1)})`;
      addStroke(g, s.points, clamp((pen - s.begun) / (s.done - s.begun)), unit * wide * (s.thick === 2 ? 1 : 0.6));
    }
  }
  // Sparks thrown from the pen, which rise and go out.
  const random = randoms(71), burning = length * (WRITTEN[1] - WRITTEN[0]);
  for (let i = 0; i < 130; i++) {
    const born = length * WRITTEN[0] + burning * random(), life = 0.4 + 0.8 * random(), age = t - born;
    const off = random() - 0.5, high = random() - 0.5, drift = random(), size = random();
    if (age < 0 || age > life) continue;
    const x = (-0.04 + 1.12 * (born / length - WRITTEN[0]) / (WRITTEN[1] - WRITTEN[0])) * w;
    const fade = 1 - age / life;
    g.fillStyle = `rgba(255, ${Math.round(120 + 110 * fade)}, 50, ${fade * glow})`;
    g.beginPath();
    g.arc(x + (off * 0.8 + (drift - 0.6) * age * 1.4) * unit, y0 + (high * 2.6 - age * 1.7 * (0.5 + drift)) * unit,
          (0.6 + 1.8 * size) * dpr * (0.4 + 0.6 * fade), 0, 7);
    g.fill();
  }
}
