// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The breath transition: footsteps shake the old picture, each stamping a
// letter on it. A giant lizard comes up, its spines light up one by one, and
// its breath burns through to the new picture. The times, in seconds, and the
// shapes match those in screens/transitions.py. Needs katana.js, for its shapes.

const STOMPS = [0.1, 0.8, 1.5], STAMP_TIME = 0.14;      // the footsteps, each with a letter
const RISEN = [2.0, 2.6];                       // when it comes up
const CHARGED = [2.7, 3.6], GAPES = [3.45, 3.75];       // its spines light up, and its mouth opens
const SWEEPS = [3.95, 5.3], BREATHED = [3.8, 5.45];     // when the beam moves, and when there is one
const BURNS = [5.3, 5.95], SINKS = [5.5, 6.1];  // what's left burns, and it goes back down
const AIMS = [32, -55], LIZARD_PIVOT = [50, 43];
const BRUSHED = [
  [[[10, 24, 8], [78, 17, 9]], [[78, 17, 9], [70, 80, 6]], [[12, 86, 9], [78, 79, 6]], [[84, -6, 3], [92, 8, 6]], [[98, -11, 3], [106, 2, 6]]],
  [[[18, 8, 8], [42, 21, 4]], [[9, 37, 8], [33, 50, 4]], [[14, 89, 9], [54, 74, 8], [90, 28, 2]], [[66, 1, 3], [75, 14, 6]], [[81, -5, 3], [90, 8, 6]]],
  [[[22, 9, 8], [76, 5, 6]], [[8, 38, 8], [86, 33, 9]], [[86, 33, 9], [68, 68, 8], [26, 96, 2]]]];
const SPINES = [[-31, 106, 17, 200], [-23, 88, 22, 204], [-11, 69, 25, 208], [3, 53, 22, 212], [16, 39, 17, 216], [27, 29, 12, 222], [37, 22, 8, 230]];
const SPINE_SHAPE = [[-0.4, 0.65], [0.35, 0.5], [0.45, 0.28], [1, 0.12], [0.62, -0.1], [0.66, -0.34], [0.2, -0.5], [-0.4, -0.6]];
const LIZARD_COLORS = { hide: "#1a2228", spine: "#3e4e58", lit: "#8fe4ff" };

const through = (now, [from, to]) => clamp((now - from) / (to - from));
const breathAim = (now) => AIMS[0] + (AIMS[1] - AIMS[0]) * smooth(through(now, SWEEPS));

function lizardShapes(now) {
  const gape = smooth(through(now, GAPES)) * (1 - smooth(through(now, [BREATHED[1], BREATHED[1] + 0.3])));
  const turn = breathAim(now) * Math.PI / 180 * smooth(through(now, GAPES)) * (1 - smooth(through(now, BURNS)));
  const cos = Math.cos(turn), sin = Math.sin(turn), [px, py] = LIZARD_PIVOT;
  const at = (x, y, ...more) => [px + (x - px) * cos - (y - py) * sin, py + (x - px) * sin + (y - py) * cos, ...more];
  const shapes = SPINES.map(([x, y, long, way], n) => {
    const nx = Math.cos(way * Math.PI / 180), ny = Math.sin(way * Math.PI / 180);
    const lit = now >= CHARGED[0] + (CHARGED[1] - CHARGED[0]) * n / (SPINES.length - 1) && now < SINKS[0];
    return { color: lit ? "lit" : "spine", corners: SPINE_SHAPE.map(([a, b]) => [x + long * (a * nx - b * ny), y + long * (a * ny + b * nx)]) };
  });
  const hide = (...joints) => shapes.push({ color: "hide", joints });
  hide([8, 132, 46], [18, 88, 35], [34, 56, 23], [48, 38, 15]);
  hide(at(50, 32, 14), at(66, 32, 9.5), at(79, 35, 5.5));
  hide(at(54, 24, 6), at(65, 25, 4));
  hide(at(50, 46, 11), at(64, 49 + 6 * gape, 5), at(75 - 3 * gape, 50 + 10 * gape, 3));
  hide([44, 84, 10], [66, 92, 7], [76, 84, 4.5]);
  hide([76, 84, 3], [84, 80, 1.5]);
  hide([76, 86, 3], [85, 87, 1.5]);
  if (gape > 0.1) shapes.push({ color: "lit", corners: [at(58, 42), at(80, 41), at(74 - 3 * gape, 46 + 9 * gape), at(62, 45 + 5 * gape)] });
  shapes.push({ color: "lit", at: [...at(65, 29), 2.4, 2] });
  return shapes;
}

// The part of the view between two angles, as corners.
function breathWedge(x, y, far, low, high) {
  const steps = Math.max(1, Math.ceil((high - low) / 30)), corners = [[x, y]];
  for (let n = 0; n <= steps; n++) {
    const a = (low + (high - low) * n / steps) * Math.PI / 180;
    corners.push([x + far * Math.cos(a), y + far * Math.sin(a)]);
  }
  return corners;
}

// The size of the letters and the middle of each, beside or above a picture.
function breathRow(w, h) {
  if (w > h * 2.6) return [h * 0.66, [0, 1, 2].map((n) => [w - h * (0.47 + 0.79 * (2 - n)), h / 2])];
  if (w > h) return [h * 0.25, [0, 1, 2].map((n) => [w / 2 + h * 0.42, h * (0.5 + 0.28 * (n - 1))])];
  return [w * 0.25, [0, 1, 2].map((n) => [w * (0.5 + 0.3 * (n - 1)), h * 0.27])];
}

