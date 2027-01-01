// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";

const $ = (id) => document.getElementById(id);
const PLAY = "M7 4.5v15l12.5-7.5z", PAUSE = "M6 5h4v14H6zM14 5h4v14h-4z";
const NAME_LINES = 3;
const PREVIEW = location.pathname === "/preview";   // in a frame on the settings page

let state = null;       // the last message from the computer
let heard = 0;          // when it came, by performance.now()
let opening = null;     // {id, start, cards: [elements], ...} while one is known
let panelKey = "";

const seconds = () => performance.now() / 1000;
const setText = (el, text) => { if (el.textContent !== text) el.textContent = text; };
const show = (el, on) => { if (el.hidden === on) el.hidden = !on; };

// ------------------------------------------------------------- artwork

const measure = document.createElement("canvas").getContext("2d");

// The name in up to NAME_LINES lines, as large as fits.
function layOut(words, width, height) {
  let best = { size: 0, text: words.join(" ") };
  const family = getComputedStyle(document.body).fontFamily;
  measure.font = `900 100px ${family}`;
  const tryLines = (rest, lines) => {
    if (!rest.length) {
      const widest = Math.max(...lines.map((l) => measure.measureText(l).width));
      const size = Math.min(width / widest * 100, height / lines.length);
      if (size > best.size) best = { size, text: lines.join("\n") };
      return;
    }
    if (lines.length === NAME_LINES) return;
    for (let i = rest.length; i > 0; i--)
      tryLines(rest.slice(i), [...lines, rest.slice(0, i).join(" ")]);
  };
  tryLines(words, []);
  return best;
}

// An element for a picture or a name.
function artwork(art) {
  if (art.text) {
    const el = document.createElement("div");
    el.className = "name";
    if (art.color) el.style.color = art.color;
    if (art.edge) el.style.textShadow = [1, 2, 3, 4].map((i) => `${i * 0.012}em ${i * 0.012}em ${art.edge}`).join(",");
    return el;
  }
  const el = new Image();
  el.className = "art" + (art.pixels ? " pixels" : "") + (art.dark ? " dark" : "");
  el.alt = "";
  el.src = art.src;
  return el;
}

function fit(el, art, width, height) {
  if (art.text) {
    const { size, text } = layOut(art.text.split(" ").slice(0, 8), width, height);
    setText(el, text);
    el.style.fontSize = `${size}px`;
  } else {
    const w = Math.min(width, height * art.ratio);
    el.style.width = `${w}px`;
    el.style.height = `${w / art.ratio}px`;
  }
}

function drawPanel(art) {
  const panel = $("panel"), key = art ? JSON.stringify(art) : "";
  if (key !== panelKey) {
    panelKey = key;
    panel.replaceChildren(...(art ? [artwork(art)] : []));
  }
  if (art) fit(panel.firstChild, art, panel.clientWidth, panel.clientHeight);
}

// ------------------------------------------------------------- opening

// The transitions drawn on a canvas, each in a file of its own.
const EFFECTS = { rain: drawRain, lightning: drawLightning, blossoms: drawBlossoms,
                  kunai: drawKunaiThrow, web: drawWebbing, webbing: drawWebAlone, sand: drawSand,
                  speed: drawSpeed, beam: drawBeam, pullback: drawPullback, inscription: drawInscription,
                  katana: drawKatana, trunk: drawTrunk, montage: drawMontage, breath: drawBreath, gust: drawGust,
                  overwrite: drawOverwrite, slime: drawSlime };

function setOpening(o) {
  if (opening && o && opening.id === o.id) {
    Object.assign(opening, { ends: o.ends, length: o.length, slide: o.slide,
                             transition: o.transition });
    return;
  }
  for (const el of document.querySelectorAll(".card")) el.remove();
  clearPieces();
  opening = null;
  if (!o || o.age > o.ends[o.ends.length - 1] + o.slide) return;
  const cards = o.cards.map((art) => {
    const card = document.createElement("div");
    card.className = "card";
    card.append(artwork(art));
    $("opening").append(card);
    return card;
  });
  if (o.shout) {
    const words = document.createElement("div");
    words.className = "shout";
    words.textContent = o.shout;
    cards[0].append(words);
  }
  opening = { ...o, start: heard - o.age, art: o.cards, cards };
  fitOpening();
}

