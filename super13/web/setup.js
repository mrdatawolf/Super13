// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";
const $ = (id) => document.getElementById(id);
const LIGHTING = { spectrum: "Spectrum (all colors in turn)", wave: "Wave", color: "One color", off: "Off" };
const LIGHTS = { razer: "keyboard", redragon: "mouse" };     // no pictures; and their usual names
const KINDS = { g13: "Logitech G13", web: "Phone or tablet", arduino: "Arduino screen", razer: "Razer keyboard", redragon: "Redragon mouse", file: "Picture file" };
const SCREENS = { auto: "Automatic", clock: "Clock", nowplaying: "Now playing", stats: "PC stats" };
const IDLE = { clock: "Clock", stats: "PC stats", both: "Clock and PC stats in turn" };
let finished = false, hide = 0, lowRes = false, onDisplays = false;

function make(tag, text, props) {
  const e = Object.assign(document.createElement(tag), props);
  if (text) e.textContent = text;
  return e;
}

function say(text, bad) {
  clearTimeout(hide);
  $("message").textContent = text;
  $("message").className = bad ? "bad" : "";
  $("message").hidden = !text;
  if (text && !bad) hide = setTimeout(() => { $("message").hidden = true; }, 2000);
}

async function ask(changes, path = "/settings") {
  const r = await fetch(path, changes && {
    method: "POST", headers: { "X-Super13": "1" }, body: JSON.stringify(changes) });
  if (r.status === 403) throw new Error("The settings page has been turned off. To turn it on, run “super13 settings on” on the computer.");
  const data = await r.json();
  if (!r.ok) throw new Error(data.error);
  return data;
}

function problem(e) {
  say(e instanceof TypeError ? "Can’t reach Super13. Is it running?" : e.message, true);
}

async function save(changes) {
  try {
    const data = await ask(changes);
    if (String(data.port) !== (location.port || "80")) {
      finished = true;
      say(`Moving to port ${data.port}…`);
      setTimeout(() => { location.href = `http://${location.hostname}:${data.port}/setup`; }, 2500);
      return;
    }
    draw(data);
    if (changes.modules) await drawModules();
    say("Saved");
  } catch (e) {
    problem(e);
    refresh(true);      // put back what's really set
    if (changes.modules) drawModules().catch(() => {});
  }
}

