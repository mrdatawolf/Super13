// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The pullback transition: we're drawn backwards down a long hall, so the old
// picture shrinks away at the far end while glowing frames pass us. It goes
// dark, and the new one fades in. The times match those in screens/transitions.py.

const PULLED = [0.03, 0.74], FAR = 15;      // when we move, and how far
const DIMMED = [0.52, 0.72], FADED_IN = [0.7, 0.96];
const HALL_GAP = 0.85, HALL_COLORS = ["255, 62, 120", "255, 196, 46", "52, 208, 232"];

function hallDepth(p) {
  const q = clamp((p - PULLED[0]) / (PULLED[1] - PULLED[0]));
  return 1 + (FAR - 1) * q * q * (1.6 - 0.6 * q);
}

const dimTo = (card, light) => setMask(card, light >= 1 ? "" : `linear-gradient(rgba(0, 0, 0, ${light}), rgba(0, 0, 0, ${light}))`);

// Draw the moment t seconds into it. It's length seconds long.
function drawPullback(canvas, before, after, t, length) {
  const { g, w, h, dpr } = clearCanvas(canvas), p = clamp(t / length), depth = hallDepth(p);
  const light = 1 - smooth((p - DIMMED[0]) / (DIMMED[1] - DIMMED[0]));
  const shown = smooth((p - FADED_IN[0]) / (FADED_IN[1] - FADED_IN[0]));
  before.style.transform = `scale(${1 / depth})`;
  dimTo(before, light);
  after.style.transform = `scale(${1 + 0.12 * (1 - shown)})`;
  dimTo(after, shown);
  if (light <= 0 || depth <= 1) return;

  const x0 = w / 2, y0 = h / 2, s = Math.min(w, h) / 400;
  // The hall's outline at a distance: 1 is the edge of the screen.
  const box = (d) => [x0 / d, y0 / d];
  const nearest = 0.35, frames = [];
  for (let i = 1, d; (d = depth - i * HALL_GAP) > nearest; i++) frames.push([d, i]);
  // Walls, floor and ceiling, a stretch at a time, darker further away.
  let far = depth;
  for (const [d, i] of [...frames, [nearest, frames.length + 1]]) {
    const [a, b] = box(far), [c, e] = box(d), color = HALL_COLORS[i % 3], near = clamp(1.6 / far);
    g.fillStyle = `rgba(${color}, ${0.16 * near * light})`;
    g.beginPath();
    g.rect(x0 - c, y0 - e, c * 2, e * 2);
    g.rect(x0 - a, y0 - b, a * 2, b * 2);
    g.fill("evenodd");
    // Rows of dots on the floor and ceiling, as in a printed comic.
    g.fillStyle = `rgba(${color}, ${0.5 * near * light})`;
    for (let row = 0; row < 3; row++) {
      const z = far + (d - far) * (row + 0.5) / 3, [u, v] = box(z), r = 7 * s / z;
      if (z <= nearest || r < 0.4) continue;
      g.beginPath();
      for (let k = -5; k <= 5; k++) for (const side of [-1, 1]) {
        const x = x0 + u * k / 5.5, y = y0 + v * side;
        g.moveTo(x + r, y);
        g.arc(x, y, r, 0, 7);
      }
      g.fill();
    }
    far = d;
  }
  const [a, b] = box(depth), [c, e] = box(nearest);      // the corners
  g.strokeStyle = `rgba(255, 255, 255, ${0.35 * light})`;
  g.lineWidth = 1.5 * s;
  g.beginPath();
  for (const [i, j] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
    g.moveTo(x0 + a * i, y0 + b * j);
    g.lineTo(x0 + c * i, y0 + e * j);
  }
  g.stroke();
  for (const [d, i] of [[depth, 0], ...frames]) {
    const [u, v] = box(d), color = HALL_COLORS[i % 3], bright = light * clamp(0.35 + 1.2 / d);
    for (const [wide, alpha] of [[16, 0.16], [8, 0.3], [3, 1]]) {        // a glow, then the tube
      g.strokeStyle = `rgba(${wide === 3 ? "255, 255, 255" : color}, ${alpha * bright})`;
      g.lineWidth = Math.max(0.6 * dpr, wide * s / Math.max(0.5, d) ** 0.7);
      g.strokeRect(x0 - u, y0 - v, u * 2, v * 2);
    }
  }
}
