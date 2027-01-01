# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Easter-egg modules: folders of pictures and settings, never code.

    StarWars/
        module.toml         match = "star wars", transition = "scroll", ...
        franchise.png       shown first, for this folder and those inside it
        logo.png            the left panel while playing
        Ahsoka/
            module.toml     match = "ahsoka"
            splash.png      shown after the franchise, and while paused
            logo.png

With `decoy`, a random other module's picture takes franchise.png's place.

Pictures can be SVG, PNG or JPEG, with extra versions for particular display
sizes: see super13/pictures.py.

A folder inherits franchise.png and the INHERITED settings from the one it's
in. With no splash of its own, a show gets its name lettered instead. The
deepest matching folder wins, but any of the user's own modules wins over the
ones that come with super13.

load() turns modules into the same entries as [[nowplaying.eggs]] in the
config. Modules may come from strangers, so everything in them is checked
here: a bad one is reported and skipped, and never affects the others.
"""
import collections
import os
import tomllib

from . import config, pictures
from .openings import MAX_NAME, MAX_SHOUT, name_color, name_edge, normalize
from .screens.transitions import TRANSITIONS

FILE = "module.toml"
PICTURES = ("franchise", "splash", "logo")
INHERITED = ("series_card", "name_color", "name_edge", "transition", "shout", "splash_seconds", "panel_width")
OWN = ("match", "titles", "studios", "decoy")

# rank is which of folders() it's from: 0 for the user's own.
Found = collections.namedtuple("Found", "depth label path entry rank", defaults=(0,))

MAX_DEPTH = 4
MAX_SECONDS = 60
PROBE = (160, 43)        # the size at which SVGs are tried out
MAX_TOML = 64 * 1024


def folders():
    """Where modules live. An earlier folder's module replaces a later one's
    with the same name: the user's own, then the ones that come with super13."""
    return [os.path.join(config.CONFIG_DIR, "modules"),
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")]


def stamp(roots=None):
    """Changes whenever a file in any module does."""
    found = []
    for root in folders() if roots is None else roots:
        for folder, dirs, files in os.walk(root):
            if folder[len(root):].count(os.sep) >= MAX_DEPTH:
                dirs.clear()
            for name in files:
                path = os.path.join(folder, name)
                try:
                    st = os.stat(path)
                    found.append((path, st.st_mtime_ns, st.st_size))
                except OSError:
                    pass
    return sorted(found)


def load(roots=None, choices=None):
    """Return (entries, problems), with the entries to try first at the front.
    choices is the config's `modules` table."""
    found, problems = scan(roots, choices)
    return [f.entry for f in found], problems


def scan(roots=None, choices=None):
    """Like load(), but returns a list of Found."""
    found, problems, seen = [], [], set()
    unused = {name.strip("/").lower(): (name, c) for name, c in (choices or {}).items()}
    for rank, root in enumerate(folders() if roots is None else roots):
        here = []
        for name in _subfolders(root):
            if name.lower() not in seen:
                seen.add(name.lower())
                _load(os.path.join(root, name), name, None, 1, here, problems, unused)
        found += [f._replace(rank=rank) for f in here]
    _add_decoys(found)
    problems += [f"{name}: in the config, but there's no such module" for name, _ in unused.values()]
    return _in_order(found), problems


def scan_one(path):
    """Like scan(), for the module at path alone, wherever it is. For a folder
    inside another module, that's the whole module, as it inherits from it."""
    path = os.path.abspath(path)
    while os.path.exists(os.path.join(os.path.dirname(path), FILE)):
        path = os.path.dirname(path)
    found, problems = [], []
    _load(path, os.path.basename(path), None, 1, found, problems, {})
    return _in_order(found), problems


def _add_decoys(found):
    """Give the modules with `decoy` the first pictures of all the others, one
    of which is chosen each time."""
    for f in found:
        if "decoys" in f.entry:
            root = f.label.split("/")[0]
            f.entry["decoys"] = [o.entry["intro"] or o.entry["splash"] for o in found
                                 if o.depth == 1 and o.label != root and "decoys" not in o.entry
                                 and (o.entry["intro"] or o.entry["splash"])]


def _in_order(found):
    # The user's own first. Of those, the deepest; then the longer match, as
    # it's the more particular one.
    return sorted(found, key=lambda f: (f.rank, -f.depth, -len(f.entry["match"])))


def _subfolders(path):
    try:
        with os.scandir(path) as items:
            return sorted(i.name for i in items if i.is_dir() and not i.name.startswith("."))
    except OSError:
        return []


def _load(path, label, parent, depth, found, problems, choices):
    """Add the module at path, and those inside it, to found. Takes what the
    config says about them out of choices."""
    def problem(text):
        problems.append(f"{label}: {text}")

    _, choice = choices.pop(label.lower(), (None, config.MODULE_DEFAULTS))
    if not choice["enabled"]:
        for name in [n for n in choices if n.startswith(label.lower() + "/")]:
            del choices[name]
        return
    try:
        with open(os.path.join(path, FILE), "rb") as f:
            raw = f.read(MAX_TOML + 1)
        if len(raw) > MAX_TOML:
            raise ValueError("file is too large")
        data = tomllib.loads(raw.decode())
    except FileNotFoundError:
        return problem(f"no {FILE}; skipped")
    except (OSError, ValueError, RecursionError) as e:  # ValueError: bad TOML or UTF-8
        return problem(f"can't read {FILE}: {e}; skipped")

    base = parent["settings"] if parent else {k: config.EGG_DEFAULTS[k] for k in INHERITED}
    notes = []
    s = config.merge({**{k: config.EGG_DEFAULTS.get(k, False) for k in OWN}, **base}, data, notes)
    for note in notes:
        problem(note)
    if not normalize(s["match"]).strip():
        return problem("needs `match`, the name to look for in titles; skipped")
    if not 0 <= s["splash_seconds"] <= MAX_SECONDS:     # also catches nan
        problem(f"splash_seconds should be 0 to {MAX_SECONDS}; using {base['splash_seconds']:g}")
        s["splash_seconds"] = base["splash_seconds"]
    chosen = choice["splash_seconds"]
    if 0 < chosen <= MAX_SECONDS:
        s["splash_seconds"] = chosen
    elif chosen:
        problem(f"splash_seconds in the config should be 0 to {MAX_SECONDS}; ignored")
    if s["transition"] and s["transition"] not in TRANSITIONS:
        problem(f"unknown transition {s['transition']!r} (choose from: {', '.join(TRANSITIONS)})")
        s["transition"] = base["transition"]
    if s["name_color"] and not name_color(s):
        problem(f"name_color should be like #ffd60a, not {s['name_color'][:20]!r}; ignored")
        s["name_color"] = base["name_color"]
    if s["name_edge"] and not name_edge(s):
        problem(f"name_edge should be like #e0202a, not {s['name_edge'][:20]!r}; ignored")
        s["name_edge"] = base["name_edge"]
    s["shout"] = " ".join(s["shout"].split())
    if len(s["shout"]) > MAX_SHOUT or not s["shout"].isprintable():
        problem(f"shout should be up to {MAX_SHOUT} letters; ignored")
        s["shout"] = base["shout"]
    names = [n.strip() for n in s["titles"].split(",") if n.strip()]
    for n in names:
        if len(n) > MAX_NAME:
            problem(f"titles: {n[:MAX_NAME]!r}... is over {MAX_NAME} letters; ignored")
    names = [n for n in names if len(n) <= MAX_NAME]

    art = {name: _picture(path, name, problem) for name in PICTURES}
    franchise = art["franchise"] or (parent["franchise"] if parent else "")
    splash, letter = art["splash"], s["series_card"]
    if splash:
        # Its own picture takes the place of the lettered name.
        letter = letter and "series_card" in data
    elif parent:
        letter = True
        if len(s["match"].strip()) <= MAX_NAME:
            names.append(s["match"].strip())    # the name to letter
    if s["decoy"] and not splash:
        problem("decoy needs a splash to show after it; ignored")
        s["decoy"] = False
    found.append(Found(depth, label, path, {
        **config.EGG_DEFAULTS,
        "match": s["match"],
        "titles": ", ".join(names),
        "studios": s["studios"],
        # With one picture, it's the splash: that's also what pausing shows.
        "intro": franchise if splash else "",
        "splash": splash or franchise,
        "logo": art["logo"] or splash or franchise,
        "series_card": letter,
        "name_color": s["name_color"],
        "name_edge": s["name_edge"],
        "transition": s["transition"],
        "shout": s["shout"],
        "splash_seconds": s["splash_seconds"],
        "panel_width": s["panel_width"],
        **({"decoys": []} if s["decoy"] else {}),
    }))

    here = {"settings": {k: s[k] for k in INHERITED}, "franchise": franchise}
    for name in _subfolders(path):
        if depth == MAX_DEPTH:
            problem("folders inside this one are too deep; skipped")
            break
        _load(os.path.join(path, name), f"{label}/{name}", here, depth + 1, found, problems,
              choices)


def _picture(folder, name, problem):
    """The file to use for one of a module's pictures, or ""."""
    works = []
    for path in pictures.find(folder, name):
        try:
            pictures.read(path, PROBE)
            works.append(path)
        except pictures.PictureError as e:
            problem(f"{os.path.basename(path)} {e}; ignored")
    return works[0] if works else ""
