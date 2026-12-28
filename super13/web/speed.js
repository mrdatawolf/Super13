// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The speed transition: a car tears the old picture away as it arrives, races
// along with the air streaking past, then shoots off and leaves the new one
// behind it. The times match those in screens/transitions.py.

const COMES = [0.04, 0.3], GOES = [0.62, 0.86];    // when it arrives, and shoots off
const RAGGED = 0.4;                 // how far apart the rows of a torn edge are, in widths
const TORN_ROWS = 44;
const CAR = { image: new Image(), w: 1080, h: 410,
              // Its wheels, from its top left: [x, y, half the width, half the height].
              wheels: [[104, 264, 38, 60], [534, 314, 54, 76]] };
CAR.image.src = "/car.svg";

let road = null;                    // what's worked out once for each size

const partOf = (p, [from, to]) => clamp((p - from) / (to - from));

function carAt(p) {
  if (p < COMES[1]) return -1.15 * (1 - partOf(p, COMES)) ** 2.2;
  return -0.05 * smooth(partOf(p, [COMES[1], GOES[0]])) + 1.25 * partOf(p, GOES) ** 2.2;
}

function pave(before, w, h) {
  const next = randoms(2001), s = Math.min(w * 0.74 / CAR.w, h * 0.72 / CAR.h);
  const drawn = newCanvas(CAR.w * s, CAR.h * s), ready = CAR.image.complete && CAR.image.naturalWidth > 0;
  // Drawn once at the size it's needed: an SVG is slow to draw every frame.
  if (ready) drawn.getContext("2d").drawImage(CAR.image, 0, 0, drawn.width, drawn.height);
  return { before, w, h, s, drawn, ready,
           cleared: Array.from({ length: TORN_ROWS }, next), shown: Array.from({ length: TORN_ROWS }, next),
           air: Array.from({ length: 130 }, () => ({ x: next(), y: next(), near: next() ** 1.6, shown: next(), hue: next() })),
           smoke: Array.from({ length: 46 }, () => ({ born: next(), x: next(), up: next(), size: 0.5 + next() })) };
}

// The outline of what's right (or left) of a torn edge, in CSS pixels.
function tornShape(edges, right) {
  const high = innerHeight / TORN_ROWS, far = right ? innerWidth + 1 : -1, points = [`${far}px 0`];
  edges.forEach((e, i) => {
    const x = Math.max(-1, Math.min(innerWidth + 1, e * innerWidth)).toFixed(1);
    points.push(`${x}px ${(i * high).toFixed(1)}px`, `${x}px ${((i + 1) * high).toFixed(1)}px`);
  });
  return `polygon(${[...points, `${far}px ${innerHeight}px`].join(",")})`;
}

// A stroke that fades to nothing at its left end, or its right one.
function stroke(g, left, right, y, wide, color, alpha, fadeRight) {
  const fade = g.createLinearGradient(left, 0, right, 0);
  fade.addColorStop(fadeRight ? 1 : 0, `rgba(${color}, 0)`);
  fade.addColorStop(fadeRight ? 0 : 1, `rgba(${color}, ${alpha})`);
  g.fillStyle = fade;
  g.fillRect(left, y - wide / 2, right - left, wide);
}

function drawCar(g, x, y, tilt, t, pace) {
  const { s, drawn } = road;
  g.save();
  g.translate(x, y);
  g.rotate(tilt);
  g.translate(-drawn.width / 2, -drawn.height / 2);
  g.drawImage(drawn, 0, 0);
  for (const [cx, cy, rx, ry] of CAR.wheels) {      // turning too fast to see the spokes
    g.save();
    g.translate(cx * s, cy * s);
    g.scale(rx * s, ry * s);
    g.fillStyle = "#0a0e10";
    g.beginPath(); g.arc(0, 0, 0.86, 0, 7); g.fill();
    for (const [late, alpha] of [[0.3, 0.16], [0.2, 0.26], [0.1, 0.4], [0, 0.75]]) {
      g.strokeStyle = `rgba(226, 233, 238, ${alpha})`;
      g.lineWidth = 0.2;
      g.beginPath();
      for (let i = 0; i < 5; i++) {
        const way = t * pace - late + i * Math.PI * 0.4;
        g.moveTo(0, 0);
        g.lineTo(Math.cos(way) * 0.86, Math.sin(way) * 0.86);
      }
      g.stroke();
    }
    g.fillStyle = "#fff";
    g.beginPath(); g.arc(0, 0, 0.2, 0, 7); g.fill();
    g.restore();
  }
  g.restore();
}

