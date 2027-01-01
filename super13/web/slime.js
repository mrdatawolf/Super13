// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The slime transition: a greedy green ghost flies around, sees us and comes
// right at us. Its slime covers the old picture, then runs down off the new
// one. The times, in seconds, and the shapes match those in
// screens/transitions.py. Needs katana.js, for its shapes.

const SPLATS = [2.56, 2.84], OOZES = [3.15, 5.2];       // it hits and covers everything; it runs down
// When, where the ghost is, as parts of the width and height, its size, its tilt and how far its mouth is open.
const HAUNTS = [[0, 1.2, 0.2, 0.24, -12, 0.1], [0.7, 0.66, 0.3, 0.3, -16, 0.1], [1.2, 0.2, 0.42, 0.44, -6, 0.15], [1.45, 0.17, 0.56, 0.52, 8, 0.15],
                [1.9, 0.5, 0.5, 0.8, 0, 0.2], [2.05, 0.5, 0.5, 0.8, 0, 0.2], [2.3, 0.5, 0.46, 0.72, 0, 0.9], [2.62, 0.5, 0.5, 4.2, 0, 1.2], [5.4, 0.5, 0.5, 4.2, 0, 1.2]];
const GOO_COLORS = { goo: "#76ce3c", shine: "#e0ffae", dark: "#300e1a", tongue: "#e26078", tooth: "#fcf8e0" }, GOO_EDGE = "#2c6818";

const slimePart = (now, [from, to]) => clamp((now - from) / (to - from));

function ghostShapes(now, gape) {
  const wave = Math.sin(now * 9), shapes = [];
  const add = (color, ...joints) => shapes.push({ color, joints }), oval = (color, ...at) => shapes.push({ color, at });
  add("goo", [0, 18, 34], [8 + 2 * wave, 42, 20], [20 + 5 * wave, 56, 7]);
  for (const side of [-1, 1]) {
    const x = side * (62 + 2 * wave), y = -8 - 5 * wave * side;
    add("goo", [side * 34, 12, 10], [side * 54, 8, 7.5], [x, y, 7]);
    for (const [a, b] of [[-7, 13], [4, 14], [12, 7]]) add("goo", [x, y, 4], [x + side * a, y - b, 3]);
  }
  oval("goo", -24, 10, 24, 22);
  oval("goo", 24, 10, 24, 22);
  oval("goo", 0, -14, 35, 33);
  oval("goo", 0, 14, 36, 26);
  add("shine", [-22, -32, 2.4], [-13, -39, 2.8]);
  oval("dark", 0, 13 + 4 * gape, 23 + 3 * gape, 5 + 17 * gape);
  if (gape > 0.25) {
    oval("tongue", 0, 19 + 11 * gape, 13, 7 * gape);
    for (const [x, y] of [[-12, 9 - 11 * gape], [-4, 8.3 - 12.8 * gape], [4, 8.3 - 12.8 * gape], [12, 9 - 11 * gape]])
      shapes.push({ color: "tooth", corners: [[x - 3.4, y], [x + 3.4, y], [x, y + 7 * gape]] });
  }
  const lift = 5 * Math.max(0, gape - 0.3);
  for (const side of [-1, 1]) {
    oval("dark", side * 12, -24 - lift, 10.5, 11.5);
    oval("tooth", side * 12, -24 - lift, 8.8, 9.8);
    oval("dark", side * 10, -22 - lift, 3.4, 4.2);
    add("dark", [side * 21, -40 - lift, 1.6], [side * 7, -36 - lift, 2.2]);
  }
  return shapes;
}

// The shapes of what has hit, around the middle.
function splatShapes(w, h, t) {
  const grown = slimePart(t, SPLATS);
  if (grown <= 0) return [];
  const next = randoms(7), far = Math.hypot(w, h) / 2 * 1.25 * grown ** 0.7, shapes = [{ at: [0, 0, far * 0.85, far * 0.85] }];
  for (let n = 0; n < 17; n++) {
    const a = Math.PI * 2 * (n + 0.6 * (next() - 0.5)) / 17, long = far * (0.95 + 0.4 * next()), thick = far * (0.07 + 0.06 * next());
    const cos = Math.cos(a), sin = Math.sin(a);
    shapes.push({ joints: [[cos * far * 0.7, sin * far * 0.7, thick * 1.5], [cos * long, sin * long, thick]] },
      { at: [cos * long * 1.2, sin * long * 1.2, thick * 0.6, thick * 0.6] });
  }
  return shapes;
}

