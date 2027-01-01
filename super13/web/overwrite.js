// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The overwrite transition: as on an old terminal, solid blocks land wherever
// either picture has something, and crumble away in small pixels to leave the
// new one. The times, in seconds, match those in screens/transitions.py. Needs
// rain.js, to see what's in the pictures.

const OVERWRITE_TIME = 4.2, LANDS = 0.16, STAYS = 0.16, CRUMBLES = 0.7;
const CRUMBS = 16;              // small pixels from the top of a block to the bottom
const SAMPLES = 24;               // places across a block to look for something
let terminal = null;            // the blocks for the picture being written over

// Which blocks have something in them. All of those under a picture that can't be looked at.
function findContent(card, columns, rows, w, h) {
  const filled = new Set(), look = newCanvas(columns * SAMPLES, rows * SAMPLES), g = look.getContext("2d", { willReadFrequently: true });
  const shown = card.hidden;
  card.hidden = false;
  try {
    const copy = copyCard(card, 1);
    if (!copy) return null;
    const sx = look.width / innerWidth, sy = look.height / innerHeight;
    g.drawImage(copy.picture, copy.x * sx, copy.y * sy, copy.picture.width * sx, copy.picture.height * sy);
    const { data } = g.getImageData(0, 0, look.width, look.height);
    for (let i = 0; i < data.length; i += 4) {
      if (Math.max(data[i], data[i + 1], data[i + 2]) * data[i + 3] / 255 < 10) continue;
      const n = i / 4;
      filled.add(Math.floor(Math.floor(n / look.width) / SAMPLES) * columns + Math.floor(n % look.width / SAMPLES));
    }
    return filled;
  } catch {
    return null;
  } finally {
    card.hidden = shown;
  }
}

function setBlocks(before, after, w, h) {
  const small = w > 2.6 * h, high = small ? h / 2 : Math.min(w, h) / 6;
  const columns = Math.max(1, Math.round(w / high / (small ? 0.58 : 0.75))), rows = Math.max(1, Math.round(h / high));
  const across = Math.max(1, Math.round(CRUMBS * (w / columns) / (h / rows))), next = randoms(29), empty = [];
  const old = findContent(before, columns, rows, w, h), coming = findContent(after, columns, rows, w, h), blocks = [];
  const last = OVERWRITE_TIME - LANDS - STAYS - CRUMBLES - 0.1;
  for (let r = 0; r < rows; r++) for (let c = 0; c < columns; c++) {
    const at = last * (0.62 * c / Math.max(1, columns - 1) + 0.38 * next()), up = next() < 0.5, n = r * columns + c;
    const crumbs = Float32Array.from({ length: across * CRUMBS }, (_, i) => {
      const y = Math.floor(i / across) / (CRUMBS - 1);
      return 0.62 * next() + 0.38 * (up ? 1 - y : y);
    });
    if (!old || !coming || old.has(n) || coming.has(n)) blocks.push({ c, r, at, crumbs, wires: next() < 0.4 ? next() : 0 });
    else empty.push({ c, r, at });
  }
  const pixels = newCanvas(columns * across, rows * CRUMBS);
  terminal = { before, w, h, columns, rows, across, blocks, empty, pixels, whole: old && coming };
}

// Draw the moment t seconds into it. It's length seconds long.
function drawOverwrite(canvas, before, after, t, length) {
  const { g, w, h } = clearCanvas(canvas);
  if (!terminal || terminal.before !== before || terminal.w !== w || terminal.h !== h || !terminal.whole) setBlocks(before, after, w, h);
  const { columns, rows, across, blocks, empty, pixels } = terminal, wide = w / columns, high = h / rows;
  const solid = pixels.getContext("2d"), image = solid.createImageData(pixels.width, pixels.height);
  const written = [], waiting = [];     // where each picture is seen, in CSS pixels
  const cell = ({ c, r }) => {
    const x = c * innerWidth / columns, y = r * innerHeight / rows, a = innerWidth / columns, b = innerHeight / rows;
    return `M${x.toFixed(2)} ${y.toFixed(2)}h${a.toFixed(2)}v${b.toFixed(2)}h${(-a).toFixed(2)}z`;
  };
  for (const one of empty) (t >= one.at + LANDS ? written : waiting).push(cell(one));     // in case something was missed
  g.lineCap = "round";
  for (const block of blocks) {
    const age = t - block.at, crumbling = (age - LANDS - STAYS) / CRUMBLES;
    (age >= LANDS ? written : waiting).push(cell(block));
    if (age <= 0 || crumbling >= 1) continue;
    for (let i = 0; i < block.crumbs.length; i++) {
      if (age < LANDS ? block.crumbs[i] >= age / LANDS : block.crumbs[i] < crumbling) continue;
      const x = block.c * across + i % across, y = block.r * CRUMBS + Math.floor(i / across), n = (y * pixels.width + x) * 4;
      image.data[n] = 250; image.data[n + 1] = 232; image.data[n + 2] = 234; image.data[n + 3] = 255;
    }
    // A green glow around it, and some of its wiring.
    const light = Math.min(1, age / LANDS) * (1 - clamp(crumbling)), x = block.c * wide, y = block.r * high, rim = high * 0.05;
    g.globalAlpha = light;
    g.fillStyle = "rgba(20, 150, 108, .45)";
    g.fillRect(x - 2 * rim, y - 2 * rim, wide + 4 * rim, high + 4 * rim);
    g.fillStyle = "#1f9a72";
    g.fillRect(x - rim, y - rim, wide + 2 * rim, high + 2 * rim);
    if (block.wires) {
      const down = block.wires > 0.5 ? 1 : -1, from = down > 0 ? y + high : y, grown = clamp(age / 0.35);
      g.strokeStyle = "#3fd39c";
      g.lineWidth = Math.max(1, high * 0.022);
      for (let n = 0; n < 3; n++) {
        const x0 = x + wide * (0.2 + 0.22 * n);
        g.beginPath();
        g.moveTo(x0, from);
        g.lineTo(x0 - high * 0.3 * grown, from + down * high * 0.42 * grown);
        g.lineTo(x0 - high * (0.3 + 0.5 * block.wires) * grown, from + down * high * 0.42 * grown);
        g.stroke();
      }
    }
  }
  g.globalAlpha = 1;
  // The blocks' inside is clear of the glow, so that what's written shows.
  for (const block of blocks) if (t > block.at) g.clearRect(block.c * wide, block.r * high, wide, high);
  solid.putImageData(image, 0, 0);
  g.imageSmoothingEnabled = false;
  g.drawImage(pixels, 0, 0, w, h);
  const clip = (cells) => (cells.length ? `path("${cells.join("")}")` : "inset(100%)");
  before.style.clipPath = clip(waiting);
  after.style.clipPath = clip(written);
}
