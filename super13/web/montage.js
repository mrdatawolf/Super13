// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The montage transition: a whole trip in four quick shots. A taxi, a plane, a
// drink and a passport slam in, then the stamp comes down on everything and
// leaves the new picture. The times, in seconds, and the shapes match those in
// screens/transitions.py. Needs katana.js, for its shapes.

const SHOTS = [0, 0.85, 1.7, 2.55], SHOT_TIME = 0.16;   // when each slams in, and how long that takes
const SHOT_FROM = [[1, 0], [0, 1], [0, -1], [-1, 0]];   // the side each comes from
const STAMPS = [3.35, 3.53, 3.85, 4.1];     // the stamp drops, has landed, lifts, and is gone
const TRIP_COLORS = {
  dark: "#1c1a1c", taxi: "#f4c430", lamp: "#ffeca0", glass: "#e2eeec", sky: "#5ca8ce", haze: "#468eb6", cloud: "#eef6f8",
  plane: "#faf8f0", wing: "#c43028", porthole: "#2c4a62", bar: "#ce703e", whiskey: "#96420e", page: "#e0dabe",
  photo: "#bac8be", line: "#969280", rim: "#e0dabe", stamp: "#4a2618", ink: "#b0181e" };
const FAR_OFF = 1000;

const joined = (color, ...joints) => ({ color, joints });
const rounded = (color, ...at) => ({ color, at });
const cornered = (color, ...corners) => ({ color, corners });

function taxiShot(age) {
  const x = 75 * (1 - smooth(age / 0.4)), y = 2.5 * Math.sin(age * 30) * Math.exp(-age * 6);
  const at = (color, ...corners) => cornered(color, ...corners.map(([a, b]) => [x + a, y + b]));
  const shapes = [cornered("dark", [-FAR_OFF, 36], [FAR_OFF, 36], [FAR_OFF, FAR_OFF], [-FAR_OFF, FAR_OFF])];
  if (x > 4) for (const [a, b] of [[60, -24], [95, -4], [70, 16]]) shapes.push(joined("dark", [x + 80, b, 1.6], [x + 80 + a * x / 75, b, 0.8]));
  shapes.push(at("dark", [-11, -34], [-11, -48], [17, -48], [17, -34]), at("lamp", [-7, -38], [-7, -44], [13, -44], [13, -38]),
    at("dark", [-72, 24], [-74, 2], [-67, -6], [-40, -10], [-27, -32], [-18, -37], [34, -37], [44, -32], [57, -8], [69, -3], [71, 24]),
    at("glass", [-32, -10], [-21, -30], [-4, -30], [-4, -10]), at("glass", [3, -10], [3, -30], [32, -30], [38, -26], [46, -10]),
    joined("glass", [x, y - 4, 1.1], [x, y + 19, 1.1]), joined("glass", [x + 7, y - 2, 1.3], [x + 14, y - 2, 1.3]),
    rounded("lamp", x - 68, y + 5, 4.5, 5));
  for (const wheel of [-44, 44])
    shapes.push(rounded("taxi", x + wheel, 23 + y, 17, 17), rounded("dark", x + wheel, 24, 14, 14), rounded("glass", x + wheel, 24, 5.5, 5.5));
  return ["taxi", shapes];
}

function planeShot(age) {
  const shapes = [];
  for (const [a, b, size] of [[-60, 30, 1], [75, -26, 0.8], [150, 26, 1.1], [-140, -22, 0.9]]) {
    const puffs = [[-17, 0, 11], [0, 5, 16], [18, 0, 12]].map(([p, q, r]) => [a - age * 45 * size + p * size, b - q * size, r * size, r * 0.75 * size]);
    for (const [p, q, r, s] of puffs) shapes.push(rounded("haze", p, q, r + 2.4, s + 2.4));
    for (const puff of puffs) shapes.push(rounded("cloud", ...puff));
  }
  const x = -22 + 46 * age, y = 12 - 24 * age, turn = -17 * Math.PI / 180, cos = Math.cos(turn), sin = Math.sin(turn);
  const at = ([a, b]) => [x + a * cos - b * sin, y + a * sin + b * cos];
  const turnedTo = (color, ...corners) => cornered(color, ...corners.map(at));
  shapes.push(turnedTo("wing", [14, -6], [-16, -32], [-28, -32], [-10, -6]), turnedTo("wing", [-62, 0], [-78, -33], [-62, -33], [-36, -7]),
    joined("plane", ...[[-66, -2, 4], [-38, 0, 10.5], [42, 0, 10.5], [62, 3, 5.5]].map(([a, b, r]) => [...at([a, b]), r])));
  for (let a = -30; a <= 40; a += 10) shapes.push(rounded("porthole", ...at([a, -3]), 2.5, 2.5));
  shapes.push(turnedTo("porthole", [50, -6], [59, -2], [58, 1], [49, -1]), turnedTo("wing", [20, 4], [-28, 40], [-43, 40], [-12, 4]));
  return ["sky", shapes];
}