function fitOpening() {
  if (!opening) return;
  const words = opening.cards[0].querySelector(".shout"), below = words && opening.shout_at < 0;
  const size = words && Math.min(innerHeight * 0.17, innerWidth * 1.45 / words.textContent.length);
  const gap = innerWidth * 0.025, room = below ? size * 1.1 + gap : 0;       // for words under the picture
  opening.cards.forEach((card, i) => {
    card.firstChild.style.transform = "";
    fit(card.firstChild, opening.art[i], innerWidth * 0.9, innerHeight * 0.8 - (i ? 0 : room));
  });
  if (!words) return;
  words.style.fontSize = `${size}px`;
  const high = parseFloat(opening.cards[0].firstChild.style.height);        // it may be hidden, so it can't be measured
  opening.cards[0].style.paddingBottom = `${room}px`;
  if (below) words.style.top = `${(innerHeight - room + high) / 2 + gap}px`;
}

// Draw the moment t seconds into the opening. Returns false when it's over.
// Each frame depends only on t, so a slow phone just draws fewer of them.
function drawOpening(t) {
  const { ends, cards, transition, length, slide } = opening;
  const last = cards.length - 1;
  if (t >= ends[last] + slide) return false;
  let now = ends.findIndex((end) => t < end);
  const sliding = now < 0;
  if (sliding) now = last;
  const p = transition && now < last ? 1 - (ends[now] - t) / length : -1;
  cards.forEach((card, i) => {
    show(card, i === now || (p >= 0 && i === now + 1));
    card.style.transform = card.style.clipPath = "";
    setMask(card, "");
  });
  const words = cards[0].querySelector(".shout");
  if (words) {                  // it lands on the picture
    const since = opening.shout_at < 0 ? 1 : t - (ends[0] - length * (1 - opening.shout_at));
    show(words, since >= 0);
    words.style.transform = `translateX(-50%) rotate(-3deg) scale(${1 + 0.9 * (1 - clamp(since / 0.12)) ** 2})`;
  }
  const canvas = $("effects"), effect = p >= 0 && EFFECTS[transition];
  show(canvas, !!effect);
  if (effect !== drawKatana) clearPieces();
  if (p >= 0 && transition === "scroll") {
    cards[now].style.transform = `translateY(${-p * 105}%)`;
    cards[now + 1].style.transform = `translateY(${(1 - p) * 105}%)`;
  } else if (effect) {
    effect(canvas, cards[now], cards[now + 1], p * length, length);
  }

  const el = cards[last].firstChild, target = $("panel").firstChild;
  let shade = 1;
  if (sliding && target) {
    let q = (t - ends[last]) / slide;
    q = q * q * (3 - 2 * q);
    el.style.transform = "";
    const a = el.getBoundingClientRect(), b = target.getBoundingClientRect();
    const scale = 1 + (Math.min(b.width / a.width, b.height / a.height) - 1) * q;
    const x = (b.x + b.width / 2 - a.x - a.width / 2) * q + a.width * (1 - scale) / 2;
    const y = (b.y + b.height / 2 - a.y - a.height / 2) * q + a.height * (1 - scale) / 2;
    el.style.transform = `translate(${x}px, ${y}px) scale(${scale})`;
    el.style.opacity = Math.min(1, (1 - q) * 5);
    target.style.opacity = Math.max(0, 1 - (1 - q) * 5);
    shade = 1 - q;
  } else {
    el.style.opacity = "";
    if (target) target.style.opacity = 0;
  }
  $("opening").style.background = `rgba(0, 0, 0, ${shade})`;
  return true;
}

// ------------------------------------------------------------- the rest

function clockText(withSeconds) {
  const now = new Date(), two = (n) => String(n).padStart(2, "0");
  let hour = now.getHours(), end = "";
  if (state.clock.twelve_hour) {
    end = hour < 12 ? "AM" : "PM";
    hour = hour % 12 || 12;
  } else hour = two(hour);
  return [`${hour}:${two(now.getMinutes())}` + (withSeconds ? `:${two(now.getSeconds())}` : ""), end];
}

