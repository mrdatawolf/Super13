# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Modules as a zip file, for a backup or another computer.

It has each module's folder, and CHOICES: what the config says about them. A
zip can come from anyone, so an import takes only the kinds of files modules
have, tries every module before installing it, and replaces one only when asked.
"""
import io
import json
import os
import re
import shutil
import tempfile
import threading
import time
import zipfile
import zlib

from . import config, modules, pictures

CHOICES = "super13-modules.json"
MAX_ZIP = 32 * 1024 * 1024
MAX_FILE = 16 * 1024 * 1024
MAX_TOTAL = 128 * 1024 * 1024       # unpacked
MAX_FILES = 5000
MAX_NAME = 100
# What goes in a module's folder. The notes aren't used, but belong with it.
WANTED = re.compile(rf"{re.escape(modules.FILE)}|(?:{'|'.join(modules.PICTURES)})(?:\.\d{{1,5}}x\d{{1,5}})?"
                    rf"(?:{'|'.join(map(re.escape, pictures.EXTENSIONS))})|(?:README|LICENSE)(?:\.txt|\.md)?")

_importing = threading.Lock()


class ShareError(Exception):
    """Why nothing was done, worded for the user."""


def file_name():
    return time.strftime("super13-modules-%Y%m%d-%H%M%S.zip")


def _files(folder):
    """({path inside the folder: contents}, how many others there are)."""
    out, others = {}, 0
    for where, dirs, names in os.walk(folder):
        inside = os.path.relpath(where, folder)
        parts = [] if inside == "." else inside.split(os.sep)
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")) if len(parts) + 1 < modules.MAX_DEPTH else []
        for name in sorted(names):
            path = os.path.join(where, name)
            if not WANTED.fullmatch(name) or not os.path.isfile(path) or os.path.getsize(path) > MAX_FILE:
                others += 1
                continue
            with open(path, "rb") as f:
                out["/".join([*parts, name])] = f.read()
    return out, others


def pack(names=(), choices=None):
    """(the zip, the modules in it, how many other files were left out) for the
    user's modules, or those named. choices is the config's `modules` table.
    Raises ShareError or OSError."""
    root = modules.folders()[0]
    have = {n.lower(): n for n in modules._subfolders(root)
            if os.path.isfile(os.path.join(root, n, modules.FILE))}
    for name in names:
        if name.lower() not in have:
            raise ShareError(f"there's no module called {name} in {root}")
    chosen = sorted({have[n.lower()] for n in names} or have.values(), key=str.lower)
    if not chosen:
        raise ShareError(f"there are no modules in {root}")
    out, others = io.BytesIO(), 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in chosen:
            files, more = _files(os.path.join(root, name))
            others += more
            for path, data in files.items():
                z.writestr(f"{name}/{path}", data)
        wanted = {n.lower() for n in chosen}
        kept = {k.strip("/"): c for k, c in (choices or {}).items()
                if k.strip("/").lower().split("/")[0] in wanted}
        z.writestr(CHOICES, json.dumps({"format": 1, "choices": kept}, indent=1))
    return out.getvalue(), chosen, others


def _unpack(data):
    """({module: {path inside it: contents}}, choices)."""
    if len(data) > MAX_ZIP:
        raise ShareError(f"the file is over {MAX_ZIP >> 20} MB")
    found, choices, total = {}, {}, 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            if len(infos) > MAX_FILES:
                raise ShareError("the file has too many files in it")
            for info in infos:
                parts = info.filename.split("/")
                if parts != [CHOICES] and not WANTED.fullmatch(parts[-1]):
                    continue
                if any(not p or p.startswith(".") or len(p) > MAX_NAME or not p.isprintable()
                       or "\\" in p for p in parts):
                    raise ShareError(f"the file has a name that can't be used: {info.filename[:80]!r}")
                if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise ShareError("the file is compressed in a way super13 can't read")
                with z.open(info) as f:     # the size it claims may be wrong
                    contents = f.read(MAX_FILE + 1)
                total += len(contents)
                if len(contents) > MAX_FILE or total > MAX_TOTAL:
                    raise ShareError("the file has too much in it")
                found[tuple(parts)] = contents
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError, ValueError):
        raise ShareError("that isn't a zip file, or it's damaged") from None
    notes = found.pop((CHOICES,), None)
    if notes:
        try:
            choices = json.loads(notes)["choices"]
            choices = {k: {n: v for n, v in c.items() if config._same_type(config.MODULE_DEFAULTS[n], v)}
                       for k, c in choices.items()}
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            choices = {}
    # Someone may have zipped the folder that their modules are in.
    tops = {p[0] for p in found if len(p) > 1}
    if len(tops) == 1 and (*tops, modules.FILE) not in found:
        found = {p[1:]: c for p, c in found.items() if len(p) > 1}
    out = {}
    for parts, contents in found.items():
        if len(parts) > 1 and (parts[0], modules.FILE) in found and len(parts) <= modules.MAX_DEPTH + 1:
            out.setdefault(parts[0], {})["/".join(parts[1:])] = contents
    if not out:
        raise ShareError(f"there are no modules in that file. Each should be a folder with a {modules.FILE} in it")
    if len({n.lower() for n in out}) < len(out):
        raise ShareError("the file has two modules with the same name")
    return out, choices


def unpack(data, replace=False, config_path=None):
    """Install the modules in a zip. Returns {"added", "replaced", "same",
    "kept", "problems", "old"}: lists of modules, those kept being different
    ones that are already here; what's wrong; and where replaced ones went.
    Raises ShareError or OSError."""
    with _importing:
        return _install(*_unpack(data), replace, config_path)


def _install(new, choices, replace, config_path):
    root = modules.folders()[0]
    told = {"added": [], "replaced": [], "same": [], "kept": [], "problems": [], "old": ""}
    os.makedirs(root, exist_ok=True)
    have = {n.lower(): n for n in os.listdir(root)}
    # Beside the modules folder, so that moving them in takes no time.
    work = tempfile.mkdtemp(prefix=".importing-", dir=os.path.dirname(root))
    try:
        for name in sorted(new, key=str.lower):
            folder = os.path.join(work, name)
            for path, contents in new[name].items():
                where = os.path.join(folder, *path.split("/"))
                os.makedirs(os.path.dirname(where), exist_ok=True)
                with open(where, "wb") as f:
                    f.write(contents)
            found, problems = modules.scan_one(folder)
            told["problems"] += problems
            if not any(f.label == name for f in found):
                continue        # it wouldn't work here either
            old = have.get(name.lower())
            here = os.path.join(root, old or name)
            if old and _files(here)[0] == new[name]:
                told["same"].append(name)
            elif old and not replace:
                told["kept"].append(name)
            elif old:
                told["old"] = told["old"] or _old_folder()
                shutil.move(here, os.path.join(told["old"], old))
                os.rename(folder, os.path.join(root, name))
                told["replaced"].append(name)
            else:
                os.rename(folder, here)
                told["added"].append(name)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    _choose(choices, {n.lower() for n in told["added"] + told["replaced"]}, told, config_path)
    return told


def _old_folder():
    state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    parent = os.path.join(state, "super13")
    os.makedirs(parent, exist_ok=True)
    return tempfile.mkdtemp(prefix=time.strftime("replaced-modules-%Y%m%d-%H%M%S-"), dir=parent)


def _choose(choices, names, told, config_path):
    """Carry over the choices for modules that were just installed, unless the
    config already has its own."""
    choices = {k: c for k, c in choices.items() if c and k.lower().split("/")[0] in names}
    if not choices:
        return

    def apply(settings):
        taken = {k.strip("/").lower() for k in settings["modules"]}
        for key, choice in choices.items():
            if key.lower() not in taken:
                settings["modules"][key] = {**config.MODULE_DEFAULTS, **choice}
    try:
        config.update(apply, config_path)
    except config.ConfigError as e:
        told["problems"].append(f"which are on, and their times, weren't carried over: {e}")


# ----------------------------------------------------------- command line

def export_command(names, output):
    settings, _ = config.load()
    data, packed, others = pack(names, settings["modules"])
    output = output or file_name()
    with open(output, "wb") as f:
        f.write(data)
    print(f"Saved {len(packed)} modules in {output}: {', '.join(packed)}")
    if others:
        print(f"{others} other files in their folders aren't part of a module, so they were left out")
    return 0


def import_command(path, replace):
    with open(path, "rb") as f:
        told = unpack(f.read(MAX_ZIP + 1), replace)
    for key, text in (("added", "Added"), ("replaced", "Replaced"), ("same", "Already here"),
                      ("kept", "Not changed, as you have different ones with these names")):
        if told[key]:
            print(f"{text}: {', '.join(told[key])}")
    if told["kept"]:
        print("To use the ones in the file instead, add --replace")
    if told["old"]:
        print(f"Your old ones are in {told['old']}")
    if told["problems"]:
        print("Problems:", *(f"  {p}" for p in told["problems"]), sep="\n")
    return 1 if told["problems"] else 0
