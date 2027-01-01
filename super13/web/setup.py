# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""What the settings page can see and change. Changes are saved in the config
file, which the service then picks up as it would any other edit."""
from datetime import datetime

from .. import __version__, config, keyboard, mouse
from ..modules import MAX_SECONDS
from ..screens import IDLE, SCREENS
from . import eggs

SCREEN_NAMES = ["auto", *SCREENS]
DATE_FORMATS = ["%a %b %d %Y", "%a %d %b %Y", "%A %d %B", "%A, %B %d", "%Y-%m-%d", "%d/%m/%Y",
                "%m/%d/%Y"]
# The plain settings the page may change. Others, such as files to write to,
# are left to the config file.
PLAIN = {"usb": ("enabled", "open_page"),
         "stats": ("fahrenheit",),
         "clock": ("twelve_hour", "seconds", "date", "date_format"),
         "steam": ("enabled", "show_game", "achievements", "welcome_back", "downloads"),
         "nowplaying": ("player", "show_clock", "show_paused")}
MAX_TEXT = 80


class Refused(Exception):
    """The change isn't allowed. The text is shown on the page."""


def _status(worker):
    if worker is None:
        return "Off"
    if worker.is_open:
        if worker.type in RARE:
            return "Playing an easter egg" if worker.shown == "lights" \
                else "Done for today" if worker.resting else "Ready for easter eggs"
        if worker.type == "web":
            return f"Open on: {', '.join(worker.open_on())}" if worker.open_on() \
                else "Ready, but not open on any device"
        return {"clock": "Showing the clock",
                "nowplaying": "Showing now playing",
                "stats": "Showing PC stats", "phonecode": "Showing the phone's QR code"}.get(worker.shown, "Starting")
    return "Not found; it will start when it's connected" if worker._last_error else "Starting"


# Displays that can be turned on even if they aren't in the config yet.
OFFERED = {"phone": "web", "arduino": "arduino", "keyboard": "razer", "mouse": "redragon"}
# Those that are only offered when there is one, as few people have them.
RARE = {"razer": keyboard, "redragon": mouse}


def view(site):
    settings, problems = config.load(site.service.config_path)
    workers = dict(site.service.workers)
    displays = [{"name": name, "type": d["type"], "enabled": d["enabled"], "screen": d["screen"], "idle": d["idle"],
                 "brightness": d["brightness"], "dim_again": d["dim_again"], "after": d["after"],
                 "status": _status(workers.get(name))} for name, d in settings["displays"].items()]
    for name, kind in OFFERED.items():
        if kind in RARE and not RARE[kind].find():
            continue
        if name not in settings["displays"] and not any(d["type"] == kind for d in displays):
            displays.append({"name": name, "type": kind, "enabled": False, "screen": "auto",
                             "idle": "clock", "brightness": config.DISPLAY_DEFAULTS["brightness"],
                             "dim_again": config.DISPLAY_DEFAULTS["dim_again"],
                             "after": config.DISPLAY_DEFAULTS["after"], "status": "Off"})
    formats = list(dict.fromkeys([*DATE_FORMATS, settings["clock"]["date_format"]]))
    return {
        "version": __version__, "first_run": settings["first_run"], "problems": problems,
        "path": site.service.config_path, "address": site.address(), "port": settings["web"]["port"],
        "screens": SCREEN_NAMES, "displays": displays,
        "date_formats": [[f, datetime.now().strftime(f)] for f in formats],
        "clear_on_exit": settings["clear_on_exit"], "eight_bit": settings["eight_bit"],
        "preview_on_displays": settings["preview_on_displays"],
        "usb_status": site.service.usb.message,
        **{table: {k: settings[table][k] for k in keys} for table, keys in PLAIN.items()},
    }


def _checked(default, value, name):
    if not config._same_type(default, value):
        raise Refused(f"{name} has the wrong kind of value")
    if isinstance(value, str) and (len(value) > MAX_TEXT or not value.isprintable()):
        raise Refused(f"{name} is too long or has characters that can't be used")
    return value