function duration(s) {
  if (s === null || s === undefined) return "--:--";
  s = Math.max(0, Math.floor(s));
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, two = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${two(m)}:${two(s % 60)}` : `${m}:${two(s % 60)}`;
}

function drawClock() {
  const [time, end] = clockText(state.clock.seconds), el = $("time");
  if (el.dataset.shown !== time + end) {
    el.dataset.shown = time + end;
    el.textContent = time;
    el.classList.toggle("twelve", !!end);
    if (end) {
      const small = document.createElement("small");
      small.textContent = end;
      el.append(small);
    }
  }
  setText($("date"), state.clock.date);
}

const known = (n) => n !== null && n !== undefined;
const gigabytes = (n) => { const g = n / 1024 ** 3; return g < 9.95 ? g.toFixed(1) : g.toFixed(0); };
function rate(n) {
  const units = ["KB/s", "MB/s", "GB/s"];
  let i = 0;
  for (n /= 1000; n >= 999.5 && i < 2; i++) n /= 1000;
  return `${n < 9.95 && i ? n.toFixed(1) : n.toFixed(0)} ${units[i]}`;
}

function drawStats() {
  const s = state.stats;
  setText($("statstime"), clockText(false).join(" "));
  setText($("statsdate"), state.clock.date);
  if (!s) return;
  const percent = (n) => (known(n) ? `${n}%` : "--");
  const warmth = (part) => (known(part.temp) ? `${part.temp}°${s.unit}` : "");
  const share = (m) => (known(m.used) && m.total ? `${gigabytes(m.used)} of ${Math.round(m.total / 1024 ** 3)} GB` : "");
  // name, the figure, beside it, how full the bar is (undefined: no bar)
  const tiles = [["Processor", percent(s.cpu.percent), warmth(s.cpu), s.cpu.percent]];
  if (s.gpu) tiles.push(["Graphics", percent(s.gpu.percent), [share(s.gpu), warmth(s.gpu)].filter(Boolean).join("\n"), s.gpu.percent]);
  if (s.memory) {
    const full = Math.round(s.memory.used / s.memory.total * 100);
    tiles.push(["Memory", `${full}%`, share(s.memory), full]);
  }
  tiles.push(["Network", s.network ? `↓ ${rate(s.network.down)}` : "--", s.network ? `↑ ${rate(s.network.up)}` : ""]);
  const box = $("tiles");
  while (box.children.length > tiles.length) box.lastChild.remove();
  tiles.forEach(([name, figure, beside, full], i) => {
    let tile = box.children[i];
    if (!tile) {
      tile = document.createElement("div");
      tile.className = "tile";
      tile.innerHTML = "<h2></h2><p><strong><b></b><small></small></strong><span></span></p><div class='meter'><i></i></div>";
      box.append(tile);
    }
    setText(tile.querySelector("h2"), name);
    const [number, unit] = figure.split(/ (?=[KMG]B)/), strong = tile.querySelector("strong");
    setText(strong.firstChild, number);
    setText(strong.lastChild, unit || "");
    setText(tile.querySelector("span"), beside);
    show(tile.querySelector(".meter"), full !== undefined);
    tile.classList.toggle("wide", full === undefined);
    tile.querySelector("i").style.width = `${Math.min(100, full || 0)}%`;
  });
}

// The G13's picture, for the 8-bit setting.
function drawPixels() {
  const { width, height, bits } = state.lcd, canvas = $("pixels");
  if (canvas.width !== width) canvas.width = width;
  if (canvas.height !== height) canvas.height = height;
  const packed = atob(bits), across = Math.ceil(width / 8), pen = canvas.getContext("2d");
  const img = pen.createImageData(width, height), out = new Uint32Array(img.data.buffer);
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++)
      out[y * width + x] = packed.charCodeAt(y * across + (x >> 3)) & 128 >> (x & 7) ? 0xffffffff : 0xff000000;
  pen.putImageData(img, 0, 0);
  // A whole number of the screen's own pixels for each, so they're all the same size.
  const box = getComputedStyle($("shift")), dots = devicePixelRatio || 1;
  const room = innerWidth - parseFloat(box.paddingLeft) - parseFloat(box.paddingRight);
  const scale = Math.max(1, Math.floor(Math.min(room / width, innerHeight * 0.9 / height) * dots)) / dots;
  canvas.style.width = `${width * scale}px`;
  canvas.style.height = `${height * scale}px`;
  show($("controls"), !!state.media);
  $("controls").classList.toggle("away", state.busy);
  if (state.media) $("playicon").setAttribute("d", state.media.status === "Playing" ? PAUSE : PLAY);
}

function drawPlaying() {
  const m = state.media;
  setText($("corner"), clockText(false)[0]);
  setText($("title"), m ? m.title : state.note || "Nothing playing");
  show($("bar"), !!m && !m.game);
  show($("times"), !!m);
  show($("controls"), !!m && !m.game && !m.download);
  show($("facts"), !!m && !!m.facts);
  if (!m) return;
  setText($("facts"), m.facts || "");
  if (m.download) {
    setText($("elapsed"), m.download);
    setText($("left"), "");
    $("fill").style.width = `${(m.share || 0) * 100}%`;
    return;
  }
  let position = m.position;
  if (position !== null && m.status === "Playing") position += seconds() - heard;
  if (m.length) position = position === null ? null : Math.min(position, m.length);
  setText($("elapsed"), m.game ? `${duration(position)} played` : `${duration(position)} / ${duration(m.length)}`);
  setText($("left"), m.length && position !== null ? `-${duration(m.length - position)}` : "");
  $("fill").style.width = m.length && position !== null ? `${position / m.length * 100}%` : "0";
  $("playicon").setAttribute("d", m.status === "Playing" ? PAUSE : PLAY);
}

const NOTICE_ICONS = {
  achievement: "M24 4H76V14H96C96 36 88 48 71 51 67 58 62 62 56 64V80H74V96H26V80H44V64C38 62 33 58 29 51 12 48 4 36 4 14H24ZM24 23H13C14 33 18 39 25 41ZM76 23V41C82 39 86 33 87 23Z",
  ready: "M18 4L94 50 18 96Z",
  back: "M50 3A47 47 0 1 1 50 97 47 47 0 1 1 50 3ZM50 14A36 36 0 1 0 50 86 36 36 0 1 0 50 14ZM45 24H55V48L74 59 69 67 45 54Z",
};
let noticeShown = 0;

// An announcement, over everything but an opening.
function drawNotice(hidden) {
  const n = state.notice, el = $("notice");
  const on = !!n && !hidden && n.age + seconds() - heard < n.length;
  if (on && noticeShown !== n.id) {
    noticeShown = n.id;
    el.className = n.kind;
    $("noticeicon").setAttribute("d", NOTICE_ICONS[n.kind] || "");
    setText(el.querySelector("h2"), n.head);
    setText(el.querySelector("strong"), n.text);
    setText(el.querySelector("p"), n.note);
  }
  show(el, on);
}

function frame() {
  let busy = false;
  if (state && !state.lcd) {
    const playing = state.screen === "nowplaying";
    show($("clock"), state.screen === "clock");
    show($("stats"), state.screen === "stats");
    show($("playing"), playing);
    if (playing) drawPlaying(); else if (state.screen === "stats") drawStats(); else drawClock();
    if (opening && playing && state.media) {        // even if paused: the player may be loading
      busy = drawOpening(seconds() - opening.start);
      if (!busy) setOpening(null);
    }
    show($("opening"), busy);
    drawNotice(busy);
    const target = $("panel").firstChild;
    if (!busy && target) target.style.opacity = "";
  }
  // Every frame while something moves; otherwise a few times a second.
  if (busy) requestAnimationFrame(frame);
  else setTimeout(() => requestAnimationFrame(frame), 200);
}

function resize() {
  if (state && state.lcd) return drawPixels();
  if (state && state.media) drawPanel(state.media.panel);
  fitOpening();
}

function take(message) {
  state = message;
  heard = seconds();
  const low = !!state.lcd;
  show($("lcd"), low);
  if (low) {
    if (!$("lcd").contains($("controls"))) $("lcd").append($("controls"));
    for (const id of ["clock", "stats", "playing", "opening", "notice"]) show($(id), false);
    drawPixels();
  } else {
    if ($("lcd").contains($("controls"))) $("times").after($("controls"));
    $("controls").classList.remove("away");
    show($("playing"), state.screen === "nowplaying");
  }
  drawPanel(state.media && state.media.panel);
  setOpening(state.opening);
  if (state.code) {
    if ($("codeimage").getAttribute("src") !== state.code.src) $("codeimage").src = state.code.src;
    setText($("codeaddress"), state.code.address);
  }
  show($("code"), !!state.code);
}

async function preview() {
  const r = await fetch("/preview.json" + location.search), data = await r.json();
  if (!r.ok) return;
  take(data.show);
  // For the settings page's countdown: how far into the opening this is.
  const start = heard - (state.opening ? state.opening.age : 0);
  window.previewTime = () => seconds() - start;
}

// The computer sends something at least every 10 seconds. A connection can also
// die without either end noticing, so silence counts as losing it.
const SILENCE = 25, CHECK_IN = 10;
const PAGE = Array.from(crypto.getRandomValues(new Uint8Array(8)), (n) => n.toString(16).padStart(2, "0")).join("");
let events = null, tried = 0, lostAt = 0;

function listen() {
  if (events) events.close();
  tried = seconds();
  events = new EventSource("/events");
  events.onmessage = (e) => {
    lostAt = 0;
    show($("offline"), false);
    const before = state && state.version;
    const message = JSON.parse(e.data);
    if (before && before !== message.version) return location.reload();   // super13 was updated
    take(message);
  };
  events.onopen = () => checkIn(false);     // it may have restarted and forgotten this page
  events.onerror = () => { lostAt = lostAt || seconds(); };
}

function watch() {
  const now = seconds(), quiet = now - Math.max(heard, tried);
  if (quiet > SILENCE) lostAt = lostAt || now;
  // The browser waits longer after each failure, so don't leave retrying to it.
  if (quiet > SILENCE || (lostAt && now - tried > 3)) listen();
  // A restart takes a few seconds, which isn't worth a message.
  if (lostAt && now - lostAt > 6) {
    setText($("tried"), location.host);
    show($("offline"), true);
  }
}

function checkIn(leaving) {
  fetch("/open", { method: "POST", headers: { "X-Super13": "1" }, keepalive: true,
                   body: JSON.stringify({ page: PAGE, leaving }) }).catch(() => {});
}

// Only pages opened securely, or from the device itself, may keep the screen on.
async function stayAwake() {
  try {
    if (document.visibilityState === "visible") await navigator.wakeLock.request("screen");
  } catch { /* not allowed here: the phone's own screen timeout applies */ }
}

document.addEventListener("click", (e) => {
  if (PREVIEW) return;
  const button = e.target.closest("button");
  if (button) {
    fetch("/control", { method: "POST", headers: { "X-Super13": "1" },
                        body: JSON.stringify({ action: button.dataset.action }) }).catch(() => {});
    return;
  }
  stayAwake();
  if (document.fullscreenElement) document.exitFullscreen();
  else if (document.documentElement.requestFullscreen)
    document.documentElement.requestFullscreen().catch(() => {});
});
document.addEventListener("visibilitychange", () => {
  if (PREVIEW || document.hidden) return;
  stayAwake();
  checkIn(false);
  if (seconds() - heard > 12) listen();     // the phone was asleep
});
addEventListener("resize", resize);

// Move everything slightly each minute, so nothing burns in on an OLED screen.
setInterval(() => {
  const step = Math.floor(Date.now() / 60000);
  $("shift").style.transform = `translate(${step % 5 - 2}px, ${Math.floor(step / 5) % 5 - 2}px)`;
}, 5000);

if (PREVIEW) preview();
else {
  stayAwake();
  listen();
  checkIn(false);
  setInterval(watch, 1000);
  setInterval(() => { if (!document.hidden) checkIn(false); }, CHECK_IN * 1000);
  addEventListener("pagehide", () => checkIn(true));
}
frame();
