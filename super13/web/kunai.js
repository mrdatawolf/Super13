// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The kunai transition: a kunai on a chain flies across the old picture, then
// drags a fighter back the other way. The new picture is behind them.

const THROW = [0.05, 0.2];          // when the kunai sets off, and hits
const PULL = [0.46, 0.87];          // when the fighter is dragged
const BURN = 0.13;                  // how long the fire behind them lasts

// The fighter, facing left, from where the kunai hit: the chest leads, the
// legs trail behind and the arms hang at the sides. Each limb is [x, y, thickness] at each joint.
const HEAD = [50, -80, 25];
const BODY = [[14, -12, 33], [38, 34, 27], [62, 74, 27]];
const ARMS = [[[36, -24, 15], [70, 14, 12], [88, 56, 9]], [[24, -18, 17], [50, 28, 13], [82, 62, 10]]];
const LEGS = [[[66, 80, 23], [128, 106, 17], [190, 88, 12]], [[60, 84, 26], [112, 128, 19], [178, 128, 13]]];
const TALL = 300;                   // about how high all that is

let duel = null;                    // the drawings, at the size they're needed

// A limb between two joints, as thick as each of them.
function limb(g, a, b) {
  const way = Math.atan2(b[1] - a[1], b[0] - a[0]);
  g.beginPath();
  g.arc(a[0], a[1], a[2], way + Math.PI / 2, way - Math.PI / 2);
  g.arc(b[0], b[1], b[2], way - Math.PI / 2, way + Math.PI / 2);
  g.closePath();
  g.fill();
}

const between = (a, b, at) => a.map((n, i) => n + (b[i] - n) * at);

function hand(g, a, b) {            // or a foot, further along the same way
  const long = Math.hypot(b[0] - a[0], b[1] - a[1]), x = (b[0] - a[0]) / long, y = (b[1] - a[1]) / long;
  limb(g, b, [b[0] + x * b[2] * 1.7, b[1] + y * b[2] * 1.7, b[2] * 0.72]);
}

function paintFighter(g) {
  const dark = "#11151d", blue = "#1d6fc4", deep = "#114a8c", skin = "#c98f68", steel = "#8fa3b8";
  const fill = (color, draw) => { g.fillStyle = color; draw(); };
  const arm = ([a, b, c], shade) => {
    if (!shade) {                   // set it off from the body
      const wider = ([x, y, r]) => [x, y, r + 3.5];
      fill("#070a10", () => { limb(g, wider(a), wider(b)); limb(g, wider(b), wider(c)); hand(g, b, wider(c)); });
    }
    fill(shade ? "#a87350" : skin, () => limb(g, a, b));
    fill(shade ? deep : blue, () => limb(g, between(b, c, -0.05), c));
    fill(steel, () => limb(g, between(b, c, 0.45), between(b, c, 0.55)));
    fill(dark, () => hand(g, b, c));
  };
  const leg = ([a, b, c], shade) => {
    fill(shade ? "#0b0e14" : dark, () => { limb(g, a, b); limb(g, b, c); hand(g, b, c); });
    fill(shade ? deep : blue, () => limb(g, between(b, c, 0.22), between(b, c, 0.86)));
  };
  arm(ARMS[0], true);
  leg(LEGS[0], true);
  leg(LEGS[1], false);
  fill(dark, () => { limb(g, BODY[0], BODY[1]); limb(g, BODY[1], BODY[2]); limb(g, BODY[0], [HEAD[0] - 8, HEAD[1] + 14, 13]); });
  // The tabard, its trim, and the ends of the belt.
  fill(blue, () => {
    g.beginPath();
    g.moveTo(-8, -38); g.quadraticCurveTo(10, -46, 36, -42); g.quadraticCurveTo(38, 10, 74, 56);
    g.lineTo(52, 84); g.quadraticCurveTo(6, 34, -8, -38);
    g.fill();
  });
  fill(steel, () => { limb(g, [32, 74, 5], [88, 50, 5]); });
  fill(deep, () => {
    g.beginPath();
    g.moveTo(62, 70); g.quadraticCurveTo(100, 84, 146, 70); g.lineTo(140, 90); g.quadraticCurveTo(92, 108, 46, 86);
    g.fill();
  });
  arm(ARMS[1], false);
  // The head is thrown back, so the face looks up and to the left.
  g.save();
  g.translate(HEAD[0], HEAD[1]);
  g.rotate(0.3);
  fill(dark, () => { g.beginPath(); g.ellipse(0, 0, HEAD[2], HEAD[2] * 1.18, 0, 0, 7); g.fill(); });
  fill(skin, () => { g.beginPath(); g.ellipse(-12, -5, 12, 7, 0, 0, 7); g.fill(); });
  fill("#ffffff", () => { g.beginPath(); g.ellipse(-15, -5, 4.5, 2.6, 0.2, 0, 7); g.fill(); });
  fill(blue, () => {
    g.beginPath();
    g.moveTo(-25, -1); g.quadraticCurveTo(-8, 5, 12, 0); g.quadraticCurveTo(10, 26, -8, 30); g.quadraticCurveTo(-24, 22, -25, -1);
    g.fill();
  });
  g.restore();
}