def _table(data, name):
    if not isinstance(data, dict):
        raise Refused(f"{name} should be a table")
    return data


def change(site, data):
    """Save data, which has the same layout as the config but only what's
    changing; or {"done": true} to finish setup and turn the page off."""
    from .server import try_port    # server imports this module

    def apply(settings):
        for name, value in data.items():
            if name == "done" and value is True:
                settings["first_run"] = settings["web"]["settings"] = False
            elif name in ("clear_on_exit", "eight_bit", "preview_on_displays"):
                settings[name] = _checked(True, value, name)
            elif name == "port":
                if type(value) is not int or not 1024 <= value <= 65535:
                    raise Refused("The port should be a number from 1024 to 65535")
                problem = try_port(value) if value != site.port else None
                if problem:
                    raise Refused(f"{problem[0].upper()}{problem[1:]}. Nothing was changed.")
                settings["web"]["port"] = value
            elif name in PLAIN:
                if name == "usb" and _table(value, name).get("enabled") is True:
                    _use_phone_page(settings["displays"])
                for key, v in _table(value, name).items():
                    if key not in PLAIN[name]:
                        raise Refused(f"{name}.{key} can't be changed here")
                    settings[name][key] = _checked(config.DEFAULTS[name][key], v, f"{name}.{key}")
            elif name == "displays":
                for display, options in _table(value, name).items():
                    _display(settings["displays"], display, _table(options, display))
            elif name == "modules":
                known = eggs.installed(settings)[0]
                for label, options in _table(value, name).items():
                    if label not in known:
                        raise Refused(f"There's no module called {label}")
                    _module(settings, label, _table(options, label))
            else:
                raise Refused(f"{name} can't be changed here")

    config.update(apply, site.service.config_path)


def _module(settings, label, options):
    key = eggs.key_for(settings, label)
    choice = {**config.MODULE_DEFAULTS, **settings["modules"].get(key, {})}
    for name, value in options.items():
        if name == "enabled":
            choice[name] = _checked(True, value, name)
        elif name == "splash_seconds":      # 0 goes back to the module's own
            if type(value) not in (int, float) or not 0 <= value <= MAX_SECONDS:
                raise Refused(f"The time should be a number of seconds up to {MAX_SECONDS}")
            choice[name] = float(value)
        else:
            raise Refused(f"{name} can't be changed here")
    if choice == config.MODULE_DEFAULTS:
        settings["modules"].pop(key, None)
    else:
        settings["modules"][key] = choice


def _use_phone_page(displays):
    pages = [d for d in displays.values() if d["type"] == "web"]
    if not pages:
        _display(displays, "phone", {"enabled": True})
    elif not any(d["enabled"] for d in pages):
        pages[0]["enabled"] = True


def _display(displays, name, options):
    if name not in displays:
        if name not in OFFERED or any(d["type"] == OFFERED[name] for d in displays.values()):
            raise Refused(f"There's no display called {name}")
        displays[name] = {**config.DISPLAY_DEFAULTS, "type": OFFERED[name]}
    for key, value in options.items():
        if key == "enabled":
            displays[name][key] = _checked(True, value, key)
        elif key == "dim_again" and displays[name]["type"] == "g13":
            displays[name][key] = _checked(True, value, key)
        elif (key == "screen" and value in SCREEN_NAMES) or (
                key == "idle" and value in list(IDLE)):
            displays[name][key] = value
        elif key == "after" and displays[name]["type"] == "razer":
            if not isinstance(value, str) or not config.is_lighting(value):
                raise Refused("The lighting can't be changed to that")
            displays[name][key] = value
        elif key == "brightness" and displays[name]["type"] == "g13":
            if type(value) is not int or not 0 <= value <= 255:
                raise Refused("The brightness should be a whole number from 0 to 255")
            displays[name][key] = value
        else:
            raise Refused(f"{key} can't be changed to that here")
