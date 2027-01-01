// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The katana transition: a masked swordsman looks up over the bottom edge,
// waves, and cuts the old picture into four. Three pieces fall; he has to kick
// the last one off the new picture. The times, in seconds, and the swordsman
// match those in screens/transitions.py.

const KATANA_CUTS = [3.05, 3.55], CUT_TIME = 0.14;
const KATANA_FALLS = 4.15;              // when all but one of the pieces fall
const KICKS = [5.75, 5.9, 6.05, 6.25];  // the leg goes out, hits, goes back, and is down
const WAVES = [2.0, 2.6];
// When, and how far up he is.
const SWORDSMAN_UP = [[0, -62], [0.1, -62], [0.45, 25], [1.85, 25], [2.05, 57], [2.6, 57], [2.9, 88], [6.45, 88],
                      [6.55, 94], [6.9, -62]];
// When, which way, and how wide his eyes are.
const LOOKS = [[0, 0, 1], [0.6, 0, 1], [0.75, -1, 1], [1.1, -1, 1], [1.3, 1, 1], [1.6, 1, 1], [1.75, 0, 1], [1.85, 0, 1.5],
               [2.6, 0, 1.2], [2.9, 0, 0.6], [4.5, 0, 0.6], [4.65, 1, 1.2], [5.15, 1, 1.2], [5.3, 0, 1.3], [5.6, 0, 0.5],
               [5.7, 1, 0.6], [6.2, 0, 1], [7, 0, 1]];
// When, x, y, which way the sword points, and how much of it is drawn.
const LEFT_HAND = [[0, -50, 112, -115, 0], [2.6, -50, 112, -115, 0], [2.75, -40, 4, -115, 0], [2.95, -72, 2, -115, 1],
                   [3.5, -72, 2, -115, 1], [3.66, 34, 66, 35, 1], [3.95, -74, 66, 125, 1], [5.15, -74, 66, 125, 1],
                   [5.3, -80, 40, 200, 1], [5.6, -80, 40, 200, 1], [5.75, -76, 60, 150, 1], [6.25, -76, 60, 150, 1],
                   [6.4, -50, 100, 150, 0], [7, -50, 112, 150, 0]];
const RIGHT_HAND = [[0, 50, 112, -65, 0], [1.85, 50, 112, -65, 0], [2.05, 62, 2, -65, 0], [2.55, 62, 2, -65, 0],
                    [2.75, 40, 4, -65, 0], [2.95, 72, 2, -65, 1], [3.02, 72, 2, -65, 1], [3.18, -34, 66, 145, 1],
                    [3.45, 74, 66, 55, 1], [5.15, 74, 66, 55, 1], [5.3, 80, 40, -20, 1], [5.6, 80, 40, -20, 1],
                    [5.75, 70, 66, 60, 1], [6.25, 70, 66, 60, 1], [6.38, 36, -12, 60, 0], [6.5, 36, -12, 60, 0],
                    [6.65, 60, -30, 60, 0], [7, 50, 60, 60, 0]];
const SWORDSMAN_COLORS = { suit: ["#e2313c", "#8f0d1a"], dark: ["#2b2b34", "#101014"], eye: ["#ffffff", "#dfe6ee"],
                           steel: ["#f4f8fc", "#8f9cac"] };

let pieces = null;                      // copies of the old card, one for each piece of it

function easedBetween(keys, now) {
  const i = keys.findIndex((k) => now < k[0]);
  if (i < 0) return keys[keys.length - 1].slice(1);
  const a = keys[Math.max(0, i - 1)], b = keys[i], part = smooth((now - a[0]) / (b[0] - a[0] || 1));
  return a.slice(1).map((v, k) => v + (b[k + 1] - v) * part);
}

