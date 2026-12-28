// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The beam transition: the old picture breaks up into rising sparkles, and the
// new one forms out of falling ones. The times match those in
// screens/transitions.py.

const BEAMS_UP = [0.03, 0.5], BEAMS_DOWN = [0.47, 0.95];
const BEAM_EDGE = 0.45;             // how much of a picture is partly there at once
const BEAM_RISE = 0.4;              // how far above its place a sparkle goes, in heights of the screen
const SPARK_COLORS = ["96, 156, 255", "255, 206, 92", "255, 255, 255"];

let pad = null;                     // what's worked out once for each size

// A soft glow with a four-pointed star in it.
function sparkle(size, color) {
  const c = newCanvas(size, size), g = c.getContext("2d"), m = size / 2;
  const glow = g.createRadialGradient(m, m, 0, m, m, m);
  glow.addColorStop(0, `rgba(${color}, .9)`);
  glow.addColorStop(0.18, `rgba(${color}, .32)`);
  glow.addColorStop(1, `rgba(${color}, 0)`);
  g.fillStyle = glow;
  g.fillRect(0, 0, size, size);
  g.fillStyle = "#fff";
  g.beginPath();
  for (let i = 0; i < 8; i++) {
    const way = i * Math.PI / 4, r = i % 2 ? m * 0.07 : m * (i % 4 ? 0.95 : 0.5);      // taller than it's wide
    g.lineTo(m + Math.cos(way) * r, m + Math.sin(way) * r);
  }
  g.fill();
  return c;
}

function energize(before, w, h) {
  const next = randoms(1966), s = Math.min(w, h) / 400;
  return { before, w, h, s, stars: SPARK_COLORS.map((c) => sparkle(64, c)),
           sparks: Array.from({ length: 620 }, () => ({ x: next(), y: next(), speed: next(), phase: next() * 6.3, twinkle: next(),
                                                       size: 0.35 + next() ** 3 * 1.3, color: next() < 0.45 ? 0 : next() < 0.75 ? 1 : 2 })),
           curtains: Array.from({ length: 46 }, () => ({ x: next(), wide: 0.4 + next(), phase: next() * 6.3, rate: 3 + next() * 6, gold: next() < 0.4 })) };
}

// How much of a picture is there, y of the way down it, from 0 to 1.
const leftAt = (y, part) => clamp(1 - (part * (1 + BEAM_EDGE) - (1 - y)) / BEAM_EDGE);
const formedAt = (y, part) => clamp((part * (1 + BEAM_EDGE) - y) / BEAM_EDGE);

// One picture in the beam. way is -1 on its way up, and 1 on its way down.
function beamOne(g, card, part, there, way, t, dpr) {
  const box = card.firstChild.getBoundingClientRect(), { s } = pad;
  const stops = [];
  for (let i = 0; i <= 12; i++)
    stops.push(`rgba(0, 0, 0, ${smooth(there(i / 12, part)).toFixed(3)}) ${(box.top + box.height * i / 12).toFixed(1)}px`);
  setMask(card, `linear-gradient(${stops.join(",")})`);
  if (part <= 0 || part >= 1) return;
  const left = box.left * dpr, top = box.top * dpr, wide = box.width * dpr, high = box.height * dpr;
  const shine = Math.sin(part * Math.PI) ** 0.6;

  g.globalCompositeOperation = "lighter";
  // Curtains of light, brightest at the edge between there and not.
  const middle = clamp(way < 0 ? 1 + BEAM_EDGE / 2 - part * (1 + BEAM_EDGE) : part * (1 + BEAM_EDGE) - BEAM_EDGE / 2);
  for (const c of pad.curtains) {
    const alpha = 0.26 * shine * (0.5 + 0.5 * Math.sin(t * c.rate + c.phase)), color = SPARK_COLORS[c.gold ? 1 : 0];
    const x = left + wide * c.x, r = 9 * c.wide * s, fade = g.createLinearGradient(0, top - high * 0.15, 0, top + high * 1.15);
    fade.addColorStop(0, `rgba(${color}, 0)`);
    fade.addColorStop(0.1 + 0.8 * middle, `rgba(${color}, ${alpha})`);
    fade.addColorStop(1, `rgba(${color}, 0)`);
    g.fillStyle = fade;
    g.fillRect(x - r, top - high * 0.15, r * 2, high * 1.3);
  }
  for (const d of pad.sparks) {
    const y = (((d.y + way * part * (0.3 + 0.5 * d.speed)) % 1) + 1) % 1, now = there(y, part);
    const bright = Math.sqrt(4 * now * (1 - now)) * Math.abs(Math.sin(t * (5 + 7 * d.twinkle) + d.phase));
    if (bright < 0.06) continue;
    const size = 46 * d.size * s * (0.5 + 0.5 * bright);
    g.globalAlpha = bright;
    g.drawImage(pad.stars[d.color], left + wide * (d.x * 1.04 - 0.02) - size / 2, top + high * y - BEAM_RISE * pad.h * (0.3 + d.speed) * (1 - now) ** 1.5 - size / 2, size, size);
  }
  g.globalAlpha = 1;
  g.globalCompositeOperation = "source-over";
}

// Draw the moment t seconds into it. It's length seconds long.
function drawBeam(canvas, before, after, t, length) {
  const { g, w, h, dpr } = clearCanvas(canvas), p = clamp(t / length);
  if (!pad || pad.before !== before || pad.w !== w || pad.h !== h) pad = energize(before, w, h);
  const part = ([from, to]) => clamp((p - from) / (to - from));
  beamOne(g, before, part(BEAMS_UP), leftAt, -1, t, dpr);
  beamOne(g, after, part(BEAMS_DOWN), formedAt, 1, t, dpr);
}
