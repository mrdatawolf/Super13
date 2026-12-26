// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Patrick Moon
"use strict";
const $ = (id) => document.getElementById(id);
const KINDS = { g13: "Logitech G13", web: "Phone or tablet", file: "Picture file" };
const SCREENS = { auto: "Automatic", clock: "Clock", nowplaying: "Now playing" };
let finished = false, hide = 0;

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

async function ask(changes) {
  const r = await fetch("/settings", changes && {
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
    say("Saved");
  } catch (e) {
    problem(e);
    refresh(true);      // put back what's really set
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
      if (d.name !== d.type && !(d.type === "web" && d.name === "phone")) label.append(` (${d.name})`);
      label.append(make("span", "", { className: "status" }));
      const screen = make("select", "", { ariaLabel: `What the ${KINDS[d.type] || d.name} shows` });
      screen.append(...s.screens.map((n) => make("option", SCREENS[n] || n, { value: n })));
      screen.onchange = () => save({ displays: { [d.name]: { screen: screen.value } } });
      const on = make("input", "", { type: "checkbox", ariaLabel: `Use the ${KINDS[d.type] || d.name}` });
      on.onchange = () => save({ displays: { [d.name]: { enabled: on.checked } } });
      const controls = make("div", "", { className: "controls" });
      controls.append(screen, on);
      row.append(label, controls);
      return row;
    }));
  }
  s.displays.forEach((d, i) => {
    const row = box.children[i], [screen, on] = row.querySelectorAll("select, input");
    const status = row.querySelector(".status");
    if (document.activeElement !== screen) screen.value = d.screen;
    on.checked = d.enabled;
    const text = d.enabled && d.status === "Off" ? "Starting" : d.status;
    if (status.dataset.text !== text) {
      status.dataset.text = text;
      status.replaceChildren(text);
      if (d.type === "web" && d.enabled)
        status.append(make("br"), "Open ", make("a", s.address, { href: s.address, target: "_blank" }));
    }
  });
}

function draw(s, force) {
  $("form").hidden = false;
  $("heading").textContent = s.first_run ? "Welcome to Super13" : "Super13 settings";
  $("intro").textContent = (s.first_run ? "Choose how you’d like it set up. " : "") + "Changes are saved as you make them.";
  $("done").textContent = s.first_run ? "Finish setup" : "Turn off this page";
  $("about").textContent = `Super13 ${s.version}. Settings are kept in ${s.path}`;
  drawDisplays(s);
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