// Draw the moment t seconds into it. It's length seconds long.
function drawBreath(canvas, before, after, t, length) {
  const { g, w, h } = clearCanvas(canvas), none = "linear-gradient(transparent, transparent)";
  const s = Math.min(h / 105, w / 170), x0 = 36 * s + 0.06 * w, y0 = h - 104 * s;
  const x = x0 + LIZARD_PIVOT[0] * s, y = y0 + LIZARD_PIVOT[1] * s, far = 2 * (w + h);
  const step = t - Math.max(-9, ...STOMPS.filter((at) => t >= at));
  const shake = step < 0.5 ? 0.07 * h * Math.exp(-step * 8) * Math.cos(step * 26) : 0;
  before.style.transform = shake ? `translateY(${shake}px)` : "";

  const more = smooth(through(t, BURNS)), top = breathAim(t);
  const low = top + (-180 - top) * more, high = AIMS[0] + (180 - AIMS[0]) * more;
  const burning = t >= SWEEPS[0], burnt = burning && high - low >= 359.9;
  setMask(before, burnt ? none : "");
  setMask(after, burning ? "" : none);
  const clip = (corners) => `polygon(${corners.map(([a, b]) => `${a.toFixed(1)}px ${b.toFixed(1)}px`).join(",")})`;
  const wedge = burning && !burnt && breathWedge(x, y, far, low, high);
  const rest = wedge && breathWedge(x, y, far, high, low + 360);
  if (wedge) {
    after.style.clipPath = clip(wedge);
    before.style.clipPath = clip(rest);
  }

  if (!burnt) {
    g.save();
    if (rest) {                         // the letters burn with the picture
      g.beginPath();
      rest.forEach(([a, b]) => g.lineTo(a, b));
      g.clip();
    }
    const [large, places] = breathRow(w, h), letter = large / 90;
    STOMPS.forEach((at, n) => {
      if (t < at) return;
      const landed = clamp((t - at) / STAMP_TIME), now = letter * (1 + 0.8 * (1 - landed) ** 2);
      g.save();
      g.globalAlpha = 0.3 + 0.7 * landed;
      g.translate(places[n][0] - 52 * now, places[n][1] - 43 * now + shake);
      g.scale(now, now);
      for (const [grow, color] of [[3.5, "#120304"], [0, "#c41820"]]) {
        g.fillStyle = color;
        for (const joints of BRUSHED[n]) g.fill(outlineOf({ joints }, grow));
      }
      g.restore();
    });
    g.restore();
  }

  g.lineCap = "round";
  const line = (ax, ay, bx, by, wide, color) => {
    g.lineWidth = wide;
    g.strokeStyle = color;
    g.beginPath(); g.moveTo(ax, ay); g.lineTo(bx, by); g.stroke();
  };
  if (wedge) {
    const cooling = g.createRadialGradient(x, y, 0, x, y, Math.hypot(w, h));    // what it has just burnt glows
    cooling.addColorStop(0, `rgba(120, 220, 255, ${0.5 * (1 - more)})`);
    cooling.addColorStop(1, `rgba(40, 110, 230, ${0.22 * (1 - more)})`);
    g.fillStyle = cooling;
    g.beginPath(); wedge.forEach(([a, b]) => g.lineTo(a, b)); g.fill();
    for (const [a, b] of [wedge[1], wedge[wedge.length - 1]])
      for (const [wide, color] of [[7, "rgba(40, 120, 230, .35)"], [3.5, "rgba(80, 190, 255, .7)"], [1.2, "#fff"]]) line(x, y, a, b, wide * s, color);
  }
  if (t >= BREATHED[0] && t < BREATHED[1]) {
    const turn = top * Math.PI / 180, cos = Math.cos(turn), sin = Math.sin(turn);
    const open = Math.min(clamp((t - BREATHED[0]) / 0.15), clamp((BREATHED[1] - t) / 0.15));
    const thick = (7.5 + 0.6 * Math.sin(t * 40)) * open * s, ax = x + 29 * s * cos, ay = y + 29 * s * sin;
    for (const [part, color] of [[2.2, "rgba(30, 100, 230, .25)"], [1.6, "rgba(40, 130, 240, .5)"], [1, "#50beff"], [0.5, "#fff"]]) {
      g.fillStyle = color;
      g.fill(outlineOf({ joints: [[ax, ay, thick * part], [x + far * cos, y + far * sin, thick * part * 1.5]] }, 0));
    }
  }

  const sunk = 125 * (1 - smooth(through(t, RISEN)) + smooth(through(t, SINKS)));
  if (sunk >= 125) return;
  g.save();
  g.translate(x0, y0 + sunk * s);
  g.scale(s, s);
  const shapes = lizardShapes(t).map((shape) => ({ shape, path: outlineOf(shape, 0) }));
  g.lineJoin = "round";
  g.strokeStyle = g.fillStyle = t >= CHARGED[1] && t < SINKS[0] ? "#4fa9d6" : "#70a0b0";
  for (const { shape, path } of shapes) {       // an edge around all of it
    if (shape.corners) { g.lineWidth = 2.6; g.stroke(path); }
    else g.fill(outlineOf(shape, 1.3));
  }
  for (const { shape, path } of shapes) {
    g.fillStyle = LIZARD_COLORS[shape.color];
    g.fill(path);
  }
  g.restore();
}
