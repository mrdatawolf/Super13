// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The gust transition: grass sways in a breeze, and someone small floats in
// under an umbrella. The wind turns it inside out, then blows them, a lot of
// leaves and the old picture away. The times, in seconds, and the shapes match
// those in screens/transitions.py. Needs katana.js, for its shapes.

const GRASS = [0, 0.7, 4.6, 5.2];       // it grows, is up, sinks, and is gone
const GUST = [3, 4.4], FLIPS = [2.5, 2.7];      // the wind takes the picture; the umbrella turns inside out
// When, where the hand on the umbrella is, as parts of the width and height, and its tilt in degrees.
const FLOATS = [[0.3, -0.2, 0.3, 14], [1.4, 0.3, 0.56, -8], [2.4, 0.47, 0.44, 6], [2.5, 0.47, 0.44, 6], [2.75, 0.46, 0.5, -16],
                [3, 0.48, 0.48, 10], [3.7, 1.3, 0, 60], [5.4, 1.3, 0, 60]];
const WIND_LINES = [[2.45, 0.2, 1], [2.65, 0.66, 0], [2.85, 0.4, 1], [3.1, 0.8, 1], [3.3, 0.14, 0], [3.5, 0.55, 1]];
const FLOATER_COLORS = { stick: "#5c3e2c", canopy: "#de3e34", rib: "#a02222", skin: "#f6cca8", boot: "#783628", dress: "#face4a", hair: "#4e3024" };
const LEAF_COLORS = ["#7eba48", "#56983c", "#bace58"];
const BLADE_COLORS = [["#4a943e", "#9fd06a"], ["#62ac48", "#b9df7c"], ["#367a3a", "#7dbb58"]];

const gustPart = (now, from, to) => clamp((now - from) / (to - from));
const gustWind = (now) => 0.15 + 0.85 * smooth((now - 2.3) / 0.5) * (1 - smooth((now - 4.2) / 0.7));

function floaterShapes(now) {
  const flip = smooth(gustPart(now, ...FLIPS)), swing = 5 * Math.sin(now * 3.1) - 9 * gustWind(now), shapes = [];
  const canopy = (x, y, ...more) => [x * (1 - 0.15 * flip), -40 + (y + 40) * (1 - 2 * flip), ...more];     // inside out, it's upside down
  const add = (color, ...joints) => shapes.push({ color, joints }), oval = (color, ...at) => shapes.push({ color, at });
  const corners = [];
  for (let n = 0; n <= 24; n++) corners.push(canopy(36 * Math.cos(Math.PI * n / 24), -28 - 26 * Math.sin(Math.PI * n / 24)));
  for (let n = 1; n < 24; n++) corners.push(canopy(-36 + 3 * n, -28 - 4 * Math.sin(Math.PI * (n % 6) / 6)));
  add("stick", [0, -58, 1.3], [0, 5, 1.3]);
  shapes.push({ color: "canopy", corners });
  for (const x of [-12, 12]) add("rib", canopy(0, -53, 0.7), canopy(x * 0.75, -44, 0.7), canopy(x, -31, 0.7));
  add("skin", [-5 + swing * 0.2, 48, 2.8], [-9 + swing, 62, 2.6]);
  add("skin", [2 + swing * 0.2, 48, 2.8], [1 + swing * 1.3, 61, 2.6]);
  add("boot", [-9 + swing, 62, 3.2], [-6 + swing, 64, 2.8]);
  add("boot", [1 + swing * 1.3, 61, 3.2], [4 + swing * 1.3, 63, 2.8]);
  shapes.push({ color: "dress", corners: [[-7, 24], [2, 24], [12 + swing * 0.5, 50], [-16 + swing * 0.5, 50]] });
  oval("hair", -3, 13, 10.5, 10.5);
  add("hair", [-11, 15, 4], [-17 - swing * 0.6, 23, 2]);
  oval("skin", -0.5, 15, 7.5, 7.5);
  add("hair", [-7, 8, 3.5], [4, 7, 3]);
  oval("hair", 1, 15, 1.2, 1.7);
  oval("hair", 5, 15, 1.2, 1.7);
  add("skin", [4, 28, 2.6], [8, 14, 2.4], [1, 1, 2.8]);
  return shapes;
}

function drawLeaves(g, w, h, t) {
  const next = randoms(13), small = Math.max(3, Math.min(w, h) * 0.026), front = gustPart(t, ...GUST);
  for (let n = 0; n < 60; n++) {
    const at = next(), long = 0.8 + 0.7 * next(), phase = next() * 6, turn = 3 + 4 * next();
    let high = next(), part, x;
    if (n < 41) {                       // on the breeze, or in the gust
      part = n < 9 ? (t - 0.1 - at * 1.6) / 2.4 : (t - 2.5 - at * 1.5) / 0.9;
      x = w * (-0.1 + 1.2 * part);
    } else {                            // along the front
      part = front;
      x = w * (-0.15 + 1.3 * part + 0.14 * (at - 0.5));
      high = (n - 41) / 18;
    }
    if (part <= 0 || part >= 1) continue;
    const size = small * long;
    g.save();
    g.translate(x, h * (high + 0.09 * Math.sin(phase + part * 7)));
    g.rotate(phase + t * turn);
    g.scale(size, size * (0.35 + 0.65 * Math.abs(Math.cos(phase + t * turn * 0.7))));
    g.fillStyle = LEAF_COLORS[n % 3];
    g.beginPath();
    g.moveTo(-1, 0);
    g.quadraticCurveTo(0, -1.05, 1, 0);
    g.quadraticCurveTo(0, 1.05, -1, 0);
    g.fill();
    g.strokeStyle = "rgba(30, 70, 30, .5)";
    g.lineWidth = 0.1;
    g.beginPath(); g.moveTo(-1.3, 0); g.lineTo(0.7, 0); g.stroke();
    g.restore();
  }
}

