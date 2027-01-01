// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The trunk transition: the lid of a car's trunk slams on the old picture. It
// opens, two people in suits look in at us from above, and it's slammed again
// with the new picture on it. The times, in seconds, and the people match
// those in screens/transitions.py. Needs katana.js, for its shapes.

const SLAMS = [0, 5], SLAM_TIME = 0.3;  // when the lid starts to come down
const OPENS = [1.3, 1.5, 1.8, 2.3];     // a crack of light, then it waits, and is open
// When, which way the left one looks (1 is right), the right one, and how far into a shrug they are.
const GLANCES = [[0, 0, 0, 0], [2.75, 0, 0, 0], [2.95, 1, 0, 0], [3.15, 1, -1, 0], [3.6, 1, -1, 0], [3.85, 0, 0, 0],
                 [4.05, 0, 0, 0], [4.3, 0, 0, 1], [4.6, 0, 0, 1], [4.8, 0, 0, 0], [6, 0, 0, 0]];
const SUIT_COLORS = { suit: ["#2a2529", "#0b090b"], skin: ["#e2a47a", "#b06f4c"], shirt: ["#fffaf0", "#d9cdb8"] };

// How much of the view the lid covers, from the top, from 0 to 1.
function trunkLid(now) {
  if (now < SLAMS[0] + SLAM_TIME) return Math.max(0, (now - SLAMS[0]) / SLAM_TIME) ** 2;
  if (now < OPENS[2]) return 1 - 0.08 * smooth((now - OPENS[0]) / (OPENS[1] - OPENS[0]));
  if (now < SLAMS[1]) return 0.92 * (1 - smooth((now - OPENS[2]) / (OPENS[3] - OPENS[2])));
  if (now < SLAMS[1] + SLAM_TIME) return ((now - SLAMS[1]) / SLAM_TIME) ** 2;
  const after = (now - SLAMS[1] - SLAM_TIME) / 0.3;     // it bounces once
  return after < 1 ? 1 - 0.07 * Math.sin(after * Math.PI) : 1;
}

// As trunk_people() in transitions.py.
function trunkPeople(now, apart) {
  const [left, right, shrug] = easedBetween(GLANCES, now), shapes = [];
  const add = (color, ...joints) => shapes.push({ color, joints }), oval = (color, ...at) => shapes.push({ color, at });
  for (const [side, look, lift] of [[-1, left, 0], [1, right, shrug]]) {
    const x = side * apart, y = -98 + 3 * Math.sin(now * 1.7 + side), f = x + look * 7, up = y - 7 * lift;
    if (side > 0) add("suit", [x, y - 2, 25], [x, y + 22, 24]);         // long hair
    for (const s of [-1, 1]) add("suit", [x, up + 54, 12], [x + s * 34, up + 68, 13], [x + s * 42, y + 150, 20]);
    add("suit", [x, up + 84, 30], [x, y + 150, 44]);
    add("skin", [x, y + 24, 9], [x, y + 40, 10]);
    add("shirt", [x, y + 50, 14], [x, y + 104, 2]);
    add("suit", [x, y + 50, 4], [x, y + 96, 5.5]);
    oval("suit", x - look * 2, y - 6, 23, 27);
    oval("skin", f, y + 3, 18.5, 25);
    add("suit", [x + look * 3 - 11, y - 21, 6], [x + look * 3 + 11, y - 21, 6]);
    if (side < 0) {                     // dark glasses
      add("suit", [f - 15, y - 3, 1.5], [f + 15, y - 3, 1.5]);
      for (const s of [-1, 1]) oval("suit", f + s * 8 + look * 2, y - 1, 7, 5.5);
      add("suit", [f - 5, y + 16, 1.4], [f + 6, y + 15, 1.4]);
    } else {                            // a moustache
      for (const s of [-1, 1]) oval("suit", f + s * 8 + look * 3, y - 2, 3, 3.5);
      add("suit", [f - 9, y + 15, 2], [f, y + 11, 3], [f + 9, y + 15, 2]);
    }
    if (lift > 0.05) for (const s of [-1, 1]) {
      const hx = x + s * (40 + 24 * lift), hy = y + 104 - 40 * lift;
      add("suit", [x + s * 38, up + 70, 13], [x + s * 50, y + 104, 11], [hx, hy, 9]);
      oval("skin", hx + s * 6, hy - 9, 8.5, 9);
    }
  }
  return shapes;
}

// What's seen from inside, below the lid.
function drawFromTrunk(g, now, w, h) {
  const s = Math.min(h / 140, w / 250), sky = g.createLinearGradient(0, 0, 0, h);
  sky.addColorStop(0, "#f09a3e");
  sky.addColorStop(1, "#ffe3a0");
  g.fillStyle = sky;
  g.fillRect(0, 0, w, h);
  g.save();
  g.translate(w / 2, h);
  g.scale(s, s);
  for (const shape of trunkPeople(now, Math.max(46, Math.min(78, 0.17 * w / s)))) {
    const ys = shape.at ? [shape.at[1] - shape.at[3], shape.at[1] + shape.at[3]]
      : [Math.min(...shape.joints.map((j) => j[1] - j[2])), Math.max(...shape.joints.map((j) => j[1] + j[2]))];
    const fill = g.createLinearGradient(0, ys[0], 0, ys[1]), [light, shade] = SUIT_COLORS[shape.color];
    fill.addColorStop(0, light);
    fill.addColorStop(1, shade);
    if (shape.color !== "suit") {
      g.fillStyle = "#0b090b";
      g.fill(outlineOf(shape, 1.2));
    }
    g.fillStyle = fill;
    g.fill(outlineOf(shape, 0));
  }
  g.restore();
  // The sides of the trunk.
  const rim = Math.min(w, h) * 0.045, inside = new Path2D();
  inside.rect(0, 0, w, h);
  inside.roundRect(rim, -h, w - 2 * rim, 2 * h - rim, Math.min(w, h) * 0.13);
  g.fillStyle = "#08070a";
  g.fill(inside, "evenodd");
}

// Draw the moment t seconds into it. It's length seconds long.
function drawTrunk(canvas, before, after, t, length) {
  const { g, w, h } = clearCanvas(canvas), none = "linear-gradient(transparent, transparent)";
  const lid = trunkLid(t), edge = h * lid, closing = t >= SLAMS[1];
  setMask(before, t < SLAM_TIME ? "" : none);
  setMask(after, closing ? "" : none);
  if (closing) after.style.transform = `translateY(${(lid - 1) * 100}%)`;
  if (t >= OPENS[0] && lid < 1) {
    g.save();
    g.beginPath(); g.rect(0, edge, w, h - edge); g.clip();
    drawFromTrunk(g, t, w, h);
    g.restore();
  } else if (t < SLAM_TIME) {
    g.fillStyle = "#000";
    g.fillRect(0, 0, w, edge);
  }
  if (edge > 0 && edge < h) {           // the edge of the lid
    g.fillStyle = "#3a3438";
    g.fillRect(0, edge - h * 0.012, w, h * 0.012);
  }
}
