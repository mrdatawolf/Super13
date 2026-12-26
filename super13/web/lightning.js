// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The lightning transition: bolts strike the old picture, then a large one
// from the side brings a flash that leaves the new one. Flashing faster than
// three times a second can cause seizures, so the strikes are half a second
// apart, and only the last one lights the whole screen.

const STRIKES = [[0.04, 0.24], [0.25, 0.76], [0.46, 0.47]];     // when, and where along the picture
const CROSSING = [0.67, 0.72];      // when the large bolt sets off and arrives
const FADE = 0.4;                   // seconds a bolt takes to fade

let storm = null;                   // the bolts, for the pictures being changed

// A jagged line from a to b, and the branches that leave it.
function bolt(next, a, b, wide, branches) {
  let points = [a, b];
  for (let sway = Math.hypot(b[0] - a[0], b[1] - a[1]) * 0.17; points.length < 100; sway *= 0.54) {
    const finer = [points[0]];
    for (let i = 1; i < points.length; i++) {
      const [p, q] = [points[i - 1], points[i]], long = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1;
      const off = (next() - 0.5) * 2 * sway, at = 0.35 + next() * 0.3;
      finer.push([p[0] + (q[0] - p[0]) * at - (q[1] - p[1]) / long * off,
                  p[1] + (q[1] - p[1]) * at + (q[0] - p[0]) / long * off], q);
    }
    points = finer;
  }
  const limbs = [];
  for (let i = 0; i < branches; i++) {
    const from = Math.floor((0.12 + 0.72 * (i + next()) / branches) * points.length), p = points[from];
    const turn = (0.35 + next() * 0.5) * (next() < 0.5 ? -1 : 1), much = 0.18 + next() * 0.24;
    const x = (b[0] - a[0]) * much, y = (b[1] - a[1]) * much;
    const end = [p[0] + x * Math.cos(turn) - y * Math.sin(turn), p[1] + x * Math.sin(turn) + y * Math.cos(turn)];
    limbs.push({ from: from / points.length, ...bolt(next, p, end, wide * 0.45, branches > 4 ? 2 : 0) });
  }
  return { points, wide, limbs };
}

function sparks(next, x, y, size, many) {
  return Array.from({ length: many }, () => {
    const way = next() * Math.PI * 2, speed = (0.25 + next() * 0.9) * size;
    return { x, y, dx: Math.cos(way) * speed, dy: Math.sin(way) * speed - size * 0.35,
             life: 0.25 + next() * 0.4, wide: 0.6 + next() };
  });
}

function gather(before, after, w, h, dpr) {
  const next = randoms(before.firstChild.offsetWidth + 77), unit = Math.min(w, h) / 360;
  const area = (card) => {
    const r = card.firstChild.getBoundingClientRect();
    return { x: r.x * dpr, y: r.y * dpr, w: r.width * dpr, h: r.height * dpr };
  };
  const old = area(before), fresh = area(after), size = Math.min(w, h);
  const strikes = STRIKES.map(([at, along]) => {
    const x = old.x + old.w * along, y = old.y + old.h * (0.42 + next() * 0.16);
    return { at, x, y, sparks: sparks(next, x, y, size, 26),
             ...bolt(next, [x + (next() - 0.5) * w * 0.3, -10 * unit], [x, y], 2.6 * unit, 4) };
  });
  const side = bolt(next, [-20 * unit, h * 0.24], [w + 20 * unit, h * 0.7], 6 * unit, 9);
  return { before, w, h, unit, size, fresh, strikes, side,
           sparks: sparks(next, w / 2, h / 2, size * 1.7, 60) };
}

function trace(g, points, upTo) {
  const whole = Math.min(points.length, Math.max(1, Math.ceil(points.length * upTo)));
  g.beginPath();
  for (let i = 0; i < whole; i++) g.lineTo(points[i][0], points[i][1]);
}

// grown: how much of its length has appeared. power: 1 at its brightest.
function drawBolt(g, b, grown, power) {
  if (grown <= 0 || power <= 0.01) return;
  for (const [wide, color, alpha] of [[15, "70, 110, 255", 0.07], [8, "90, 135, 255", 0.13],
                                      [4, "130, 170, 255", 0.3], [1.9, "190, 212, 255", 0.75], [0.9, "255, 255, 255", 1]]) {
    trace(g, b.points, grown);
    g.lineWidth = Math.max(1, b.wide * wide * (0.5 + power / 2));
    g.strokeStyle = `rgba(${color}, ${alpha * Math.min(1, power * 1.3)})`;
    g.stroke();
  }
  for (const limb of b.limbs) drawBolt(g, limb, clamp((grown - limb.from) * 2.5), power * 0.8);
}