// The fighter with fire light behind and cold light in front, so that they
// stand out against black.
function fighterSprite(s) {
  const left = 60, up = 150, w = 300 * s, h = 350 * s;
  const paint = (tint) => {
    const c = newCanvas(w, h), g = c.getContext("2d");
    g.scale(s, s);
    g.translate(left, up);
    paintFighter(g);
    if (tint) {
      g.globalCompositeOperation = "source-in";
      g.fillStyle = tint;
      g.fillRect(-left, -up, 300, 350);
    }
    return c;
  };
  const all = newCanvas(w, h), g = all.getContext("2d");
  g.drawImage(paint("#9fd0ff"), -2.2 * s, -1.4 * s);
  g.drawImage(paint("#ff8a24"), 3.4 * s, 1.8 * s);
  g.drawImage(paint(), 0, 0);
  return { image: all, x: -left * s, y: -up * s };
}

function flameSprite() {
  const c = newCanvas(64, 64), g = c.getContext("2d"), s = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  s.addColorStop(0, "rgba(255, 196, 84, .9)");
  s.addColorStop(0.3, "rgba(255, 110, 14, .55)");
  s.addColorStop(0.65, "rgba(230, 40, 0, .2)");
  s.addColorStop(1, "rgba(200, 20, 0, 0)");
  g.fillStyle = s;
  g.fillRect(0, 0, 64, 64);
  return c;
}

function arm(before, w, h) {
  const next = randoms(1992), s = Math.min(w, h) * 0.84 / TALL;
  const many = Math.round(Math.min(900, 420 * h / (TALL * s)));      // enough for a tall screen
  return {
    before, w, h, s, y: h / 2 - 20 * s, fighter: fighterSprite(s), flame: flameSprite(),
    fire: Array.from({ length: many }, (_, i) => ({ born: i / many, y: next() * 1.1 - 0.05, size: 0.5 + next(), rise: 0.3 + next(),
                                                  back: next(), life: 0.45 + next() * 0.55, ember: next() < 0.3 })),
    sparks: Array.from({ length: 34 }, () => ({ way: Math.PI + (next() - 0.5) * 2.4, speed: 0.3 + next(), life: 0.4 + next() * 0.6 })),
  };
}

// A chain from the left edge to x, y. slack is how far it swings.
function drawChain(g, x, y, s, slack, t) {
  const step = 15 * s, wave = (far) => slack * Math.sin(far / (95 * s) - t * 26) * Math.min(1, far / (120 * s));
  for (let i = 0, far = step / 2; x - far > -step; i++, far += step) {
    const cx = x - far, cy = y + wave(far), way = Math.atan2(wave(far - 2) - wave(far + 2), 4);
    if (cx > g.canvas.width + step) continue;
    g.save();
    g.translate(cx, cy);
    g.rotate(way);
    for (const [color, wide] of [["#07080a", 6.4], [i % 2 ? "#8b929c" : "#c9cfd8", 2.9]]) {
      g.strokeStyle = color;
      g.lineWidth = wide * s;
      g.beginPath();
      if (i % 2) { g.moveTo(-9 * s, 0); g.lineTo(9 * s, 0); } else g.ellipse(0, 0, 10 * s, 5 * s, 0, 0, 7);
      g.stroke();
    }
    g.restore();
  }
}

// The kunai with its point at x, y. The blade is hidden once it has hit.
function drawKunai(g, x, y, s, hit) {
  g.save();
  g.translate(x, y);
  g.scale(s, s);
  g.lineJoin = "round";
  const shape = (points, color) => {
    g.beginPath();
    for (const [px, py] of points) g.lineTo(px, py);
    g.closePath();
    g.lineWidth = 5; g.strokeStyle = "#07080a"; g.stroke();
    g.fillStyle = color; g.fill();
  };
  const back = hit ? 52 : 0;        // how much of it is in the fighter
  g.translate(back, 0);
  g.lineWidth = 5; g.strokeStyle = "#07080a";
  g.beginPath(); g.arc(-127, 0, 11, 0, 7); g.lineWidth = 9; g.stroke();
  g.strokeStyle = "#c9cfd8"; g.lineWidth = 4.5; g.stroke();
  shape([[-116, -5], [-70, -5], [-70, 5], [-116, 5]], "#7c2416");
  g.strokeStyle = "#d9a441"; g.lineWidth = 2;
  for (let i = -110; i < -72; i += 8) { g.beginPath(); g.moveTo(i, 5); g.lineTo(i + 5, -5); g.stroke(); }
  if (!hit) {
    shape([[-72, 0], [-56, -19], [0, 0], [-56, 19]], "#8d96a3");
    g.fillStyle = "#eef3f9";
    g.beginPath(); g.moveTo(-72, 0); g.lineTo(-56, -19); g.lineTo(0, 0); g.fill();
  } else shape([[-72, 0], [-60, -14], [-46, -14], [-46, 14], [-60, 14]], "#b9c2ce");
  g.restore();
}