function drawWindLines(g, w, h, t) {
  const size = Math.min(w, h) * 0.1;
  g.lineCap = g.lineJoin = "round";
  g.strokeStyle = "#e2f2fa";
  g.lineWidth = Math.max(2, Math.min(w, h) * 0.011);
  WIND_LINES.forEach(([at, high, curl], n) => {
    const part = (t - at) / 0.95;
    if (part <= 0 || part >= 1) return;
    g.globalAlpha = 0.85 * Math.min(1, (1 - part) * 5);
    g.beginPath();
    for (let k = 0; k <= 60; k++) {
      const u = part * 1.45 - 0.45 + 0.45 * k / 60;
      if (u < 0 || u > 1) continue;
      let x = w * 1.05 * Math.min(u, 0.75) / 0.75 * (curl ? 0.8 : 1.05), y = h * (high + 0.03 * Math.sin(u * 9 + n));
      if (u > 0.75 && curl) {
        const a = (u - 0.75) / 0.25 * 5, r = size * (1 - a / 7);
        x += r * Math.sin(a);
        y += r * Math.cos(a) - size + size * a / 7 * 0.3;
      }
      g.lineTo(x, y);
    }
    g.stroke();
  });
  g.globalAlpha = 1;
}

function drawGrass(g, w, h, t) {
  const up = smooth(gustPart(t, GRASS[0], GRASS[1])) * (1 - smooth(gustPart(t, GRASS[2], GRASS[3])));
  if (up <= 0) return;
  const next = randoms(4), tall = Math.min(h * (w > 2.6 * h ? 0.13 : 0.2), w * 0.22), wind = gustWind(t), gap = tall * 0.13;
  const foot = h + tall * (1 - up) * 1.1;
  const fills = BLADE_COLORS.map(([low, high]) => {
    const fill = g.createLinearGradient(0, foot, 0, foot - tall);
    fill.addColorStop(0, low);
    fill.addColorStop(1, high);
    return fill;
  });
  for (let n = 0; n < w / gap + 3; n++) {
    const x = (n - 1 + 0.8 * (next() - 0.5)) * gap, high = tall * (0.5 + 0.5 * next());
    const lean = high * (0.9 * wind + 0.22 * Math.sin(t * (2 + 6 * wind) - x / w * 7 + next())), tip = high * (1 - 0.25 * wind);
    g.fillStyle = fills[n % 3];
    g.beginPath();
    g.moveTo(x - gap * 0.5, foot);
    g.quadraticCurveTo(x - gap * 0.3 + lean * 0.2, foot - tip * 0.6, x + lean, foot - tip);
    g.quadraticCurveTo(x + gap * 0.5 + lean * 0.3, foot - tip * 0.55, x + gap * 0.5, foot);
    g.fill();
  }
}

// Draw the moment t seconds into it. It's length seconds long.
function drawGust(canvas, before, after, t, length) {
  const { g, w, h } = clearCanvas(canvas), none = "linear-gradient(transparent, transparent)";
  const taken = gustPart(t, ...GUST), blowing = t >= GUST[0];
  setMask(before, taken >= 1 ? none : "");
  setMask(after, blowing ? "" : none);
  if (blowing && taken < 1) {
    const front = [];
    for (let n = 0; n <= 24; n++) front.push([w * (-0.15 + 1.3 * taken + 0.05 * Math.sin(n * 0.4 + t * 7)), h * n / 24]);
    const clip = (side, by) => `polygon(${[...front, [side, h], [side, 0]].map(([x, y]) => `${(x - by).toFixed(1)}px ${y.toFixed(1)}px`).join(",")})`;
    const pushed = w * 0.2 * taken ** 2;        // the clip moves along with the picture
    before.style.transform = `translateX(${pushed}px)`;
    before.style.clipPath = clip(w * 2, pushed);
    after.style.clipPath = clip(-w, 0);
  }
  drawWindLines(g, w, h, t);
  drawGrass(g, w, h, t);
  drawLeaves(g, w, h, t);

  const [x, y, tilt] = easedBetween(FLOATS, t), s = Math.min(h * (w > 2.6 * h ? 0.8 : 0.5), w * 0.5) / 118;
  if (x <= -0.2 || x >= 1.25) return;
  g.save();
  g.translate(x * w, y * h);
  g.rotate(tilt * Math.PI / 180);
  g.scale(s, s);
  const shapes = floaterShapes(t);
  g.lineJoin = "round";
  g.fillStyle = g.strokeStyle = "#2c1a18";
  g.lineWidth = 2;
  for (const shape of shapes) {         // a thin line around all of it
    if (shape.corners) g.stroke(outlineOf(shape, 0));
    else g.fill(outlineOf(shape, 1));
  }
  for (const shape of shapes) {
    g.fillStyle = FLOATER_COLORS[shape.color];
    g.fill(outlineOf(shape, 0));
  }
  g.restore();
}
