// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

// The web transition: a masked hero swings in, drops into a crouch and fires a
// web that covers the old picture. It tears open on the new one. The times
// match those in screens/transitions.py.

const SWUNG = 0.17, HUNG = 0.25;    // when the hero is at the middle, and drops
const LANDED = 0.31, SHOT = 0.45;   // when they're in a crouch, and fire
const STUCK = 0.5, SPUN = 0.67;     // when the web hits, and covers everything
const TORN = [0.76, 0.97];          // when it's torn open
const SPOKES = 17, RINGS = 10;

// Each pose, with its size and where 0, 0 is in it.
const pose = (name, w, h, x, y) => {
  const image = new Image();
  image.src = `/${name}.svg`;
  return { image, w, h, x, y };
};
const LEAP = pose("hero-leap", 446, 402, 236, 212), CROUCH = pose("hero-shoot", 430, 296, 196, 134);

let den = null;                     // what's worked out once for each size

function spin(before, w, h) {
  const next = randoms(1962), reach = Math.hypot(w, h) / 2 * 1.2;
  const s = Math.min(w / 446, h / 402) * 0.8;
  // Drawn once at the size it's needed: an SVG is slow to draw every frame.
  const sprite = (p) => {
    const c = newCanvas(p.w * s, p.h * s), g = c.getContext("2d");
    const ready = p.image.complete && p.image.naturalWidth > 0;
    if (ready) g.drawImage(p.image, 0, 0, c.width, c.height);
    return { ...p, ready, drawn: c };
  };
  const spokes = Array.from({ length: SPOKES }, (_, i) => {
    const way = Math.PI * 2 * (i + (next() - 0.5) * 0.44) / SPOKES;
    return { x: Math.cos(way), y: Math.sin(way), way, late: next() * 0.12, sway: next() * 6.3,
             far: Array.from({ length: RINGS + 1 }, (_, k) =>
               reach * ((k + (k && k < RINGS ? (next() - 0.5) * 0.3 : 0)) / RINGS) ** 1.2) };
  });
  return { before, w, h, s, reach, spokes, leap: sprite(LEAP), crouch: sprite(CROUCH),
           dust: Array.from({ length: 26 }, () => ({ side: next() < 0.5 ? -1 : 1, far: next(), size: 0.4 + next(), up: next() })) };
}

// Silk: dark around it so that it shows on anything, then pale, then a shine.
function silk(g, path, s, shine) {
  g.lineCap = g.lineJoin = "round";
  for (const [color, wide] of [["rgba(4, 6, 12, .6)", 7.5], ["#b9c6d8", 3.6], ["#ffffff", 1.7]]) {
    g.strokeStyle = color;
    g.lineWidth = wide * s * shine;
    g.stroke(path);
  }
}

function drawHero(g, p, x, y, s, turn = 0, wide = 1, high = 1) {
  if (!p.ready) return;
  g.save();
  g.translate(x, y);
  g.rotate(turn);
  g.scale(wide, high);
  g.drawImage(p.drawn, -p.x * s, -p.y * s);
  g.restore();
}

// The web between two distances from the middle, trembling by shake.
function threads(inner, outer, shake, t) {
  const { spokes, w, h } = den, path = new Path2D(), x0 = w / 2, y0 = h / 2;
  const at = (spoke, r) => {
    const off = shake * Math.sin(t * 34 + spoke.sway + r * 0.01);
    return [x0 + spoke.x * r - spoke.y * off, y0 + spoke.y * r + spoke.x * off];
  };
  spokes.forEach((a, i) => {
    const b = spokes[(i + 1) % SPOKES], front = outer * (1 - a.late), end = Math.min(front, a.far[RINGS]);
    if (inner < end) {
      const [x, y] = at(a, inner);
      if (inner > 0) {              // the torn end curls back
        const curl = 26 * den.s * Math.sin(a.sway + t * 9);
        path.moveTo(x - a.y * curl, y + a.x * curl);
        path.quadraticCurveTo(x, y, ...at(a, Math.min(end, inner + 60 * den.s)));
      } else path.moveTo(x, y);
      path.lineTo(...at(a, end));
    }
    for (let k = 1; k <= RINGS; k++) {
      const p = a.far[k], q = b.far[k];
      if (Math.min(p, q) <= inner) continue;
      const drawn = clamp((outer - Math.max(p, q)) / (den.reach * 0.1) + 0.0001);
      if (drawn <= 0.001) continue;
      const [ax, ay] = at(a, p), [bx, by] = at(b, q);       // it sags towards the middle
      const cx = (ax + bx) / 2 * 0.76 + x0 * 0.24, cy = (ay + by) / 2 * 0.76 + y0 * 0.24;
      // Part of the curve, while it's being spun.
      const mx = ax + (cx - ax) * drawn, my = ay + (cy - ay) * drawn;
      const nx = cx + (bx - cx) * drawn, ny = cy + (by - cy) * drawn;
      path.moveTo(ax, ay);
      path.quadraticCurveTo(mx, my, mx + (nx - mx) * drawn, my + (ny - my) * drawn);
    }
  });
  return path;
}