function drawDisplays(s) {
  const box = $("displays");
  const names = JSON.stringify(s.displays.map((d) => d.name));
  if (box.dataset.names !== names) {
    box.dataset.names = names;
    box.replaceChildren(...s.displays.map((d) => {
      const row = make("div", "", { className: "row" });
      const label = make("span", KINDS[d.type] || d.type);
      if (d.name !== d.type && !(d.type === "web" && d.name === "phone") && d.name !== LIGHTS[d.type]) label.append(` (${d.name})`);
      label.append(make("span", "", { className: "status" }));
      const screen = make("select", "", { ariaLabel: `What the ${KINDS[d.type] || d.name} shows` });
      screen.append(...s.screens.map((n) => make("option", SCREENS[n] || n, { value: n })));
      screen.onchange = () => save({ displays: { [d.name]: { screen: screen.value } } });
      const on = make("input", "", { type: "checkbox", ariaLabel: `Use the ${KINDS[d.type] || d.name}` });
      on.onchange = () => save({ displays: { [d.name]: { enabled: on.checked } } });
      const controls = make("div", "", { className: "controls" });
      screen.hidden = d.type in LIGHTS;
      controls.append(screen, on);
      row.append(label, controls);
      const idle = make("select", "", { className: "idle" });
      idle.append(...Object.entries(IDLE).map(([value, text]) => make("option", text, { value })));
      idle.onchange = () => save({ displays: { [d.name]: { idle: idle.value } } });
      const sub = make("label", "", { className: "row sub" });
      sub.append(make("span", "When nothing is playing"), idle);
      const both = make("div");
      both.append(row, sub);
      if (d.type === "redragon") {
        both.append(make("p", "Changes its light only, for the first 3 easter eggs of the day. The mouse saves each change in its own memory, which can only be written so many times.", { className: "note" }));
      }
      if (d.type === "razer") {
        const after = make("select", "", { className: "after" });
        after.append(...Object.entries(LIGHTING).map(([value, text]) => make("option", text, { value })));
        const color = make("input", "", { type: "color", className: "color", value: "#ff8800", ariaLabel: "Color of the lights" });
        const saveAfter = () => save({ displays: { [d.name]: { after: after.value === "color" ? color.value : after.value } } });
        after.onchange = color.onchange = saveAfter;
        const lighting = make("div", "", { className: "row sub" });
        const controls = make("div", "", { className: "controls" });
        controls.append(color, after);
        after.ariaLabel = "Lighting after an easter egg";
        lighting.append(make("span", "Lighting after an easter egg"), controls);
        both.append(lighting);
      }
      if (d.type === "g13") {
        const light = make("input", "", { type: "number", min: 0, max: 255, step: 1, className: "light" });
        // Left empty, it goes back to the usual brightness.
        light.onchange = () => save({ displays: { [d.name]: { brightness: light.value === "" ? 60 : Number(light.value) } } });
        const bright = make("label", "", { className: "row sub" });
        bright.append(make("span", "Brighten to this for easter eggs, up to 255 (0 for never)"), light);
        const dim = make("input", "", { type: "checkbox", className: "dim" });
        dim.onchange = () => save({ displays: { [d.name]: { dim_again: dim.checked } } });
        const again = make("label", "", { className: "row sub" });
        again.append(make("span", "Dim it again after the easter egg"), dim);
        both.append(bright, again);
      }
      return both;
    }));
  }
  s.displays.forEach((d, i) => {
    const row = box.children[i], [screen, on] = row.querySelector(".controls").children;
    const status = row.querySelector(".status");
    const idle = row.querySelector(".idle");
    if (document.activeElement !== screen) screen.value = d.screen;
    if (document.activeElement !== idle) idle.value = d.idle;
    idle.parentNode.hidden = d.type in LIGHTS || d.screen !== "auto" || !d.enabled;
    on.checked = d.enabled;
    const after = row.querySelector(".after"), color = row.querySelector(".color");
    if (after) {
      const own = d.after.startsWith("#");
      if (document.activeElement !== after) after.value = own ? "color" : d.after;
      if (own && document.activeElement !== color) color.value = d.after;
      color.hidden = !own;
      after.closest(".row").hidden = !d.enabled;
    }
    const light = row.querySelector(".light");
    if (light) {
      if (document.activeElement !== light) light.value = d.brightness;
      light.parentNode.hidden = !d.enabled;
      const dim = row.querySelector(".dim");
      dim.checked = d.dim_again;
      dim.parentNode.hidden = !d.enabled || !d.brightness;
    }
    const text = d.enabled && d.status === "Off" ? "Starting" : d.status;
    if (status.dataset.text !== text + s.address) {
      status.dataset.text = text + s.address;
      status.replaceChildren(text);
      if (d.type === "web" && d.enabled) {
        const code = make("button", "Show QR code", { className: "link" });
        code.onclick = () => {
          $("qrcode").src = "/qr.svg?" + Date.now();    // the address can change
          $("qraddress").textContent = s.address;
          $("qr").showModal();
        };
        status.append(make("br"), "Open ", make("a", s.address, { href: s.address, target: "_blank" }), " · ", code);
      }
    }
  });
}

