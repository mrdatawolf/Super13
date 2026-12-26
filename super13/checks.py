# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Whether this computer has what super13 needs: `super13 check`, and the first
thing install.sh does.

This has to run where things are missing, so it uses only what comes with
Python, and nothing newer than Python 3.6.
"""
import glob
import os
import platform
import sys

PYTHON = (3, 11)
PILLOW = (10, 1)
KERNEL = (6, 19)

# What each kind of Linux calls the packages.
PACKAGES = {
    "fedora": {"python": "python3", "pillow": "python3-pillow", "gi": "python3-gobject", "cairo": "python3-cairo",
               "rsvg": "librsvg2", "adb": "android-tools", "font": "google-noto-sans-fonts"},
    "debian": {"python": "python3", "pillow": "python3-pil", "gi": "python3-gi", "cairo": "python3-gi-cairo",
               "rsvg": "gir1.2-rsvg-2.0", "adb": "adb", "font": "fonts-noto-core"},
    "arch": {"python": "python", "pillow": "python-pillow", "gi": "python-gobject", "cairo": "python-cairo",
             "rsvg": "librsvg", "adb": "android-tools", "font": "noto-fonts"},
}
INSTALL = {"fedora": "sudo dnf install", "debian": "sudo apt install", "arch": "sudo pacman -S --needed"}


def _numbers(version):
    """The first two numbers: 6.19.3-200.fc44 gives (6, 19)."""
    out = []
    for part in version.split(".")[:2]:
        digits = ""
        for c in part:
            if not c.isdigit():
                break
            digits += c
        out.append(int(digits or 0))
    return tuple(out)


def _dotted(version):
    return ".".join(map(str, version))


def distro(path="/etc/os-release"):
    """The kind of Linux: fedora, debian or arch, or None for others."""
    names = []
    try:
        with open(path) as f:
            for line in f:
                key, _, value = line.strip().partition("=")
                if key in ("ID", "ID_LIKE"):
                    names += value.strip("\"'").split()
    except OSError:
        pass
    names = ["debian" if n == "ubuntu" else n for n in names]
    return next((n for n in names if n in PACKAGES), None)


# Each check returns (whether it's fine, what to say, the packages to install),
# or SKIP if it can't tell until something else is installed.
SKIP = (True, "", [])

def python():
    now = sys.version_info[:2]
    text = "Python %s at %s" % (_dotted(now), sys.executable)
    return (True, text, []) if now >= PYTHON else (
        False, "%s is too old; it needs %s or later" % (text, _dotted(PYTHON)), ["python"])


def pillow():
    try:
        import PIL
        from PIL import Image, ImageFont  # noqa: F401
        from PIL import _imagingft  # noqa: F401
    except ImportError as e:
        name = getattr(e, "name", "") or ""
        return False, ("Pillow can't draw text on this computer" if "imagingft" in name else
                       "Pillow, which draws everything, isn't installed for %s" % sys.executable), ["pillow"]
    if _numbers(PIL.__version__) < PILLOW:
        return False, "Pillow %s is too old; it needs %s or later" % (PIL.__version__, _dotted(PILLOW)), ["pillow"]
    return True, "Pillow %s" % PIL.__version__, []


def now_playing():
    try:
        from gi.repository import Gio, GLib  # noqa: F401
    except ImportError:
        return False, "Now playing and easter eggs won't work", ["gi"]
    return True, "Now playing", []


def svg_artwork():
    missing = []
    try:
        import gi
    except ImportError:
        missing.append("gi")
    try:
        import cairo  # noqa: F401
    except ImportError:
        missing.append("cairo")
    if "gi" not in missing:
        try:
            gi.require_version("Rsvg", "2.0")
            from gi.repository import Rsvg  # noqa: F401
        except (ImportError, ValueError):
            missing.append("rsvg")
    bad = "Artwork that's in SVG files, like most of it, won't be shown"
    if missing:
        return False, bad, missing
    if python()[0] and pillow()[0]:
        from . import svg
        try:            # the parts may be there but not work together
            svg.render(b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 4"><path d="M0 0h4v4z"/></svg>', (8, 8))
        except svg.SvgError as e:
            return False, "%s: a test drawing %s" % (bad, e), ["cairo", "rsvg"]
    return True, "SVG artwork", []


def font():
    if not (python()[0] and pillow()[0]):
        return SKIP
    from .screens.base import SANS_BOLD, font_path
    if not font_path(SANS_BOLD, "*Sans*Bold.ttf"):
        return False, "No bold font was found, so text will be plainer", ["font"]
    return True, "Fonts", []


def g13():
    kernel = platform.release()
    devices = glob.glob("/sys/bus/hid/devices/0003:046D:C21C.*")
    if _numbers(kernel) < KERNEL:
        return False, "The G13 needs Linux %s or later, and this is %s" % (_dotted(KERNEL), kernel), []
    for path in devices:
        for node in glob.glob(path + "/hidraw/*"):
            if not os.access("/dev/" + os.path.basename(node), os.R_OK | os.W_OK):
                return False, "Your G13 is plugged in, but you aren't allowed to use it (/dev/%s)" % (
                    os.path.basename(node)), []
    return True, "G13 display" + (" (plugged in)" if devices else ""), []


def arduino():
    found = glob.glob("/dev/serial/by-id/usb-Arduino*")
    for path in found:
        if not os.access(path, os.R_OK | os.W_OK):
            return False, ("Your Arduino is plugged in, but you aren't allowed to use it. Run this, then log out and "
                           "in: sudo usermod -aG %s $USER" % _owner(path)), []
    return True, "Arduino screen" + (" (plugged in)" if found else ""), []


def _owner(path):
    import grp
    try:
        return grp.getgrgid(os.stat(path).st_gid).gr_name
    except (OSError, KeyError):
        return "dialout"


def phone_usb():
    if not (python()[0] and pillow()[0]):
        return SKIP
    from .usb import find_adb
    if find_adb():
        return True, "Phone over USB", []
    return False, "A phone can't connect over USB, only over the network", ["adb"]


REQUIRED = (python, pillow)
OPTIONAL = (now_playing, svg_artwork, font, g13, arduino, phone_usb)


def advice(packages, kind=None, image=None):
    """How to install them, as lines."""
    kind = kind or distro()
    packages = list(dict.fromkeys(packages))
    image = os.path.exists("/run/ostree-booted") if image is None else image
    if kind is None:
        return ["your system's packages for: " + ", ".join(PACKAGES["fedora"][p] for p in packages)
                + " (Fedora's names)"]
    out = []
    if image and kind == "fedora":      # such as Bazzite, where dnf can't
        if "adb" in packages:
            packages.remove("adb")
            out.append("brew install --cask android-platform-tools")
        if packages:
            out.insert(0, "rpm-ostree install %s     (then restart the computer)"
                       % " ".join(PACKAGES[kind][p] for p in packages))
        return out
    return ["%s %s" % (INSTALL[kind], " ".join(PACKAGES[kind][p] for p in packages))]


def run():
    """Print what's there and what isn't. Returns 1 if super13 can't run."""
    failed, needed, extra = False, [], []
    for group, wanted in ((REQUIRED, needed), (OPTIONAL, extra)):
        for check in group:
            ok, text, packages = check()
            if text:
                print("  %s %s" % ("ok     " if ok else "MISSING" if group is REQUIRED else "note   ", text))
            wanted += packages
            failed = failed or (group is REQUIRED and not ok)
    for title, packages in (("Super13 needs these to run:", needed),
                            ("Super13 runs without these, but to get the rest:", [p for p in extra if p not in needed])):
        if packages:
            print("\n" + title)
            for line in advice(packages):
                print("  " + line)
    if failed and "pillow" in needed and os.path.realpath(sys.executable) != os.path.realpath("/usr/bin/python3") \
            and os.path.exists("/usr/bin/python3"):
        print("\nThis is %s. Packages from your system are for /usr/bin/python3, which should come first in PATH."
              % sys.executable)
    return 1 if failed else 0
