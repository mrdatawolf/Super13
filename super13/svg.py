# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Drawing SVG files that may come from strangers.

check() accepts only a list of plain drawing features. Anything else, such as
scripts, event handlers, links to files or websites and embedded pages, is
refused rather than cleaned up. render() checks again, then draws with librsvg
(which has no script support) in a separate process with limits on time and
memory, for files made to be endlessly slow or large to draw.
"""
import functools
import os
import re
import subprocess
import sys
from xml.parsers import expat

from PIL import Image

MAX_BYTES = 1024 * 1024
MAX_ELEMENTS = 50_000       # counting everything drawn again by references
MAX_DEPTH = 100
TIMEOUT = 10                # seconds to draw one file

SVG = "http://www.w3.org/2000/svg"
ELEMENTS = set("""
    svg g defs symbol use title desc metadata style switch
    path rect circle ellipse line polyline polygon text tspan
    linearGradient radialGradient stop clipPath mask pattern marker
""".split())
GRADIENTS = {"linearGradient", "radialGradient"}
# Notes that drawing programs leave in their files. Never drawn.
EDITOR_NAMESPACES = (
    "http://www.inkscape.org/namespaces/", "http://sodipodi.sourceforge.net/",
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#", "http://creativecommons.org/ns#",
    "http://web.resource.org/cc/", "http://purl.org/dc/", "http://ns.adobe.com/",
    "http://www.bohemiancoding.com/sketch/", "http://www.serif.com/",
)
URL = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.IGNORECASE | re.DOTALL)
LOCAL = re.compile(r"#[^\s'\"()\\<>]+")


class SvgError(Exception):
    """Why an SVG can't be used."""


def _css_references(css):
    """Names that css refers to inside the file. Refuses all other links."""
    if "\\" in css:
        raise SvgError("has escaped characters in its styles")
    if "@" in css:
        raise SvgError("has an @ rule in its styles")
    if re.search(r"(image|image-set|src|expression|element)\s*\(|javascript:", css, re.IGNORECASE):
        raise SvgError("has a link or program in its styles")
    found = []
    for m in URL.finditer(css):
        if not LOCAL.fullmatch(m[2]):
            raise SvgError(f"links to something outside the file ({m[2][:60]!r})")
        found.append(m[2][1:])
    if len(re.findall(r"url\s*\(", css, re.IGNORECASE)) != len(found):
        raise SvgError("has a link that can't be understood")
    return found


class _Checker:
    def __init__(self):
        self.stack = []         # the ids of the open elements, "" for none
        self.names = []         # and their names
        self.kinds = {}         # id: element name
        self.count = {}         # id: number of elements inside, with itself
        self.refs = {}          # id: ids referred to from inside
        self.root_id = None
        self.style = []
        self.style_refs = []

    def start(self, tag, attrs):
        namespace, _, name = tag.rpartition(" ")
        if not self.stack and (namespace, name) != (SVG, "svg"):
            raise SvgError("isn't an SVG drawing")
        if namespace != SVG:
            if not namespace.startswith(EDITOR_NAMESPACES):
                raise SvgError(f"contains something that isn't SVG (<{name}>)")
        elif name not in ELEMENTS:
            raise SvgError(f"uses <{name}>, which isn't allowed")
        if len(self.stack) >= MAX_DEPTH:
            raise SvgError("is nested too deeply")

        ident = "" if self.stack else "/"       # "/" stands for the whole file
        refs = []
        for key, value in attrs.items():
            short = key.rpartition(" ")[2].lower()
            if short.startswith("on"):
                raise SvgError(f"has a program in it ({short})")
            if short == "base":
                raise SvgError("changes where its links point (base)")
            if namespace == SVG and short in ("href", "src"):
                if not LOCAL.fullmatch(value.strip()):
                    raise SvgError(f"links to something outside the file ({value[:60]!r})")
                refs.append(value.strip()[1:])
            elif namespace == SVG and (short == "style" or "(" in value):
                refs += _css_references(value)
            if key == "id":
                if self.stack:
                    ident = value
                else:
                    self.root_id = value
        if ident:
            if ident in self.count:
                raise SvgError(f"uses the id {ident[:60]!r} twice")
            self.kinds[ident], self.count[ident], self.refs[ident] = name, 0, []
        self.stack.append(ident)
        self.names.append((namespace, name))
        for i in self.stack:
            if i:
                self.count[i] += 1
                self.refs[i] += refs

    def end(self, tag):
        if self.names[-1] == (SVG, "style"):
            self.style_refs += _css_references("".join(self.style))
            self.style.clear()
        self.stack.pop()
        self.names.pop()

    def text(self, data):
        if self.names and self.names[-1] == (SVG, "style"):
            self.style.append(data)

    def finish(self):
        # Styles apply to any number of elements, so what they refer to isn't
        # counted below. Gradients are always cheap.
        for ref in self.style_refs:
            if self.kinds.get(ref, "linearGradient") not in GRADIENTS:
                raise SvgError("refers to more than colours in its <style>")
        # Things that draw other things several times, several levels deep, can
        # turn a tiny file into billions of shapes.
        total = {}

        def cost(ident, active):
            if ident in active or ident == self.root_id or len(active) > MAX_DEPTH:
                raise SvgError("refers to itself")
            if ident not in total:
                total[ident] = self.count.get(ident, 0) + sum(
                    cost(r, active | {ident}) for r in self.refs.get(ident, ()))
            return total[ident]

        if cost("/", frozenset()) > MAX_ELEMENTS:
            raise SvgError("has too many shapes")