function draw(s, force) {
  lowRes = s.eight_bit;
  onDisplays = s.preview_on_displays;
  $("form").hidden = false;
  $("heading").textContent = s.first_run ? "Welcome to Super13" : "Super13 settings";
  $("intro").textContent = (s.first_run ? "Choose how you’d like it set up. " : "") + "Changes are saved as you make them.";
  $("done").textContent = s.first_run ? "Finish setup" : "Turn off this page";
  $("about").textContent = `Super13 ${s.version}. Settings are kept in ${s.path}`;
  drawDisplays(s);
  $("usbstatus").textContent = !s.usb.enabled ? "" : s.usb_status === "Off" ? "Starting" : s.usb_status;
  const dates = document.querySelector("[data-set='clock.date_format']");
  if (dates.options.length !== s.date_formats.length)
    dates.replaceChildren(...s.date_formats.map(([value, text]) => make("option", text, { value })));
  for (const e of document.querySelectorAll("[data-set]")) {
    if (e === document.activeElement && e.type !== "checkbox" && !force) continue;     // being typed in
    const value = e.dataset.set.split(".").reduce((o, k) => o[k], s);
    if (e.type === "checkbox") e.checked = value; else e.value = value;
  }
  if (s.problems.length) say(`The settings file has a problem: ${s.problems[0]}`, true);
}

// ------------------------------------------------------------- easter eggs

let asked = null, sending = Promise.resolve();      // what's previewed, and messages about it to the displays
let previewing = "", picture = "";      // the preview's query, and its G13 picture
let started = 0;        // when that picture began, by performance.now()

async function drawModules() {
  const s = await ask(null, "/modules"), off = [];
  const inside = (m, list) => list.some((l) => m.label.startsWith(l + "/"));
  $("modules").replaceChildren(...s.modules.map((m) => {
    const parentOff = inside(m, off), used = m.enabled && !parentOff;
    if (!m.enabled) off.push(m.label);
    const depth = m.label.split("/").length, name = m.label.split("/").pop();
    const row = make("div", "", { className: `row${depth > 1 ? " inside" : ""}${used ? "" : " off"}` });
    const label = make("span", name), more = m.matches.length - 3;
    label.append(make("small", parentOff ? `Off, because ${m.label.slice(0, m.label.lastIndexOf("/"))} is off`
      : `For ${m.matches.slice(0, 3).join(", ")}${more > 0 ? ` and ${more} more` : ""}`));
    const time = make("input", "", { type: "number", min: 0, max: 60, step: "any", placeholder: m.seconds,
      value: m.own_seconds || "", ariaLabel: `Seconds for each ${name} picture` });
    time.onchange = () => save({ modules: { [m.label]: { splash_seconds: Number(time.value) } } });
    const play = make("button", "Preview", { className: "small", ariaLabel: `Preview ${name}` });
    play.onclick = () => openPreview({ module: m.label });
    const on = make("input", "", { type: "checkbox", checked: m.enabled, ariaLabel: `Use ${name}` });
    on.onchange = () => save({ modules: { [m.label]: { enabled: on.checked } } });
    const controls = make("div", "", { className: "controls" });
    controls.append(time, play, on);
    row.append(label, controls);
    return row;
  }), ...s.problems.map((p) => make("p", p, { className: "note bad" })));
  $("eggfolder").textContent = (s.modules.length ? "To add more, put their folders in " : "None yet. To add some, put their folders in ") + s.folder;
}

// ---- modules to and from a file

async function importModules(file, replace) {
  const box = $("imported");
  const tell = (lines, bad) => {
    box.hidden = false;
    box.classList.toggle("bad", !!bad);
    box.replaceChildren(...lines.map((l) => make("p", l)));
  };
  tell([`Adding ${file.name}…`]);
  $("import").disabled = true;
  try {
    const r = await fetch("/modules.zip" + (replace ? "?replace=1" : ""),
                          { method: "POST", headers: { "X-Super13": "1" }, body: file });
    const told = await r.json();
    if (!r.ok) return tell([told.error], true);
    const lines = [], list = (names) => names.join(", ");
    if (told.added.length) lines.push(`Added: ${list(told.added)}`);
    if (told.replaced.length) lines.push(`Replaced: ${list(told.replaced)}. Your old ones are in ${told.old}`);
    if (told.same.length) lines.push(`Already here: ${list(told.same)}`);
    if (told.kept.length) lines.push(`Not changed, as you have different ones with these names: ${list(told.kept)}`);
    tell([...lines, ...told.problems], told.problems.length);
    if (told.kept.length) {
      const again = make("button", "Replace mine with these", { className: "small" });
      again.onclick = () => importModules(file, true);
      box.append(again);
    }
    await drawModules();
  } catch { tell(["Couldn’t send the file. Is super13 still running?"], true); }
  finally { $("import").disabled = false; }
}

