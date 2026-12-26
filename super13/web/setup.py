# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""What the settings page can see and change. Changes are saved in the config
file, which the service then picks up as it would any other edit."""
from datetime import datetime

from .. import __version__, config
from ..screens import SCREENS

SCREEN_NAMES = ["auto", *SCREENS]
DATE_FORMATS = ["%a %b %d %Y", "%a %d %b %Y", "%A %d %B", "%A, %B %d", "%Y-%m-%d", "%d/%m/%Y",
                "%m/%d/%Y"]
# The plain settings the page may change. Others, such as files to write to,
# are left to the config file.
PLAIN = {"clock": ("twelve_hour", "seconds", "date", "date_format"),
         "nowplaying": ("player", "show_clock", "show_paused")}
MAX_TEXT = 80


class Refused(Exception):
    """The change isn't allowed. The text is shown on the page."""


def _status(worker):
    if worker is None:
        return "Off"
    if worker.is_open:
        if worker.type == "web":
            return f"Ready, open on {worker.clients} device{'' if worker.clients == 1 else 's'}"
        return {"clock": "Showing the clock",
                "nowplaying": "Showing now playing"}.get(worker.shown, "Starting")
    return "Not found; it will start when it's connected" if worker._last_error else "Starting"


def view(site):
    settings, problems = config.load(site.service.config_path)
    workers = dict(site.service.workers)
    displays = [{"name": name, "type": d["type"], "enabled": d["enabled"], "screen": d["screen"],
                 "status": _status(workers.get(name))} for name, d in settings["displays"].items()]
    if "phone" not in settings["displays"] and not any(d["type"] == "web" for d in displays):
        displays.append({"name": "phone", "type": "web", "enabled": False, "screen": "auto",
                         "status": "Off"})
    formats = list(dict.fromkeys([*DATE_FORMATS, settings["clock"]["date_format"]]))
    return {
        "version": __version__, "first_run": settings["first_run"], "problems": problems,
        "path": site.service.config_path, "address": site.address(), "port": settings["web"]["port"],
        "screens": SCREEN_NAMES, "displays": displays,
        "date_formats": [[f, datetime.now().strftime(f)] for f in formats],
        "clear_on_exit": settings["clear_on_exit"],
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
            elif name == "clear_on_exit":
                settings[name] = _checked(True, value, name)
            elif name == "port":
                if type(value) is not int or not 1024 <= value <= 65535:
                    raise Refused("The port should be a number from 1024 to 65535")
                problem = try_port(value) if value != site.port else None
                if problem:
                    raise Refused(f"{problem[0].upper()}{problem[1:]}. Nothing was changed.")
                settings["web"]["port"] = value
            elif name in PLAIN:
                for key, v in _table(value, name).items():
                    if key not in PLAIN[name]:
                        raise Refused(f"{name}.{key} can't be changed here")
                    settings[name][key] = _checked(config.DEFAULTS[name][key], v, f"{name}.{key}")
            elif name == "displays":
                for display, options in _table(value, name).items():
                    _display(settings["displays"], display, _table(options, display))
            else:
                raise Refused(f"{name} can't be changed here")

    config.update(apply, site.service.config_path)


def _display(displays, name, options):
    if name not in displays:
        if name != "phone" or any(d["type"] == "web" for d in displays.values()):
            raise Refused(f"There's no display called {name}")
        displays[name] = {**config.DISPLAY_DEFAULTS, "type": "web"}
    for key, value in options.items():
        if key == "enabled":
            displays[name][key] = _checked(True, value, key)
        elif key == "screen" and value in SCREEN_NAMES:
            displays[name][key] = value
        else:
            raise Refused(f"{key} can't be changed to that here")