function drinkShot(age) {
  const lands = 0.3, splash = age - lands;
  const y = splash > 0 ? -5 * Math.abs(Math.sin(splash * 16)) * Math.exp(-splash * 9) : -110 * (1 - (age / lands) ** 2);
  const level = -10 + 36 * smooth((age - 0.48) / 0.27);     // somebody's thirsty
  const side = (b) => 23 - (b + 32) * 0.09;                 // how far in the glass is at a height
  const at = (color, ...corners) => cornered(color, ...corners.map(([a, b]) => [a, b + y]));
  const shapes = [cornered("dark", [-FAR_OFF, 34], [FAR_OFF, 34], [FAR_OFF, FAR_OFF], [-FAR_OFF, FAR_OFF]),
    at("dark", [-29, -32], [-23, 35], [23, 35], [29, -32]), at("glass", [-23, -33], [-side(27), 27], [side(27), 27], [23, -33])];
  if (level < 25) shapes.push(at("whiskey", [-side(level), level], [-side(27), 27], [side(27), 27], [side(level), level]));
  const ice = Math.min(level, 11);
  shapes.push(at("dark", [-12, ice - 3], [4, ice - 6], [7, ice + 10], [-9, ice + 13]),
    at("glass", [-9.5, ice - 0.5], [2, ice - 3], [4.5, ice + 8], [-7, ice + 10.5]));
  if (splash > 0 && splash < 0.5) for (const [a, up, r] of [[-115, 150, 4], [-60, 215, 5], [40, 230, 4], [80, 180, 5.5], [140, 120, 3.5]])
    shapes.push(rounded("whiskey", a * splash + (a < 0 ? -9 : 9), -26 - up * splash + 420 * splash * splash, r, r * 1.2));
  return ["bar", shapes];
}

function passportShot(age) {
  const shapes = [cornered("dark", [-82, -34], [-34, -34], [-34, 32], [-82, 32]), cornered("photo", [-78, -30], [-38, -30], [-38, 28], [-78, 28]),
    rounded("dark", -58, -8, 11, 14), cornered("dark", [-76, 28], [-71, 13], [-58, 8], [-45, 13], [-40, 28])];
  for (const [a, b] of [[34, -30], [70, -15], [52, 0], [76, 15], [40, 30]]) shapes.push(joined("line", [-22, b, 1.7], [a, b, 1.7]));
  const drops = STAMPS[0] - SHOTS[3], landed = STAMPS[1] - SHOTS[3];
  // It grows until there's nothing else.
  const part = clamp((age - drops) / (landed - drops)) ** 2, size = 0.65 + 15.35 * part, x = 34 * (1 - part);
  let y = -62 + 90 * smooth((age - 0.1) / 0.3) - 12 * smooth((age - 0.55) / 0.2);
  y += (16 * 17 - y) * part;
  const at = (color, ...corners) => cornered(color, ...corners.map(([a, b]) => [x + a * size, y + b * size]));
  shapes.push(at("rim", [-51, -35], [51, -35], [57, 3], [-57, 3]), joined("rim", [x, y - 50 * size, 9 * size], [x, y - 28 * size, 12 * size]),
    rounded("rim", x, y - 62 * size, 19 * size, 16 * size), rounded("stamp", x, y - 62 * size, 16 * size, 13 * size),
    joined("stamp", [x, y - 52 * size, 6 * size], [x, y - 28 * size, 9 * size]), at("stamp", [-45, -32], [45, -32], [51, -6], [-51, -6]),
    at("ink", [-51, -6], [51, -6], [51, 0], [-51, 0]));
  return ["page", shapes];
}

const TRIP_SHOTS = [taxiShot, planeShot, drinkShot, passportShot];

// Draw the moment t seconds into it. It's length seconds long.
function drawMontage(canvas, before, after, t, length) {
  const { g, w, h } = clearCanvas(canvas), none = "linear-gradient(transparent, transparent)";
  const landed = t >= STAMPS[1];
  setMask(before, t < SHOT_TIME ? "" : none);
  setMask(after, landed ? "" : none);
  if (landed) {
    const edge = h * (1 - smooth((t - STAMPS[2]) / (STAMPS[3] - STAMPS[2])));
    if (edge <= 0) return;
    g.fillStyle = TRIP_COLORS.stamp;
    g.fillRect(0, 0, w, edge);
    g.fillStyle = TRIP_COLORS.ink;
    g.fillRect(0, edge - h * 0.025, w, h * 0.025);
    return;
  }
  const s = Math.min(h / 100, w / 170), now = SHOTS.filter((at) => t >= at).length - 1;
  for (const shot of t - SHOTS[now] < SHOT_TIME ? [now - 1, now] : [now]) {
    if (shot < 0) continue;
    const age = t - SHOTS[shot], off = clamp(1 - age / SHOT_TIME) ** 2, [back, shapes] = TRIP_SHOTS[shot](age);
    g.save();
    g.translate(SHOT_FROM[shot][0] * off * w, SHOT_FROM[shot][1] * off * h);
    if (off) {                          // an edge, to tell it from the one before
      const rim = Math.min(w, h) * 0.02;
      g.fillStyle = TRIP_COLORS.dark;
      g.fillRect(-rim, -rim, w + 2 * rim, h + 2 * rim);
    }
    g.beginPath(); g.rect(0, 0, w, h); g.clip();
    g.fillStyle = TRIP_COLORS[back];
    g.fillRect(0, 0, w, h);
    g.translate(w / 2, h / 2);
    g.scale(s, s);
    for (const shape of shapes) {
      g.fillStyle = TRIP_COLORS[shape.color];
      g.fill(outlineOf(shape, 0));
    }
    g.restore();
  }
}