$("export").onclick = () => { location.href = "/modules.zip"; };
$("import").onclick = () => $("importfile").click();
$("importfile").onchange = () => {
  const [file] = $("importfile").files;
  if (file) importModules(file, false);
  $("importfile").value = "";       // so that the same file can be picked again
};

async function openPreview(what) {
  const query = "?" + new URLSearchParams(what);
  try {
    const found = await ask(null, "/preview.json" + query);
    $("previewname").textContent = found.module;
    $("previewtitle").textContent = `Playing “${found.title}”`;
    setSteps(found.show.opening);
  } catch (e) { return problem(e); }
  say("");
  previewing = query;
  asked = what;
  $("alsoon").hidden = true;
  picture = "";
  started = 0;
  $("phonename").hidden = $("onphone").hidden = lowRes;     // it would look the same
  $("g13name").textContent = lowRes ? "Every display" : "G13";
  if (!$("preview").open) $("preview").showModal();
  requestAnimationFrame(countDown);
  $("ong13").textContent = "Drawing…";
  blank();
  try {
    const r = await fetch("/preview.gif" + query);
    if (!r.ok) throw new Error();
    const blob = await r.blob();
    if (previewing !== query) return;       // closed or changed meanwhile
    picture = blob;
    play();
  } catch { if (previewing === query) $("ong13").textContent = "Couldn’t draw this one"; }
}

// ---- the countdown: a still picture shouldn't look like something is stuck

let steps = [];         // {end, seconds, text(seconds left)} for each part of the opening
const CHANGES = { scroll: ["scrolls away", "Scrolling"], rain: ["the rain starts", "Rain, then a wipe"],
                  lightning: ["the lightning starts", "Lightning"],
                  blossoms: ["the blossoms fall", "Cherry blossoms"],
                  kunai: ["the kunai is thrown", "Kunai"],
                  web: ["the hero leaps in", "Web"],
                  webbing: ["the web spins", "Web"],
                  sand: ["the sandstorm comes", "Sandstorm"],
                  speed: ["the car arrives", "Car"],
                  beam: ["it beams up", "Transporter beam"],
                  pullback: ["it pulls back", "Pulling back"],
                  inscription: ["the writing starts", "Letters of fire"],
                  katana: ["someone looks in", "Swordsman"],
                  trunk: ["the trunk slams", "In the trunk"],
                  montage: ["the trip starts", "Travel montage"],
                  breath: ["the footsteps start", "Atomic breath"],
                  gust: ["the breeze starts", "Gust of wind"],
                  overwrite: ["it's written over", "Terminal"],
                  slime: ["the ghost flies in", "Slimed"] };

function setSteps(o) {
  steps = [];
  let from = 0;
  const add = (end, text) => {
    if (end > from) steps.push({ end, seconds: end - from, text });
    from = Math.max(from, end);
  };
  if (o) o.ends.forEach((end, i) => {
    const last = i === o.ends.length - 1, moves = !last && o.transition ? o.length : 0;
    const [soon, now] = CHANGES[o.transition] || ["it changes", "Changing"];
    const next = !last ? (moves ? soon : "the next picture") : o.slide ? "it moves into place" : "the normal layout";
    add(end - moves, (n) => `Picture ${i + 1} of ${o.ends.length}: ${next} in ${n}`);
    add(end, (n) => `${now}: ${n} left`);
  });
  if (o) add(from + o.slide, (n) => `Moving into place: ${n} left`);
  $("steps").replaceChildren(...steps.map((s) => {
    const part = make("div");
    part.style.flexGrow = s.seconds;
    part.append(make("i"));
    return part;
  }));
  $("step").textContent = "Getting ready…";
  $("remaining").textContent = "";
}