function drawSparks(g, list, age, unit) {
  for (const s of list) {
    const left = 1 - age / s.life;
    if (left <= 0) continue;
    const fall = 500 * unit * age * age, slow = age * (1 - age * 0.5);
    const x = s.x + s.dx * slow, y = s.y + s.dy * slow + fall, back = 0.03;
    g.strokeStyle = `rgba(255, ${Math.round(170 + 85 * left)}, ${Math.round(90 + 165 * left)}, ${left})`;
    g.lineWidth = s.wide * 1.6 * unit;
    g.beginPath();
    g.moveTo(x, y);
    g.lineTo(x - s.dx * back, y - (s.dy + 1000 * unit * age) * back);
    g.stroke();
  }
}

// Light on everything around a point.
function light(g, x, y, r, power) {
  const s = g.createRadialGradient(x, y, 0, x, y, r);
  s.addColorStop(0, `rgba(235, 242, 255, ${0.85 * power})`);
  s.addColorStop(0.18, `rgba(150, 185, 255, ${0.42 * power})`);
  s.addColorStop(1, "rgba(70, 110, 255, 0)");
  g.fillStyle = s;
  g.fillRect(x - r, y - r, r * 2, r * 2);
}

// Small sparks that jump about over an area while it's still charged.
function crackle(g, area, t, power, unit) {
  const next = randoms(Math.floor(t * 14) * 7919 + 5);
  for (let i = 0; i < 7; i++) {
    const x = area.x + area.w * next(), y = area.y + area.h * (0.2 + next() * 0.6), way = next() * Math.PI * 2;
    const long = (22 + next() * 46) * unit;
    drawBolt(g, bolt(next, [x, y], [x + Math.cos(way) * long, y + Math.sin(way) * long], 0.8 * unit, 0),
             1, power * (0.4 + next() * 0.6));
  }
}

// Draw the moment t seconds into the storm, which is length seconds long.
function drawLightning(canvas, before, after, t, length) {
  const { g, w, h, dpr } = clearCanvas(canvas);
  if (!storm || storm.before !== before || storm.w !== w || storm.h !== h)
    storm = gather(before, after, w, h, dpr);
  const { unit, size, strikes, side, fresh } = storm;
  const leaves = CROSSING[0] * length, lands = CROSSING[1] * length, changed = t >= lands;
  show(before, !changed);
  show(after, changed);
  g.lineJoin = g.lineCap = "round";
  g.globalCompositeOperation = "lighter";

  let jolt = 0;
  for (const s of strikes) {
    const age = t - s.at * length;
    if (age < 0 || changed) continue;
    const power = Math.max(0, 1 - age / FADE) ** 1.5, hit = age - 0.05;
    drawBolt(g, s, age / 0.05, power);
    if (hit < 0) continue;
    light(g, s.x, s.y, size * 0.75, power);
    drawSparks(g, s.sparks, hit, unit);
    jolt += Math.sin(hit * 70) * Math.max(0, 1 - hit / 0.25) * 5;
  }
  if (!changed) before.style.transform = `translate(${jolt * 0.4}px, ${jolt}px)`;

  if (t >= leaves) {
    const after = t - lands, fading = Math.max(0, 1 - after / 0.5);
    if (changed) {
      const rest = length - lands;
      drawSparks(g, storm.sparks, after, unit);
      crackle(g, fresh, t, Math.max(0, 1 - after / rest) * 0.9, unit);
    }
    drawBolt(g, side, (t - leaves) / (lands - leaves), changed ? fading ** 1.5 : 1);
    // The flash, which hides the change.
    const flash = changed ? Math.max(0, 1 - after / 0.55) ** 2 : ((t - leaves) / (lands - leaves)) ** 3 * 0.6;
    g.globalCompositeOperation = "source-over";
    const white = clamp(flash * 1.6 - 0.6);     // blue as it fades
    g.fillStyle = `rgba(${70 + 165 * white}, ${115 + 126 * white}, 255, ${0.95 * flash})`;
    g.fillRect(0, 0, w, h);
  }
  g.globalCompositeOperation = "source-over";
}