// [how far up, how far to the right, shapes], as swordsman() in transitions.py.
function swordsman(now, reach) {
  const [up] = easedBetween(SWORDSMAN_UP, now), [look, wide] = easedBetween(LOOKS, now);
  const hands = [easedBetween(LEFT_HAND, now), easedBetween(RIGHT_HAND, now)], shapes = [];
  if (now > WAVES[0] && now < WAVES[1]) hands[1][0] += 9 * Math.sin((now - WAVES[0]) * 17);
  const kick = smooth((now - KICKS[0]) / (KICKS[1] - KICKS[0])) - smooth((now - KICKS[2]) / (KICKS[3] - KICKS[2]));
  const add = (color, ...joints) => shapes.push({ color, joints }), oval = (color, ...at) => shapes.push({ color, at });
  hands.forEach((hand, i) => {
    const side = i ? 1 : -1;            // the swords on his back
    if (hand[3] < 0.5) add("steel", [side * 24, 44, 3.5], [side * 47, 2, 3.5]);
  });
  add("suit", [0, 36, 11], [0, 50, 15]);
  add("suit", [-24, 62, 15], [24, 62, 15]);
  add("suit", [0, 72, 31], [0, 160, 27]);
  add("dark", [-26, 54, 3.5], [22, 118, 3.5]);
  add("dark", [26, 54, 3.5], [-22, 118, 3.5]);
  if (kick > 0) {
    const x = 30 + (reach - 30) * kick, y = 150 - 128 * kick;
    add("suit", [12, 140, 15], [x * 0.5 + 6, y * 0.55 + 52, 13], [x - 6, y, 9]);
    add("dark", [x - 4, y + 5, 10], [x + 3, y - 17, 7]);
  }
  oval("suit", 0, 0, 29, 35);
  for (const side of [-1, 1]) oval("dark", side * 13, -2, 10.5, 16);
  for (const side of [-1, 1]) oval("eye", side * 13 + look * 5, -3, 6, 5.5 * wide);
  hands.forEach(([x, y, way, drawn], i) => {
    const side = i ? 1 : -1, dx = Math.cos(way * Math.PI / 180), dy = Math.sin(way * Math.PI / 180);
    if (drawn > 0) {
      add("steel", [x, y, 3.2], [x + dx * 92 * drawn, y + dy * 92 * drawn, 1.8]);
      add("dark", [x - dx * 16, y - dy * 16, 3.6], [x + dx * 8, y + dy * 8, 3.6]);
    }
    add("suit", [side * 34, 62, 11], [(side * 34 + x) / 2 + side * 13, (62 + y) / 2 + 12, 9], [x, y, 8]);
    oval("dark", x, y, 8.5, 8.5);
  });
  return [up, -16 * kick, shapes];
}

// The outline of a limb or an oval, grow units larger all around.
function outlineOf(shape, grow) {
  const path = new Path2D();
  if (shape.corners) {                  // these stay as they are
    shape.corners.forEach(([x, y]) => path.lineTo(x, y));
    path.closePath();
    return path;
  }
  if (shape.at) {
    const [x, y, rx, ry] = shape.at;
    path.ellipse(x, y, rx + grow, ry + grow, 0, 0, 7);
    return path;
  }
  shape.joints.forEach(([x, y, r], i) => {
    path.moveTo(x + r + grow, y);
    path.arc(x, y, r + grow, 0, 7);
    if (!i) return;
    const [px, py, pr] = shape.joints[i - 1], far = Math.hypot(x - px, y - py) || 1;
    const nx = (py - y) / far, ny = (x - px) / far, a = pr + grow, b = r + grow;
    // The same way round as the circles, or it would cut holes in them.
    path.moveTo(px + nx * a, py + ny * a);
    path.lineTo(px - nx * a, py - ny * a);
    path.lineTo(x - nx * b, y - ny * b);
    path.lineTo(x + nx * b, y + ny * b);
    path.closePath();
  });
  return path;
}

function drawSwordsman(g, now, w, h) {
  const s = Math.min(h / 150, w / 260);
  const [up, across, shapes] = swordsman(now, Math.max(70, Math.min(150, 0.29 * w / s)));
  if (up <= -60) return;
  g.save();
  g.translate(w / 2 + across * s, h - up * s);
  g.scale(s, s);
  for (const shape of shapes) {
    const [light, shade] = SWORDSMAN_COLORS[shape.color], ys = shape.at ? [shape.at[1] - shape.at[3], shape.at[1] + shape.at[3]]
      : [Math.min(...shape.joints.map((j) => j[1] - j[2])), Math.max(...shape.joints.map((j) => j[1] + j[2]))];
    const fill = g.createLinearGradient(0, ys[0], 0, ys[1]);
    fill.addColorStop(0, light);
    fill.addColorStop(1, shade);
    if (shape.color !== "eye") {
      g.fillStyle = "#050507";
      g.fill(outlineOf(shape, 1.6));
    }
    g.fillStyle = fill;
    g.fill(outlineOf(shape, 0));
  }
  g.restore();
}