function countDown() {
  if (!$("preview").open) return;
  requestAnimationFrame(countDown);
  const frame = $("onphone").contentWindow, total = steps.length ? steps[steps.length - 1].end : 0;
  if (lowRes ? !started : !frame || !frame.previewTime) return;
  const t = lowRes ? (performance.now() - started) / 1000 : frame.previewTime(), n = (s) => `${Math.ceil(s)}s`;
  const now = steps.find((s) => t < s.end);
  const set = (id, text) => { if ($(id).textContent !== text) $(id).textContent = text; };
  set("step", now ? now.text(n(now.end - t)) : "Finished: this stays up while it plays");
  set("remaining", now ? `${n(total - t)} to go` : "");
  steps.forEach((s, i) => {
    const done = Math.min(1, Math.max(0, 1 - (s.end - t) / s.seconds));
    $("steps").children[i].firstChild.style.width = `${done * 100}%`;
  });
}

// An empty frame is white, so it's hidden until there's something in it.
function blank() {
  $("onphone").onload = null;
  $("onphone").style.visibility = "hidden";
  $("onphone").src = "about:blank";
}

// Start both together. A new address for the same picture restarts it.
function play() {
  if (!picture) return;
  const old = $("ong13").firstChild;
  if (old && old.src) URL.revokeObjectURL(old.src);
  $("ong13").replaceChildren(make("img", "", { src: URL.createObjectURL(picture), alt: "The opening on the G13" }));
  started = performance.now();
  if (onDisplays) playOnDisplays(asked);
  if (lowRes) return;
  $("onphone").onload = () => { $("onphone").style.visibility = previewing ? "" : "hidden"; };
  $("onphone").src = "/preview" + previewing + "&play=" + Date.now();
}

// One message at a time, so that closing can't overtake playing.
function playOnDisplays(what) {
  const query = previewing;
  sending = sending.then(async () => {
    let text;
    try {
      const { displays } = await ask(what, "/preview");
      const names = [...new Set(displays)].map((type) => KINDS[type] || type);
      text = names.length ? `Also playing on: ${names.join(", ")}` : "No displays are connected to play it on";
    } catch { text = "Couldn’t play it on the displays"; }
    if (previewing !== query) return;
    $("alsoon").textContent = text;
    $("alsoon").hidden = false;
  });
}

function stopOnDisplays() {
  sending = sending.then(() => ask({ stop: true }, "/preview")).catch(() => {});
}

$("qrclose").onclick = () => $("qr").close();
$("replay").onclick = play;
$("close").onclick = () => $("preview").close();
$("preview").onclose = () => {
  if ($("preview").open) return;      // this can arrive after the next one has opened
  previewing = picture = "";
  if (onDisplays) stopOnDisplays();
  blank();
  $("ong13").replaceChildren();
};
$("try").onsubmit = (e) => {
  e.preventDefault();
  openPreview({ title: $("trytitle").value });
};
// Pick up modules added while this page was in the background.
addEventListener("focus", () => { if (!finished && !$("modules").contains(document.activeElement)) drawModules().catch(() => {}); });

async function refresh(force) {
  if (finished || document.hidden) return;
  try {
    const data = await ask();
    if (!finished) draw(data, force);
  } catch (e) { if (!force) problem(e); }
}

for (const e of document.querySelectorAll("[data-set]")) {
  e.onchange = () => {
    const [table, key] = e.dataset.set.split(".");
    const value = e.type === "checkbox" ? e.checked : e.type === "number" ? Number(e.value) : e.value.trim();
    save(key ? { [table]: { [key]: value } } : { [table]: value });
  };
}
$("done").onclick = async () => {
  try { await ask({ done: true }); } catch (e) { return problem(e); }
  finished = true;
  clearTimeout(hide);
  $("form").hidden = $("message").hidden = true;
  $("heading").textContent = "All set";
  $("intro").textContent = "This page is now off. To change something later, run “super13 settings on” on the computer.";
};
setInterval(refresh, 3000);
refresh();
drawModules().catch(problem);
