# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Easter eggs on the settings page: the list of modules, and previews."""
import io
import threading
import time
from types import SimpleNamespace

from .. import config, modules, moduletool, openings
from ..sources.playing import opening_length
from ..workers import Preview
from . import WebWorker

MAX_TITLE = 200
MAX_ART = 60            # pictures kept for open previews

_drawing = threading.Lock()     # one G13 preview at a time: they take a second or so


class NoPreview(Exception):
    """There's nothing to preview. The text is shown on the page."""


def _choices(settings, everything=False):
    """The config's `modules`; with everything, as if none were turned off."""
    return {name: {**c, "enabled": c["enabled"] or everything}
            for name, c in settings["modules"].items()}


def key_for(settings, label):
    """How the config spells a module's name, or label if it isn't there."""
    return next((k for k in settings["modules"] if k.strip("/").lower() == label.lower()), label)


def installed(settings):
    """({label: Found}, problems) for every module, also those turned off."""
    found, problems = modules.scan(choices=_choices(settings, everything=True))
    return {f.label: f for f in found}, problems


def _names(entry):
    return moduletool._matches(entry)


def sample_title(entry):
    """A title that would show this module's opening."""
    listed = [t.strip() for t in entry["titles"].split(",") if t.strip()]
    name = listed[0] if entry["series_card"] and listed else entry["match"].strip()
    return (name.title() if name.islower() else name) + " S01E01"


def view(path):
    settings, _ = config.load(path)
    found, problems = installed(settings)
    rows = []
    for label in sorted(found, key=str.lower):
        choice = settings["modules"].get(key_for(settings, label), config.MODULE_DEFAULTS)
        rows.append({"label": label, "matches": _names(found[label].entry),
                     "enabled": choice["enabled"], "own_seconds": choice["splash_seconds"],
                     "seconds": found[label].entry["splash_seconds"]})
    return {"modules": rows, "problems": problems, "folder": modules.folders()[0]}


def _choose(path, label, title):
    """(settings with only the entries to use, title, the module's label)"""
    settings, _ = config.load(path)
    if label:
        found, _ = installed(settings)
        if label not in found:
            raise NoPreview(f"There's no module called {label}.")
        entry = found[label].entry
        title = sample_title(entry)
    else:
        if not title.strip() or len(title) > MAX_TITLE:
            raise NoPreview("Type a title to try.")
        found, _ = modules.scan(choices=_choices(settings))
        entries = [*((e, "your config file") for e in settings["nowplaying"]["eggs"]),
                   *((f.entry, f.label) for f in found)]
        prepared = [{**openings.prepare(e), "entry": e, "label": name} for e, name in entries]
        match, _ = openings.find(prepared, {"title": title, "file": ""})
        if not match:
            raise NoPreview("No module that's turned on matches that title.")
        entry, label = match["entry"], match["label"]
    settings["nowplaying"]["eggs"] = [entry]
    return settings, title, label


def phone(site, label, title):
    """The message that makes the phone page play an opening."""
    settings, title, label = _choose(site.service.config_path, label, title)
    settings["eight_bit"] = False       # the page shows the G13's picture for that
    settings["displays"] = {"preview": {**config.DISPLAY_DEFAULTS, "type": "web"}}
    state = {"player": "", "status": "Playing", "title": title, "file": "", "position": 0.0,
             "length": 3000.0, "pick": moduletool.preview_pick()}
    media = SimpleNamespace(error=None, get=lambda now: (state, now))
    # Never started, so there's no thread: it only works out the message.
    worker = WebWorker("preview", settings, None)
    worker._load(settings, SimpleNamespace(media=media))
    worker._state = worker._look(time.monotonic())
    site.keep_art(worker.art, MAX_ART)
    return {"module": label, "title": title, "show": worker.message()}


def on_displays(site, label, title):
    """Play the opening on the connected displays, if that's turned on.
    Returns the types of the displays it plays on."""
    settings, title, _ = _choose(site.service.config_path, label, title)
    if not settings["preview_on_displays"]:
        return []
    settings["displays"] = {"preview": {**config.DISPLAY_DEFAULTS, "type": "web"}}
    started = time.monotonic()
    state = {"player": "", "status": "Playing", "title": title, "file": "", "length": 3000.0,
             "pick": moduletool.preview_pick()}
    media = SimpleNamespace(error=None, get=lambda now: ({**state, "position": max(0.0, now - started)}, now))
    entries = [{**e, **openings.prepare(e)} for e in settings["nowplaying"]["eggs"]]
    length = opening_length(*openings.find(entries, state))
    return site.service.show_preview(
        Preview(settings, SimpleNamespace(media=media), started + length + moduletool.AFTER))


def g13(site, label, title):
    """The opening on the G13, as a GIF that plays once."""
    settings, title, _ = _choose(site.service.config_path, label, title)
    out = io.BytesIO()
    with _drawing:
        frames, _, _ = moduletool._play(settings, title)
        moduletool._save_gif(frames, out, once=True)
    return out.getvalue()
