// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The blossoms transition: cherry blossoms drift past on a breeze. It carries
// the old picture off as petals, and the new one appears behind it.

const BREEZE = 100;                 // the way it blows, in degrees as CSS has them
const EDGE = 22;                    // how soft the edge of the change is, in %
const LEAVING = [0.1, 0.62];        // when the old picture starts and finishes going
const COMING = [0.36, 0.9];         // and the new one appearing

let orchard = null;                 // the blossoms, for the picture being changed

// One petal, pointing up from the middle of the bottom edge. It has a notch at
// the tip, as cherry petals do.
function petalPath(g, x, y, long, wide) {
  g.beginPath();
  g.moveTo(x, y);
  g.bezierCurveTo(x - wide * 0.75, y - long * 0.3, x - wide * 0.62, y - long * 0.95, x - wide * 0.14, y - long);
  g.lineTo(x, y - long * 0.87);
  g.lineTo(x + wide * 0.14, y - long);
  g.bezierCurveTo(x + wide * 0.62, y - long * 0.95, x + wide * 0.75, y - long * 0.3, x, y);
}

function paintPetal(g, x, y, long, wide, tint) {
  const fill = g.createLinearGradient(x, y, x, y - long);
  fill.addColorStop(0, tint[0]);
  fill.addColorStop(0.45, tint[1]);
  fill.addColorStop(1, tint[2]);
  petalPath(g, x, y, long, wide);
  g.fillStyle = fill;
  g.fill();
  g.strokeStyle = "rgba(214, 92, 134, .28)";
  g.lineWidth = long / 70;
  for (const lean of [-0.2, 0, 0.2]) {
    g.beginPath();
    g.moveTo(x, y - long * 0.1);
    g.quadraticCurveTo(x + lean * wide * 0.6, y - long * 0.4, x + lean * wide, y - long * 0.74);
    g.stroke();
  }
}

const TINTS = [["#e8709c", "#ffc4d8", "#fff0f5"], ["#dd5c8c", "#ffaac8", "#ffdfea"], ["#f08fb2", "#ffdbe7", "#ffffff"]];

function petalSprite(tint, size) {
  const c = newCanvas(size, size);
  paintPetal(c.getContext("2d"), size / 2, size * 0.96, size * 0.92, size * 0.72, tint);
  return c;
}

function blossomSprite(tint, size) {
  const c = newCanvas(size, size), g = c.getContext("2d"), next = randoms(9);
  g.translate(size / 2, size / 2);
  for (let i = 0; i < 5; i++) {
    paintPetal(g, 0, 0, size * 0.48, size * 0.46, tint);
    g.rotate(Math.PI * 2 / 5);
  }
  for (let i = 0; i < 15; i++) {
    const way = i / 15 * Math.PI * 2, long = size * (0.12 + next() * 0.1);
    g.strokeStyle = "rgba(190, 50, 96, .75)";
    g.lineWidth = size / 110;
    g.beginPath();
    g.moveTo(0, 0);
    g.lineTo(Math.cos(way) * long, Math.sin(way) * long);
    g.stroke();
    g.fillStyle = "#ffd36b";
    g.beginPath();
    g.arc(Math.cos(way) * long, Math.sin(way) * long, size / 62, 0, 7);
    g.fill();
  }
  g.fillStyle = "#c93a6e";
  g.beginPath();
  g.arc(0, 0, size * 0.045, 0, 7);
  g.fill();
  return c;
}

// A soft copy of a sprite: many faint ones, spread over a small circle.
function outOfFocus(sprite) {
  const size = 160, c = newCanvas(size, size), g = c.getContext("2d"), copies = 48;
  for (let i = 0; i < copies; i++) {
    const far = Math.sqrt((i + 0.5) / copies) * size * 0.1, way = i * 2.39996;
    g.globalAlpha = 1 / (i + 1);          // so that all of them count the same
    g.globalCompositeOperation = "destination-out";
    g.fillRect(0, 0, size, size);
    g.globalCompositeOperation = "lighter";
    g.drawImage(sprite, size * 0.12 + Math.cos(way) * far, size * 0.12 + Math.sin(way) * far, size * 0.76, size * 0.76);
  }
  return c;
}

