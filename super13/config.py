# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Settings for super13, stored in ~/.config/super13/config.toml.

Every setting has a default, so the file is optional and may contain only the
settings you want to change. load() never fails on a bad file: it falls back
to the defaults and reports what it ignored. save() writes the whole config
back out; update() is the safe way to change a few of them.
"""
import copy
import json
import os
import re
import threading
import tomllib

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "super13")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.toml")
# The older g13-display's settings, which `super13 migrate` copies.
G13_CONFIG_PATH = os.path.join(os.path.dirname(CONFIG_DIR), "g13", "config.toml")

# One [displays.NAME] table. NAME is up to you.
DISPLAY_DEFAULTS = {
    "type": "",                # a displays.DISPLAYS key; empty = same as NAME
    "enabled": True,
    "screen": "auto",          # auto | clock | nowplaying | stats
    "idle": "clock",           # what auto shows when nothing is playing: clock | stats | both
    "device": "",              # empty = find it (g13, arduino); the PNG to write (file); unused (web)
    "brightness": 60,          # the G13's light during easter-egg openings, 0 to 255
    "after": "spectrum",       # a Razer keyboard's lighting after an opening: spectrum | wave | off | #rrggbb
    "dim_again": False,        # put the G13's light back as it was after an opening
}

LIGHTING = ("spectrum", "wave", "off")     # besides colors

# One [modules.NAME] table, for changing an easter-egg module without editing
# it. NAME is its folder, such as StarWars or "StarWars/Ahsoka"; settings also
# apply to the folders inside it.
MODULE_DEFAULTS = {
    "enabled": True,
    "splash_seconds": 0.0,     # 0 = as the module says
}

# Top-level keys, then the displays, then one table per screen. Types here are
# enforced on load.
DEFAULTS = {
    # A new config file is written with first_run = true. It's false when
    # missing, so a config from before this setting counts as set up.
    "first_run": False,
    "clear_on_exit": True,     # blank the displays when super13 stops
    "eight_bit": False,        # the G13's black and white pictures on every display
    "preview_on_displays": False,   # previews on the settings page play on the displays too
    "web": {
        "port": 5000,
        "settings": False,     # the settings page; first_run also turns it on
    },
    "usb": {                   # the phone page over a cable; see usb.py
        "enabled": False,
        "open_page": True,     # open it on the phone when it's plugged in
    },
    "displays": {
        "g13": {**DISPLAY_DEFAULTS, "type": "g13"},
    },
    "modules": {},
    "clock": {
        "twelve_hour": False,
        "seconds": True,
        "date": True,
        "date_format": "%a %b %d %Y",
    },
    "stats": {
        "fahrenheit": False,
    },
    "nowplaying": {
        "player": "",          # MPRIS name such as "vlc"; empty = whichever is playing
        "show_clock": True,    # small HH:MM in the corner (follows clock.twelve_hour)
        "show_paused": True,   # in auto mode, keep showing a paused player
        "eggs": [],            # easter eggs: see EGG_DEFAULTS
    },
    "steam": {
        "enabled": True,       # an opening when a Steam game starts
        "show_game": True,     # then show the game when no track is playing
        "achievements": True,  # announce achievements
        "welcome_back": True,  # say how long it's been since the game was last played
        "downloads": True,     # show downloads, and announce new games that are ready
    },
}

# One [[nowplaying.eggs]] entry. When `match` appears in the title or file
# name (case-insensitive), the screen shows `splash` full-screen for
# splash_seconds when the track starts and while paused, and `logo` in a
# panel_width-pixel panel on the left while playing. Image paths may use ~.
#
# For a franchise there can be two full-screen pictures, each for
# splash_seconds: `intro` is shown before `splash`; or, with `series_card`,
# the name of the show or film is lettered and shown after `splash`, then used
# in the left panel. `transition` animates the change from the
# first picture to the second (see screens/transitions.py). `titles` lists names, separated by commas, that belong to
# the franchise without `match` being in the title.
EGG_DEFAULTS = {
    "match": "",
    "titles": "",
    "studios": "",
    "intro": "",
    "series_card": False,
    "name_color": "",
    "name_edge": "",
    "transition": "",
    "shout": "",
    "logo": "",
    "splash": "",
    "splash_seconds": 6.0,
    "panel_width": 53,
}

# Settings that are lists of tables, and the defaults for each entry.
LIST_ITEMS = {"nowplaying.eggs": EGG_DEFAULTS}

# Tables whose keys are names the user chooses, and the defaults for each.
NAMED_TABLES = {"displays": DISPLAY_DEFAULTS, "modules": MODULE_DEFAULTS}

COMMENTS = {
    "first_run": "true until setup is finished; makes the settings page available",
    "open_page": "open the phone page by itself when a phone is plugged in",
    "port": "for the phone page and the settings page",
    "settings": "whether the settings page is available (super13 settings on | off)",
    "screen": "auto | clock | nowplaying | stats  (auto: now playing while a player is active, else idle)",
    "idle": "clock | stats | both  (both: taking turns)",
    "clear_on_exit": "blank the displays when super13 stops",
    "eight_bit": "use the G13's black and white, low-resolution pictures on every display",
    "preview_on_displays": "play the settings page's easter-egg previews on the connected displays too",
    "type": "g13 | arduino | razer | redragon | file | web",
    "device": "empty finds the G13 or Arduino; for file, the PNG to write; not used by web",
    "brightness": "the G13's light is raised to this, up to 255, while an easter egg opens; 0 leaves it alone; not used by the others",
    "after": "a Razer keyboard's lighting after an easter egg: spectrum | wave | off, or a color such as \"#ff8800\"",
    "dim_again": "after the opening, put the G13's light back as it was",
    "player": 'MPRIS player name such as "vlc"; empty means whichever is playing',
    "show_paused": "in auto mode, keep showing a paused player instead of the clock",
    "show_game": "while a Steam game runs and nothing else is playing, show its name and how long it's been played",
    "achievements": "announce achievements on every display when they're unlocked",
    "welcome_back": "after the opening, say how long it's been if the game wasn't played for two months or more",
    "downloads": "show a large download while nothing else is playing, and announce a new game when it's ready",
    "match": "text to look for in the title or file name (case-insensitive)",
    "titles": "more names to look for, separated by commas",
    "studios": "for Steam games: developers, publishers or franchises whose games all match, separated by commas",
    "intro": "full-screen image shown before the splash, e.g. the franchise's",
    "series_card": "after the splash, letter the show's name and use it in the left panel",
    "name_color": "for the lettered name on color displays, such as \"#ffd60a\"",
    "name_edge": "a second color, along the letters' lower right, such as \"#e0202a\"",
    "transition": "between the full-screen pictures: scroll | rain | lightning | blossoms | kunai | web | webbing | sand | speed | beam | pullback | inscription | katana | trunk | montage | breath | gust | overwrite | slime, or empty for a straight cut",
    "shout": "a few words over the first full-screen picture, when there are two",
    "logo": "image for the left panel while playing (super13 g13 convert --size logo)",
    "splash": "full-screen image at the start and while paused (super13 g13 convert --size splash)",
}


def socket_path():
    run = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return os.path.join(run, "super13.sock")


def _same_type(default, value):
    if isinstance(default, bool) or isinstance(value, bool):
        return isinstance(default, bool) and isinstance(value, bool)
    if isinstance(default, float):
        return isinstance(value, (int, float))
    return isinstance(value, type(default))


def _merge(defaults, data, where, problems):
    out = copy.deepcopy(defaults)
    named = NAMED_TABLES.get(where[:-1])
    if named is not None:
        defaults = {key: defaults.get(key, named) for key in data}
    for key, value in data.items():
        name = f"{where}{key}"
        if key not in defaults:
            problems.append(f"unknown setting {name!r} ignored")
        elif isinstance(defaults[key], dict):
            if isinstance(value, dict):
                out[key] = _merge(defaults[key], value, f"{name}.", problems)
            else:
                problems.append(f"{name!r} should be a table; ignored")
        elif isinstance(defaults[key], list):
            item_defaults = LIST_ITEMS.get(name)
            if not isinstance(value, list) or item_defaults is None:
                problems.append(f"{name!r} should be a list of tables; ignored")
                continue
            out[key] = []
            for i, item in enumerate(value):
                if isinstance(item, dict):
                    out[key].append(_merge(item_defaults, item, f"{name}[{i}].", problems))
                else:
                    problems.append(f"{name}[{i}] should be a table; ignored")
        elif _same_type(defaults[key], value):
            out[key] = value
        else:
            problems.append(f"{name!r} should be {type(defaults[key]).__name__}, "
                            f"got {value!r}; using {defaults[key]!r}")
    return out


def merge(defaults, data, problems):
    """defaults updated from data, a parsed TOML table. Values that are unknown
    or of the wrong type are ignored and described in problems."""
    return _merge(defaults, data, "", problems)


def is_lighting(value):
    return value in LIGHTING or bool(re.fullmatch(r"#[0-9a-fA-F]{6}", value))


def load(path=None):
    """Return (config, problems). A missing file gives the defaults."""
    path = path or CONFIG_PATH
    problems = []
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        return copy.deepcopy(DEFAULTS), problems
    except (OSError, tomllib.TOMLDecodeError) as e:
        return copy.deepcopy(DEFAULTS), [f"can't read {path}: {e}; using defaults"]
    config = _merge(DEFAULTS, data, "", problems)
    for name, display in config["displays"].items():
        display["type"] = display["type"] or name
        if not is_lighting(display["after"]):
            problems.append(f"'displays.{name}.after' should be {', '.join(LIGHTING)} or a color such as #ff8800, "
                            f"got {display['after']!r}; using {DISPLAY_DEFAULTS['after']}")
            display["after"] = DISPLAY_DEFAULTS["after"]
        if not 0 <= display["brightness"] <= 255:
            problems.append(f"'displays.{name}.brightness' should be 0 to 255, got {display['brightness']}; "
                            f"using {DISPLAY_DEFAULTS['brightness']}")
            display["brightness"] = DISPLAY_DEFAULTS["brightness"]
    if not 1 <= config["web"]["port"] <= 65535:
        problems.append(f"'web.port' should be 1 to 65535, got {config['web']['port']}; "
                        f"using {DEFAULTS['web']['port']}")
        config["web"]["port"] = DEFAULTS["web"]["port"]
    eggs = config["nowplaying"]["eggs"]
    for i, egg in enumerate(eggs):
        if not egg["match"].strip():
            problems.append(f"nowplaying.eggs[{i}] has no 'match'; ignored")
    config["nowplaying"]["eggs"] = [e for e in eggs if e["match"].strip()]
    return config, problems


def _toml_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    return json.dumps(v)  # JSON string escapes are valid TOML basic strings


def _dump_table(name, table, lines, commented):
    """Append one table's plain keys, then its sub-tables."""
    def plain(items):
        for key, value in items:
            if key in COMMENTS and key not in commented:
                commented.add(key)
                lines.append(f"# {COMMENTS[key]}")
            lines.append(f"{key} = {_toml_value(value)}")

    tables = [(k, v) for k, v in table.items() if isinstance(v, dict)]
    lists = [(k, v) for k, v in table.items() if isinstance(v, list)]
    values = [(k, v) for k, v in table.items() if not isinstance(v, (dict, list))]
    if name and values:
        lines += ["", f"[{name}]"]
    plain(values)
    prefix = f"{name}." if name else ""
    for key, items in lists:
        for item in items:
            lines += ["", f"[[{prefix}{key}]]"]
            plain(item.items())
    for key, sub in tables:
        # A display name may need quoting; a JSON string is a valid quoted key.
        bare = key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else json.dumps(key)
        _dump_table(prefix + bare, sub, lines, commented)