def check(data):
    """Raise SvgError unless data (bytes) is a plain, self-contained drawing."""
    if len(data) > MAX_BYTES:
        raise SvgError(f"is over {MAX_BYTES // 1024} KB")
    if data[:2] == b"\x1f\x8b":
        raise SvgError("is compressed; save it as plain SVG")

    def refuse(reason):
        def handler(*_):
            raise SvgError(reason)
        return handler

    def doctype(name, system, public, has_subset):
        if has_subset:
            raise SvgError("defines its own XML entities; save it as plain SVG")

    checker = _Checker()
    # The encoding is fixed: another reader mustn't see different text.
    parser = expat.ParserCreate("UTF-8", " ")
    parser.buffer_text = True
    parser.StartElementHandler = checker.start
    parser.EndElementHandler = checker.end
    parser.CharacterDataHandler = checker.text
    parser.StartDoctypeDeclHandler = doctype
    parser.EntityDeclHandler = refuse("defines its own XML entities")
    parser.ProcessingInstructionHandler = refuse("has a processing instruction")
    head = re.match(rb"\s*(?:\xef\xbb\xbf)?\s*<\?xml[^>]*encoding\s*=\s*['\"]([^'\"]*)", data)
    if head and head[1].lower() not in (b"utf-8", b"us-ascii", b"ascii"):
        raise SvgError("isn't UTF-8 text")
    try:
        parser.Parse(data, True)
    except expat.ExpatError as e:
        raise SvgError(f"is damaged: {e}") from None
    checker.finish()


# Runs on its own: reads the SVG from stdin and writes "WIDTH HEIGHT STRIDE\n"
# and the pixels to stdout.
_DRAW = r"""
import resource, sys
resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))
resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
try:
    import cairo, gi
    gi.require_version("Rsvg", "2.0")
    from gi.repository import Rsvg
except (ImportError, ValueError):
    sys.exit(3)
box = int(sys.argv[1]), int(sys.argv[2])
handle = Rsvg.Handle.new_from_data(sys.stdin.buffer.read())
known, w, h = handle.get_intrinsic_size_in_pixels()
if not known or w <= 0 or h <= 0:
    dims = handle.get_intrinsic_dimensions()
    if dims.out_has_viewbox:
        w, h = dims.out_viewbox.width, dims.out_viewbox.height
    else:
        w, h = box
if not (w > 0 and h > 0):
    sys.exit(4)
scale = min(box[0] / w, box[1] / h)
w, h = max(1, round(w * scale)), max(1, round(h * scale))
surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
view = Rsvg.Rectangle()
view.x, view.y, view.width, view.height = 0, 0, w, h
handle.render_document(cairo.Context(surface), view)
surface.flush()
sys.stdout.buffer.write(b"%d %d %d\n" % (w, h, surface.get_stride()) + bytes(surface.get_data()))
"""


@functools.lru_cache(maxsize=256)
def _draw(data, box):
    """(size, stride, pixels), or a string saying what went wrong."""
    try:
        check(data)
        p = subprocess.run([sys.executable, "-I", "-c", _DRAW, str(box[0]), str(box[1])],
                           input=data, capture_output=True, timeout=TIMEOUT, cwd="/",
                           env={"HOME": os.path.expanduser("~"), "PATH": "/usr/bin:/bin"})
    except SvgError as e:
        return str(e)
    except subprocess.TimeoutExpired:
        return "takes too long to draw"
    except OSError as e:
        return f"can't be drawn: {e}"
    if p.returncode == 3:
        return "needs python3-gobject, python3-cairo and librsvg2 installed"
    head, _, pixels = p.stdout.partition(b"\n")
    if p.returncode or not head:
        return "can't be drawn, or needs too much time or memory"
    w, h, stride = map(int, head.split())
    return (w, h), stride, pixels


def render(data, box):
    """data (bytes) as an RGBA image, as large as fits box. Raises SvgError."""
    drawn = _draw(data, tuple(box))
    if isinstance(drawn, str):
        raise SvgError(drawn)
    size, stride, pixels = drawn
    return Image.frombytes("RGBA", size, pixels, "raw", "BGRa", stride)