function plant(before, w, h, dpr) {
  const next = randoms(2003), unit = Math.min(w, h) / 360;
  const petals = TINTS.map((tint) => petalSprite(tint, 128)), blossoms = TINTS.map((tint) => blossomSprite(tint, 256));
  const blurred = [petals[0], petals[1], blossoms[2]].map(outOfFocus);      // those very near the eye

  // Each crosses the whole screen between its start and end, so none appear or
  // vanish in view.
  const falling = [];
  for (const [count, sprites, size, vary, takes, alpha] of
       [[20, petals, 13, 7, 0.62, 0.8], [9, petals, 26, 12, 0.52, 0.95], [9, blossoms, 48, 26, 0.56, 1], [4, blurred, 120, 50, 0.4, 0.5]])
    for (let i = 0; i < count; i++) {
      const long = takes * (0.85 + next() * 0.3);
      falling.push({ sprite: sprites[i % sprites.length], size: (size + next() * vary) * unit, long, alpha,
                     start: next() * (1 - long), x: ((i + next()) / count * 1.25 - 0.35) * w, drift: (0.2 + next() * 0.25) * w,
                     sway: (10 + next() * 26) * unit, swings: 1 + next() * 1.6, phase: next() * 6.3,
                     turn: next() * 6.3, spin: (next() - 0.5) * 5, tumble: 2.5 + next() * 4 });
    }
  falling.sort((a, b) => a.size - b.size);

  // Petals that the old picture breaks up into.
  const r = before.firstChild.getBoundingClientRect(), torn = [];
  const angle = BREEZE * Math.PI / 180, dx = Math.sin(angle), dy = -Math.cos(angle);
  const across = Math.abs(w * dx) + Math.abs(h * dy);
  for (let i = 0; i < 90; i++) {
    const x = (r.x + r.width * next()) * dpr, y = (r.y + r.height * (0.08 + next() * 0.84)) * dpr;
    torn.push({ sprite: petals[i % 3], x, y, size: (7 + next() * 9) * unit, at: ((x - w / 2) * dx + (y - h / 2) * dy) / across + 0.5,
                go: (0.35 + next() * 0.5) * w, rise: (next() - 0.62) * 0.7 * h, turn: next() * 6.3, spin: (next() - 0.5) * 9,
                tumble: 4 + next() * 6 });
  }
  return { before, w, h, falling, torn };
}

function drawPetal(g, sprite, x, y, size, turn, tumble, alpha) {
  const thin = Math.cos(tumble);
  g.save();
  g.translate(x, y);
  g.rotate(turn);
  g.scale(1, Math.sign(thin || 1) * Math.max(0.16, Math.abs(thin)));      // seen partly edge on
  g.globalAlpha = alpha;
  g.drawImage(sprite, -size / 2, -size / 2, size, size);
  g.restore();
}

function setMask(card, value) {
  card.style.webkitMaskImage = card.style.maskImage = value;
}

// Draw the moment t seconds into the blossoms, which are length seconds long.
function drawBlossoms(canvas, before, after, t, length) {
  const { g, w, h, dpr } = clearCanvas(canvas), p = clamp(t / length);
  if (!orchard || orchard.before !== before || orchard.w !== w || orchard.h !== h)
    orchard = plant(before, w, h, dpr);
  const part = ([from, to]) => clamp((p - from) / (to - from)) * (100 + EDGE);
  const gone = part(LEAVING), come = part(COMING);
  setMask(before, `linear-gradient(${BREEZE}deg, transparent ${gone - EDGE}%, #000 ${gone}%)`);
  setMask(after, `linear-gradient(${BREEZE}deg, #000 ${come - EDGE}%, transparent ${come}%)`);

  for (const s of orchard.torn) {
    const from = LEAVING[0] + (LEAVING[1] - LEAVING[0]) * (s.at * 100 + EDGE * 0.4) / (100 + EDGE);
    const age = (p - from) / 0.36;
    if (age <= 0 || age >= 1) continue;
    const moved = age * age * (1.6 - 0.6 * age);
    drawPetal(g, s.sprite, s.x + s.go * moved, s.y + s.rise * moved + 0.16 * h * age * age, s.size * smooth(age * 6),
              s.turn + s.spin * age, s.tumble * age, 1 - smooth((age - 0.6) / 0.4));
  }
  for (const f of orchard.falling) {
    const age = (p - f.start) / f.long;
    if (age <= 0 || age >= 1) continue;
    const swing = Math.sin(age * f.swings * 6.3 + f.phase);
    drawPetal(g, f.sprite, f.x + f.drift * age + f.sway * swing, -f.size + (h + 2 * f.size) * age, f.size,
              f.turn + f.spin * age + swing * 0.35, f.tumble * age + f.phase * 0.2, f.alpha);
  }
  g.globalAlpha = 1;
}