// Each piece: its corners, when it falls (or that it's stuck), and how it turns.
const PIECES = [{ corners: [[0, 1], [1, 1]], late: 0, turn: 3 }, { corners: [[0, 0], [0, 1]], late: 0.07, turn: 9 },
                { corners: [[0, 0], [1, 0]], late: 0.16, turn: -5 }, { corners: [[1, 0], [1, 1]], stuck: true }];

// Where a piece is: {turn, x, y} in CSS pixels, or null once it's gone.
function pieceAt(piece, now) {
  const fell = now - KATANA_FALLS;
  if (piece.stuck) {
    const gone = Math.max(0, (now - KICKS[1]) / 0.45);
    if (gone >= 1) return null;
    return { turn: 5 * (1 - Math.exp(-fell * 5) * Math.cos(fell * 11)) - 60 * gone, x: innerWidth * 0.95 * gone, y: -innerHeight * 0.25 * gone };
  }
  const drop = Math.max(0, fell - piece.late) / 0.5;
  return drop < 1 ? { turn: piece.turn * drop, x: 0, y: innerHeight * 1.15 * drop * drop } : null;
}

function clearPieces() {
  if (pieces) for (const p of pieces.cards) p.remove();
  pieces = null;
}

// Copies of the card, so that whatever is on it is cut up too.
function cutUp(before, after) {
  clearPieces();
  pieces = { before, w: innerWidth, h: innerHeight, cards: PIECES.map(({ corners, stuck }) => {
    const copy = before.cloneNode(true);
    setMask(copy, "");
    copy.hidden = true;
    copy.style.background = "#000";
    copy.style.transformOrigin = stuck ? "100% 0" : "50% 50%";
    copy.style.clipPath = `polygon(50% 50%, ${corners.map(([x, y]) => `${x * 100}% ${y * 100}%`).join(", ")})`;
    after.after(copy);
    return copy;
  }) };
}

// Draw the moment t seconds into it. It's length seconds long.
function drawKatana(canvas, before, after, t, length) {
  const { g, w, h, dpr } = clearCanvas(canvas), none = "linear-gradient(transparent, transparent)";
  const falling = t >= KATANA_FALLS;
  setMask(before, falling ? none : "");
  setMask(after, falling ? "" : none);
  if (!falling) {
    if (pieces) clearPieces();
    KATANA_CUTS.forEach((when, i) => {
      const part = clamp((t - when) / CUT_TIME), age = t - when - CUT_TIME;
      if (part <= 0) return;
      const from = i ? 0 : w, to = i ? w : 0, x = from + (to - from) * part, y = h * part;
      const thick = h / 360 * (1.5 + 7 * Math.exp(-Math.max(0, age) * 9));
      for (const [color, wide] of [["#000", thick + 3 * dpr], ["#fff", thick]]) {
        g.strokeStyle = color;
        g.lineWidth = wide;
        g.beginPath(); g.moveTo(from, 0); g.lineTo(x, y); g.stroke();
      }
    });
  } else {
    if (!pieces || pieces.before !== before || pieces.w !== innerWidth || pieces.h !== innerHeight) cutUp(before, after);
    PIECES.forEach((piece, i) => {
      const at = pieceAt(piece, t), card = pieces.cards[i];
      show(card, !!at);
      if (!at) return;
      card.style.transform = `translate(${at.x}px, ${at.y}px) rotate(${at.turn}deg)`;
      // A bright edge along the cuts.
      const ox = (piece.stuck ? 1 : 0.5) * w, oy = piece.stuck ? 0 : h / 2, [a, b] = piece.corners;
      g.save();
      g.translate(ox + at.x * dpr, oy + at.y * dpr);
      g.rotate(at.turn * Math.PI / 180);
      g.strokeStyle = "#cdd6e2";
      g.lineWidth = Math.max(1.5, h / 300);
      g.beginPath();
      g.moveTo(a[0] * w - ox, a[1] * h - oy); g.lineTo(w / 2 - ox, h / 2 - oy); g.lineTo(b[0] * w - ox, b[1] * h - oy);
      g.stroke();
      g.restore();
    });
  }
  drawSwordsman(g, t, w, h);
}