// The outline of a hole torn that far from the middle.
function hole(far) {
  const { spokes, w, h } = den, points = [];
  spokes.forEach((a, i) => {
    const b = spokes[(i + 1) % SPOKES], gap = (b.way - a.way + Math.PI * 2) % (Math.PI * 2);
    for (const [part, r] of [[0, 0.88], [0.3, 1.03], [0.5, 1.09], [0.7, 1.03]]) {
      const way = a.way + gap * part;
      points.push([w / 2 + Math.cos(way) * far * r, h / 2 + Math.sin(way) * far * r]);
    }
  });
  return points;
}

// The webbing transition: only the part from when the web hits.
const drawWebAlone = (canvas, before, after, t, length) => drawWebbing(canvas, before, after, t, length, true);

// Draw the moment t seconds into it. It's length seconds long.
function drawWebbing(canvas, before, after, t, length, alone = false) {
  const { g, w, h, dpr } = clearCanvas(canvas), p = alone ? STUCK + (1 - STUCK) * clamp(t / length) : clamp(t / length);
  const loaded = LEAP.image.complete && CROUCH.image.complete;
  if (!den || den.before !== before || den.w !== w || den.h !== h || (loaded && !den.loaded)) {
    den = spin(before, w, h);
    den.loaded = loaded;
  }
  const { s, reach } = den, x0 = w / 2, y0 = h / 2;
  const torn = clamp((p - TORN[0]) / (TORN[1] - TORN[0])) ** 1.7;
  const spun = 1 - (1 - clamp((p - STUCK) / (SPUN - STUCK))) ** 1.6;

  // The new picture shows only through the hole, and the hero only around it.
  setMask(after, torn > 0 ? "" : "linear-gradient(transparent, transparent)");
  if (torn >= 1) return setMask(before, "linear-gradient(transparent, transparent)");
  // The old one dims as the hero lands, so that they stand out.
  const dimmed = alone ? 0.35 * spun : 0.68 * smooth((p - HUNG) / (LANDED + 0.03 - HUNG));
  const dim = `rgba(0, 0, 0, ${1 - dimmed})`;
  setMask(before, `linear-gradient(${dim}, ${dim})`);
  g.save();
  if (torn > 0) {
    const points = hole(torn * reach);
    after.style.clipPath = `polygon(${points.map(([x, y]) => `${x / dpr}px ${y / dpr}px`).join(",")})`;
    const edge = points.map(([x, y]) => `${(x / dpr).toFixed(1)} ${(y / dpr).toFixed(1)}`).join("L");
    before.style.clipPath = `path(evenodd, "M0 0H${w / dpr}V${h / dpr}H0ZM${edge}Z")`;
    const around = new Path2D();
    around.rect(0, 0, w, h);
    points.forEach(([x, y], i) => (i ? around.lineTo(x, y) : around.moveTo(x, y)));
    around.closePath();
    g.clip(around, "evenodd");
  }

  const sinceLanded = (p - LANDED) * length, ground = y0 + 10 * s;
  if (alone) {
    // Nobody to draw.
  } else if (p < LANDED) {
    let x = x0, y = y0 - 0.03 * h, turn = 0, size = 1;
    if (p < SWUNG) {                // in from the top right, towards us
      const left = (1 - p / SWUNG) ** 1.6;
      x += 0.75 * left * w;
      y += (-0.95 * left + 0.5 * left * (1 - left)) * h;
      turn = 0.55 * left;
      size = 1 - 0.45 * left;
    } else if (p < HUNG) y -= Math.sin((p - SWUNG) / (HUNG - SWUNG) * Math.PI) * 0.02 * h;
    else y += ((p - HUNG) / (LANDED - HUNG)) ** 2 * 0.07 * h;
    // The thread they swing on, let go of at the middle.
    const free = clamp((p - SWUNG) / 0.05), away = [Math.cos(turn), Math.sin(turn)];
    if (free < 1) {
      const hx = x + (172 * away[0] + 186 * away[1]) * s * size, hy = y + (172 * away[1] - 186 * away[0]) * s * size;
      const line = new Path2D();
      line.moveTo(hx + 40 * s * free, hy - 60 * s * free);
      line.quadraticCurveTo(hx + (20 + 90 * free) * s, hy / 2 - 40 * s, x0 + w * 0.2, -40 * s);
      g.globalAlpha = 1 - free;
      silk(g, line, s, 1);
      g.globalAlpha = 1;
    }
    drawHero(g, den.leap, x, y, s, turn, size, size);
  } else {
    // A squash on landing, and a kick back from the shot.
    const give = Math.exp(-sinceLanded * 9) * Math.cos(sinceLanded * 20) * 0.16;
    const kick = p > SHOT ? Math.exp(-(p - SHOT) * length * 8) * 8 * s : 0;
    if (sinceLanded < 0.7) {
      const age = sinceLanded / 0.7;
      g.fillStyle = "#aab6c8";
      for (const d of den.dust) {
        g.globalAlpha = 0.4 * (1 - age) ** 1.5;
        g.beginPath();
        g.arc(x0 + d.side * (50 + d.far * 170 + (60 + 130 * d.far) * Math.sqrt(age)) * s,
              ground + (142 - d.up * 60 * age) * s, (5 + 20 * age) * d.size * s, 0, 7);
        g.fill();
      }
      g.globalAlpha = 1;
    }
    drawHero(g, den.crouch, x0 + kick, ground + 150 * s * give, s, 0, 1 + give * 0.6, 1 - give);
  }

  if (!alone && p >= SHOT && p < STUCK + 0.03) {      // the shot, coming at us
    const age = clamp((p - SHOT) / (STUCK - SHOT)), gone = clamp((p - STUCK) / 0.03);
    const hx = x0 - 126 * s, hy = ground - 92 * s, x = hx + (x0 - hx) * age, y = hy + (y0 - hy) * age;
    const line = new Path2D(), r = (6 + 46 * age * age) * s;
    line.moveTo(hx, hy);
    for (let i = 1; i <= 24; i++) {
      const q = i / 24, wave = Math.sin(q * 16 - t * 40) * 7 * s * q * (1 - q) * 4;
      line.lineTo(hx + (x - hx) * q, hy + (y - hy) * q + wave);
    }
    g.globalAlpha = 1 - gone;
    silk(g, line, s, 1 + age);
    const blob = new Path2D();
    for (let i = 0; i <= 40; i++) {
      const way = i / 40 * Math.PI * 2, bump = r * (1 + 0.28 * Math.sin(way * 7 + t * 20)) * (1 + gone);
      blob.lineTo(x + Math.cos(way) * bump, y + Math.sin(way) * bump);
    }
    g.fillStyle = "#e8eef7";
    g.fill(blob);
    silk(g, blob, s, 0.8);
    g.globalAlpha = 1;
  }

  if (spun > 0) {
    const shake = (Math.exp(-(p - STUCK) * length * 3) * 9 + (torn > 0 ? 6 : 0)) * s;
    g.fillStyle = `rgba(214, 226, 244, ${0.13 * spun})`;    // a haze of finer threads
    g.beginPath();
    g.arc(x0, y0, spun * reach, 0, 7);
    g.fill();
    silk(g, threads(torn * reach, spun * reach * 1.13, shake, t), s, 1.15);
  }
  g.restore();
}