def dumps(config):
    lines = ["# super13 settings. Saved changes are picked up within a second.", ""]
    _dump_table("", config, lines, set())
    return "\n".join(lines) + "\n"


def save(config, path=None):
    """Write config atomically (a reader never sees a half-written file)."""
    path = path or CONFIG_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        f.write(dumps(config))
    os.replace(tmp, path)


class ConfigError(Exception):
    """The config file can't be changed safely."""


_updating = threading.Lock()


def update(change, path=None):
    """Load the config, call change(config), and save it. Returns the config.

    Raises ConfigError, leaving the file alone, if it can't be read: load()
    would give the defaults, and saving those would lose what's in it."""
    path = path or CONFIG_PATH
    with _updating:
        try:
            with open(path, "rb") as f:
                tomllib.load(f)
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as e:
            raise ConfigError(f"{path} has a mistake in it, so nothing was changed: {e}") from e
        config, _ = load(path)
        change(config)
        try:
            save(config, path)
        except OSError as e:
            raise ConfigError(f"can't save {path}: {e}") from e
        return config


def from_g13(path=None):
    """(config, problems) with the older g13-display's settings carried over.
    Raises FileNotFoundError if there are none."""
    path = path or G13_CONFIG_PATH
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        if isinstance(e, FileNotFoundError):
            raise
        return copy.deepcopy(DEFAULTS), [f"can't read {path}: {e}; using defaults"]
    if "screen" in data:
        data["displays"] = {"g13": {"screen": data.pop("screen")}}
    problems = []
    return _merge(DEFAULTS, data, "", problems), problems