// Draw the moment t seconds into it. It's length seconds long.
function drawSpeed(canvas, before, after, t, length) {
  const { g, w, h, dpr } = clearCanvas(canvas), p = clamp(t / length);
  if (!road || road.before !== before || road.w !== w || road.h !== h || (!road.ready && CAR.image.complete && CAR.image.naturalWidth))
    road = pave(before, w, h);
  const { s } = road, high = h / TORN_ROWS;
  const gone = partOf(p, [COMES[0], COMES[1] + 0.06]), there = partOf(p, GOES);
  const cleared = road.cleared.map((r) => -0.02 + (1.04 + RAGGED) * gone - RAGGED * r);
  const shown = road.shown.map((r) => -0.02 + (1.06 + RAGGED) * there ** 1.6 - RAGGED * r);
  before.style.clipPath = gone > 0 ? tornShape(cleared, true) : "";
  after.style.clipPath = there < 1 ? tornShape(shown, false) : "";

  // The air: thin and dim far away, long and bright close by.
  const strength = smooth(p / 0.2) * (1 - smooth((p - 0.82) / 0.16));
  for (const a of road.air) {
    if (a.shown >= strength) continue;
    const long = 0.12 + 0.42 * a.near, left = ((a.x - t * (1.1 + 1.9 * a.near)) % (1 + long) + 1 + long) % (1 + long) - long;
    const color = a.hue < 0.2 ? "110, 240, 90" : a.hue < 0.34 ? "106, 168, 255" : "220, 234, 246";
    stroke(g, left * w, (left + long) * w, a.y * h, (1 + 5 * a.near) * dpr * 0.8, color, 0.22 + 0.5 * a.near, true);
  }
  // Each torn row trails a streak.
  for (let i = 0; i < TORN_ROWS; i++) {
    const y = (i + 0.5) * high;
    if (gone > 0 && gone < 1) stroke(g, (cleared[i] - 0.2) * w, cleared[i] * w, y, high * 0.5, "220, 234, 246", 0.75, false);
    if (there > 0 && there < 1 && shown[i] > -0.02)
      stroke(g, (shown[i] - 0.05) * w, (shown[i] + 0.3) * w, y, high * 0.45, i % 4 ? "220, 234, 246" : "110, 240, 90", 0.7, true);
  }
  if (!road.ready) return;

  const at = carAt(p), moved = (at - carAt(Math.max(0, p - 0.012))) * w;     // how far since a moment ago
  const x = w / 2 + at * w, bounce = (Math.sin(t * 31) + Math.sin(t * 47)) * 1.6 * s * 1.5;
  const y = h * 0.53 + bounce, launch = partOf(p, [GOES[0] - 0.02, GOES[0] + 0.08]);
  const tilt = -0.035 * Math.sin(launch * Math.PI) + 0.02 * Math.sin(partOf(p, [COMES[1] - 0.08, COMES[1] + 0.05]) * Math.PI);
  const back = x - road.drawn.width / 2, tyres = y + road.drawn.height * 0.42;

  const since = (p - GOES[0]) * length;                 // smoke from the launch
  if (since > 0 && since < 1.1) {
    const from = w * (0.45 - 0.37 * Math.min(0.74, CAR.w * s / w) / 0.74);
    for (const c of road.smoke) {
      const age = (since - c.born * 0.3) / 0.75;
      if (age <= 0 || age >= 1) continue;
      const r = (24 + 110 * Math.sqrt(age)) * c.size * s;
      const cx = from + (c.x * 460 - 120 * age) * s, cy = h * 0.53 + road.drawn.height * 0.4 - c.up * 130 * age * s;
      const puff = g.createRadialGradient(cx, cy, 0, cx, cy, r);
      puff.addColorStop(0, `rgba(190, 202, 212, ${0.3 * (1 - age)})`);
      puff.addColorStop(1, "rgba(190, 202, 212, 0)");
      g.fillStyle = puff;
      g.fillRect(cx - r, cy - r, r * 2, r * 2);
    }
  }
  if (x - road.drawn.width / 2 > w * 1.2 || x + road.drawn.width / 2 < 0) return;
  // Color drawn out behind it.
  for (const [up, wide, color] of [[0.36, 26, "106, 168, 255"], [0.5, 34, "79, 224, 54"], [0.66, 30, "31, 174, 34"], [0.13, 9, "200, 214, 224"], [0.76, 12, "182, 255, 140"]]) {
    const long = (150 + 40 * Math.sin(t * 23 + up * 40)) * s + Math.abs(moved) * 2.5;
    stroke(g, back + 60 * s - long, back + 60 * s, y + (up - 0.5) * road.drawn.height, wide * s, color, 0.6, false);
  }
  const ghosts = Math.abs(moved) > 6 * dpr ? 4 : 0;
  for (let i = ghosts; i > 0; i--) {
    g.globalAlpha = 0.3 - 0.06 * i;
    g.drawImage(road.drawn, back - moved * i * 0.4, y - road.drawn.height / 2);
  }
  g.globalAlpha = 1;
  drawCar(g, x, y, tilt, t, 26);
  if (launch > 0 && launch < 1) {                       // the exhaust
    const flame = (90 + 60 * Math.sin(t * 90)) * s * Math.sin(launch * Math.PI), fy = tyres - 48 * s, fx = back + 42 * s;
    if (flame > 0) for (const [long, wide, color] of [[1, 17, "#2f7bff"], [0.72, 11, "#ffb02e"], [0.4, 6, "#fff4d0"]]) {
      g.fillStyle = color;
      g.beginPath(); g.moveTo(fx, fy - wide * s); g.quadraticCurveTo(fx - flame * long * 0.6, fy - wide * s, fx - flame * long * 1.6, fy);
      g.quadraticCurveTo(fx - flame * long * 0.6, fy + wide * s, fx, fy + wide * s); g.fill();
    }
  }
}