// Draw the moment t seconds into the throw, which is length seconds long.
function drawKunaiThrow(canvas, before, after, t, length) {
  const { g, w, h, dpr } = clearCanvas(canvas), p = clamp(t / length);
  if (!duel || duel.before !== before || duel.w !== w || duel.h !== h) duel = arm(before, w, h);
  const { s, y } = duel, from = w + 40 * s, to = -270 * s;
  const chestAt = (when) => {       // where the fighter's chest is: a jerk, then faster
    const age = clamp((when - PULL[0]) / (PULL[1] - PULL[0]));
    return from + (to - from) * (0.5 * age + 0.5 * age * age);
  };
  const chest = chestAt(p), edge = (chest + 80 * s) / dpr, soft = 26 * s / dpr;
  const pulling = p >= PULL[0];
  setMask(before, pulling ? `linear-gradient(90deg, #000 ${edge - soft}px, transparent ${edge + soft}px)` : "");
  setMask(after, `linear-gradient(90deg, transparent ${edge - soft}px, #000 ${edge + soft}px)`);

  const sinceHit = (p - THROW[1]) * length;
  const jolt = sinceHit > 0 && sinceHit < 0.3 ? Math.sin(sinceHit * 75) * (1 - sinceHit / 0.3) * 5 : 0;
  before.style.transform = jolt ? `translate(${Math.abs(jolt) * 0.6}px, ${jolt * 0.5}px)` : "";

  // Fire along the edge between the pictures.
  g.globalCompositeOperation = "lighter";
  for (const f of duel.fire) {
    const born = PULL[0] + (PULL[1] - PULL[0]) * f.born, age = (p - born) / (BURN * f.life);
    if (age < 0 || age >= 1) continue;
    const x = chestAt(born) + (80 + f.back * 34 * (1 + age * 2)) * s, fy = f.y * h - f.rise * age * 85 * s;
    const size = (f.ember ? 13 : 92) * s * f.size * (1 - age * 0.75);
    g.globalAlpha = (1 - age) * (f.ember ? 1 : 0.7);
    g.drawImage(duel.flame, x - size / 2, fy - size * 0.65, size, size * 1.3);
  }
  g.globalAlpha = 1;
  g.globalCompositeOperation = "source-over";

  if (p < THROW[0]) return;
  if (p < PULL[0]) {
    const age = (p - THROW[0]) / (THROW[1] - THROW[0]), x = Math.min(from, -20 * s + (from + 20 * s) * age);
    const slack = age < 1 ? 15 * s : Math.max(0, 1 - sinceHit / 0.12) * 15 * s;
    const twang = age < 1 ? 0 : Math.sin(sinceHit * 90) * 3 * s * Math.max(0, 1 - sinceHit / 0.35);
    if (age < 1) {                  // a streak behind it
      const streak = g.createLinearGradient(x - 420 * s, 0, x, 0);
      streak.addColorStop(0, "rgba(255, 150, 60, 0)");
      streak.addColorStop(1, "rgba(255, 190, 110, .5)");
      g.fillStyle = streak;
      g.beginPath(); g.moveTo(x - 420 * s, y); g.lineTo(x - 40 * s, y - 17 * s); g.lineTo(x, y); g.lineTo(x - 40 * s, y + 17 * s); g.fill();
    }
    drawChain(g, x - 136 * s, y + twang, s, slack, t);
    drawKunai(g, x, y + twang, s, false);
    for (const k of duel.sparks) {  // from beyond the right edge, where it hit
      const old = sinceHit / (0.35 * k.life);
      if (old < 0 || old >= 1) continue;
      const far = k.speed * old * (2 - old) * 170 * s, sx = w + Math.cos(k.way) * far, sy = y + Math.sin(k.way) * far + 50 * s * old * old;
      g.strokeStyle = `rgba(255, ${Math.round(150 + 90 * (1 - old))}, 90, ${1 - old})`;
      g.lineWidth = 3 * s;
      g.beginPath(); g.moveTo(sx, sy); g.lineTo(sx - Math.cos(k.way) * 16 * s, sy - Math.sin(k.way) * 16 * s); g.stroke();
    }
    return;
  }
  if (p >= PULL[1]) return;
  const sway = Math.sin((p - PULL[0]) * length * 9), { image, x, y: up } = duel.fighter;
  for (const [late, alpha] of [[0.022, 0.12], [0.011, 0.22], [0, 1]]) {      // blurred by the speed
    g.save();
    g.translate(chestAt(p - late), y + sway * 5 * s);
    g.rotate(sway * 0.05);
    g.globalAlpha = alpha;
    g.drawImage(image, x, up);
    g.restore();
  }
  drawChain(g, chest - 88 * s, y + sway * 5 * s, s, 0, t);
  drawKunai(g, chest - 4 * s, y + sway * 5 * s, s, true);
}
