// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// What the transitions drawn on a canvas share. They're for screens with room
// for detail; screens/transitions.py has the ones for small displays. Each
// frame depends only on the time, so a slow phone just draws fewer of them.

const SHARPEST = 2;             // canvas pixels to a CSS pixel, at most
const TOO_SLOW = 0.034;         // seconds a frame may take before using fewer

let sharpness = SHARPEST;
const pace = { last: 0, frames: 0, total: 0 };

// The same numbers every time, so each drop keeps its place between frames.
function randoms(seed) {
  return () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };
}

const clamp = (n) => Math.max(0, Math.min(1, n));
const smooth = (n) => { n = clamp(n); return n * n * (3 - 2 * n); };

function newCanvas(w, h) {
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w));
  c.height = Math.max(1, Math.round(h));
  return c;
}

// Show only the part of a card that a CSS gradient covers.
function setMask(card, value) {
  card.style.webkitMaskImage = card.style.maskImage = value;
}

// Size the canvas for the window and clear it. All drawing is in the canvas's
// own pixels, dpr of them to a CSS pixel.
function clearCanvas(canvas) {
  const now = performance.now() / 1000, took = now - pace.last;
  pace.last = now;
  if (took < 0.5 && sharpness > 1) {
    pace.total += took;
    if (++pace.frames === 15) {
      if (pace.total / 15 > TOO_SLOW) sharpness = 1;
      pace.frames = pace.total = 0;
    }
  }
  const dpr = Math.min(sharpness, devicePixelRatio || 1);
  const w = Math.round(innerWidth * dpr), h = Math.round(innerHeight * dpr);
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  const g = canvas.getContext("2d");
  g.clearRect(0, 0, w, h);
  return { g, w, h, dpr };
}