// What's still covered, and how far down it has run.
function oozeShapes(w, h, t) {
  const run = slimePart(t, OOZES) ** 1.5, next = randoms(21), top = h * (-0.16 + 1.36 * run), corners = [];
  for (let n = 0; n <= 72; n++) corners.push([w * n / 72, top + h * 0.035 * Math.sin(n * 0.367 + 1) + h * 0.025 * Math.sin(n * 0.9)]);
  corners.push([w, h * 1.3 + top], [0, h * 1.3 + top]);
  const shapes = [{ corners }], gap = Math.min(w, h * 1.6) * 0.085;
  for (let n = 0; n <= w / gap; n++) {          // what's slower runs in streaks above it
    const x = (n + 0.2 + 0.6 * next()) * gap, lag = next(), thick = gap * (0.14 + 0.2 * next());
    const long = h * (0.08 + 0.62 * lag ** 1.5) * Math.sin(Math.PI * Math.min(1, run * 1.02) ** 0.8);
    if (long > 1) shapes.push({ joints: [[x, top + h * 0.08, thick * 1.5], [x, top - long * 0.5, thick * 0.7], [x, top - long, thick]] });
  }
  return [shapes, top + h * 0.16];
}

// Slime, with a dark edge and light along the upper left of it.
function drawGoo(g, shapes, w, h, rim) {
  const paths = shapes.map((shape) => ({ shape, path: outlineOf(shape, 0) }));
  const all = (grow, color) => {
    g.fillStyle = g.strokeStyle = color;
    g.lineWidth = grow * 2;
    for (const { shape, path } of paths) {
      if (shape.corners) { if (grow) g.stroke(path); g.fill(path); } else g.fill(grow ? outlineOf(shape, grow) : path);
    }
  };
  all(rim, GOO_EDGE);
  all(0, "#c2f27e");
  g.save();
  g.translate(rim * 0.8, rim * 1.1);            // the light is what this leaves uncovered
  const inside = new Path2D();
  for (const { path } of paths) inside.addPath(path);
  g.restore();
  g.save();
  g.clip(inside);
  g.translate(rim * 0.8, rim * 1.1);
  const fill = g.createLinearGradient(0, -h / 2, 0, h);
  fill.addColorStop(0, "#8fdd48");
  fill.addColorStop(1, "#4fa324");
  g.fillStyle = fill;
  for (const { path } of paths) g.fill(path);
  g.restore();
}

// Draw the moment t seconds into it. It's length seconds long.
function drawSlime(canvas, before, after, t, length) {
  const { g, w, h } = clearCanvas(canvas), none = "linear-gradient(transparent, transparent)", covered = t >= SPLATS[1];
  setMask(before, covered ? none : "");
  setMask(after, covered ? "" : none);
  const rim = Math.max(1.5, Math.min(w, h) * 0.011);
  g.lineJoin = "round";
  if (!covered) {
    const [x, y, size, tilt, gape] = easedBetween(HAUNTS, t), s = size * Math.min(h / 105, w / 130);
    const next = randoms(3);                    // what it drips on its way
    for (let n = 0; n < 26; n++) {
      const at = n * 0.08, age = t - at, a = next(), b = next();
      if (age <= 0 || age > 0.9) continue;
      const [dx, dy, dsize] = easedBetween(HAUNTS, at), r = Math.min(h, w) * dsize * (0.02 + 0.03 * b) * (1 - age / 0.9);
      g.fillStyle = "#76ce3c";
      g.beginPath();
      g.ellipse(dx * w + (a - 0.5) * 60 * s * dsize, dy * h + (age * age * 0.5 + 0.1 * b) * h, r, r * 1.35, 0, 0, 7);
      g.fill();
    }
    g.save();
    g.translate(x * w, y * h);
    g.rotate(tilt * Math.PI / 180);
    g.scale(s, s);
    const shapes = ghostShapes(t, gape), goo = shapes.filter(({ color }) => color === "goo");
    drawGoo(g, goo, 130, 60, 2);
    for (const shape of shapes) if (shape.color !== "goo") {
      g.fillStyle = GOO_COLORS[shape.color];
      g.fill(outlineOf(shape, 0));
    }
    g.restore();
    const splat = splatShapes(w, h, t);
    if (splat.length) {
      g.save();
      g.translate(w / 2, h / 2);
      drawGoo(g, splat, w, h, rim * 1.5);
      g.restore();
    }
    return;
  }
  const [ooze, run] = oozeShapes(w, h, t);
  drawGoo(g, ooze, w, h, rim);
  const next = randoms(5), size = Math.min(w, h);
  for (let n = 0; n < 14 * Math.max(w, h) / size; n++) {        // light on it, and bubbles
    const r = size * (0.02 + 0.05 * next()), x = w * next(), y = h * next() + run;
    g.fillStyle = "rgba(38, 92, 18, .35)";
    g.beginPath(); g.ellipse(x + r * 0.15, y + r * 0.2, r * 1.1, r * 0.75, -0.3, 0, 7); g.fill();
    g.fillStyle = "#86d842";
    g.beginPath(); g.ellipse(x, y, r, r * 0.66, -0.3, 0, 7); g.fill();
    g.fillStyle = "rgba(236, 255, 196, .9)";
    g.beginPath(); g.ellipse(x - r * 0.35, y - r * 0.24, r * 0.32, r * 0.15, -0.5, 0, 7); g.fill();
  }
}
