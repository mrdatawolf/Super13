import os
import tempfile
import time
import unittest
from unittest import mock

from PIL import Image

from super13 import config, modules, pictures, svg
from super13.screens import SCREENS

NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'


def drawing(inside, attrs='viewBox="0 0 160 43"', before=""):
    return f"{before}<svg {NS} {attrs}>{inside}</svg>".encode()


RECT = '<rect x="40" y="10" width="80" height="20" fill="#b00"/>'


class CheckTest(unittest.TestCase):
    def test_ordinary_drawings_are_fine(self):
        for inside in (
                RECT, '<g id="a"><path d="M0 0L9 9" style="stroke:#fff;stroke-width:2"/></g>'
                '<use href="#a" x="5"/><use xlink:href="#a"/>',
                '<defs><linearGradient id="g"><stop offset="0" stop-color="red"/></linearGradient>'
                '<linearGradient id="h" xlink:href="#g"/></defs><style>.c{fill:url(#h)}</style>'
                '<path class="c" fill="url( \'#g\' )" transform="scale(2)" d="M0 0"/>',
                '<text font-family="Sans">on @ home</text>',
                '<metadata><r:RDF xmlns:r="http://www.w3.org/1999/02/22-rdf-syntax-ns#"/></metadata>'):
            with self.subTest(inside):
                svg.check(drawing(inside))
        svg.check(drawing(RECT, before='<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE svg PUBLIC '
                          '"-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">'))

    def test_programs_links_and_tricks_are_refused(self):
        many = "".join(f'<g id="g{i}">' + f'<use href="#g{i - 1}"/>' * 10 + "</g>"
                       for i in range(1, 12))
        bad = {
            "script": "<script>alert(1)</script>",
            "script elsewhere": '<s:script xmlns:s="http://www.w3.org/2000/svg">x</s:script>',
            "event": '<rect onclick="x()"/>',
            "event case": '<rect OnLoad="x()"/>',
            "html": '<h:script xmlns:h="http://www.w3.org/1999/xhtml">x</h:script>',
            "no namespace": '<script xmlns="">x</script>',
            "foreignObject": "<foreignObject/>",
            "animation": '<set attributeName="href" to="javascript:x"/>',
            "image": '<image href="data:image/png;base64,AAAA"/>',
            "link": '<a href="#x"/>',
            "use a file": '<use href="file:///etc/passwd#x"/>',
            "use a site": '<use xlink:href="https://example.com/a.svg#x"/>',
            "javascript": '<use href=" javascript:alert(1)"/>',
            "fill from a site": '<rect fill="url(https://example.com/#x)"/>',
            "style from a site": '<rect style="fill:URL(//example.com/x)"/>',
            "unclosed": '<rect style="fill:url(https://example.com/x"/>',
            "import": "<style>@import 'https://example.com/x.css';</style>",
            "import in CDATA": "<style><![CDATA[@import 'x';]]></style>",
            "escaped": r"<style>\40import 'x';</style>",
            "entity for @": "<style>&#64;import 'x';</style>",
            "image-set": '<rect style="fill:image-set(\'https://example.com/x\' 1x)"/>',
            "base": '<g xml:base="https://example.com/"/>',
            "stylesheet": "<?xml-stylesheet href='x.css'?>",
            "itself": '<g id="a"><use href="#a"/></g>',
            "each other": '<g id="a"><use href="#b"/></g><g id="b"><use href="#a"/></g>',
            "billions": '<g id="g0"><rect/></g>' + many,
            "pattern in style": '<pattern id="p"/><style>rect{fill:url(#p)}</style>',
            "deep": "<g>" * 200 + "</g>" * 200,
            "two ids": '<g id="a"/><g id="a"/>',
        }
        for name, inside in bad.items():
            with self.subTest(name), self.assertRaises(svg.SvgError):
                svg.check(drawing(inside))
        whole = {
            "entities": drawing("&b;", before='<!DOCTYPE svg [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]>'),
            "file entity": drawing("&b;", before='<!DOCTYPE svg [<!ENTITY b SYSTEM "/etc/passwd">]>'),
            "html": b"<html><script>x</script></html>", "nothing": b"", "junk": b"\x00\xff",
            "compressed": b"\x1f\x8b\x08", "large": drawing(" " * svg.MAX_BYTES),
            "utf-7": drawing("", before='<?xml version="1.0" encoding="UTF-7"?>'),
            "utf-16": drawing("<script/>").decode().encode("utf-16"),
            "root uses itself": drawing('<use href="#r"/>', attrs='id="r"'),
            "event on root": drawing("", attrs='onload="x()"'),
        }
        for name, data in whole.items():
            with self.subTest(name), self.assertRaises(svg.SvgError):
                svg.check(data)


class DrawTest(unittest.TestCase):
    def test_sizes(self):
        data = drawing(RECT)
        self.assertEqual(svg.render(data, (160, 43)).size, (160, 43))
        self.assertEqual(svg.render(data, (53, 43)).size, (53, 14))
        big = svg.render(data, (1600, 2000))
        self.assertEqual(big.size, (1600, 430))
        self.assertEqual(big.getbbox(), (400, 100, 1200, 300))
        self.assertEqual(big.getpixel((800, 200)), (187, 0, 0, 255))

    def test_a_file_made_to_hang_is_stopped(self):
        dashes = drawing('<path d="M0 0L160 43" stroke="#fff" stroke-dasharray="0.0000001"/>'
                         * 50)
        start = time.monotonic()
        try:
            svg.render(dashes, (160, 43))
        except svg.SvgError:
            pass
        self.assertLess(time.monotonic() - start, svg.TIMEOUT + 1)

    def test_the_drawing_process_is_limited(self):
        svg._draw.cache_clear()
        self.addCleanup(svg._draw.cache_clear)
        start = "import resource, sys\nresource.setrlimit(resource.RLIMIT_CPU, (1, 1))\n"
        for script in (start + "while True: pass", "import time; time.sleep(60)"):
            svg._draw.cache_clear()
            with mock.patch.object(svg, "_DRAW", script), mock.patch.object(svg, "TIMEOUT", 2), \
                    self.assertRaises(svg.SvgError):
                svg.render(drawing(RECT), (160, 43))


class PictureTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = os.path.join(d.name, "Show")
        os.mkdir(self.dir)
        self.write("module.toml", b'match = "show"')
        self.root = d.name

    def write(self, name, data):
        with open(os.path.join(self.dir, name), "wb") as f:
            f.write(data)

    def png(self, name, size, box):
        img = Image.new("1", size)
        img.paste(1, box)
        img.save(os.path.join(self.dir, name))
        return img

    def splash(self, size):
        entries, self.problems = modules.load([self.root])
        c = config.load("/none")[0]
        c["nowplaying"]["eggs"] = entries
        media = mock.Mock(error=None)
        return SCREENS["nowplaying"](c, size, mock.Mock(media=media)).eggs[0]["splash"]

    def test_strong_and_dark_colours_are_lit(self):
        for colour in ("#b00", "#00c", "#000"):
            self.write("splash.svg", drawing(RECT.replace("#b00", colour)))
            self.assertEqual(self.splash((160, 43)).getbbox(), (40, 10, 120, 30), colour)
        self.assertEqual(self.problems, [])

    def test_which_file_is_used(self):
        self.png("splash.png", (160, 43), (0, 0, 5, 5))
        self.assertEqual(self.splash((160, 43)).getbbox(), (0, 0, 5, 5))
        self.write("splash.svg", drawing(RECT))
        self.assertEqual(self.splash((160, 43)).getbbox(), (40, 10, 120, 30))
        self.png("splash.160x43.png", (160, 43), (7, 7, 9, 9))
        self.assertEqual(self.splash((160, 43)).getbbox(), (7, 7, 9, 9))
        self.assertEqual(self.splash((320, 86)).getbbox(), (80, 20, 240, 60))
        self.assertEqual(self.problems, [])

    def test_only_a_sized_file(self):
        self.png("splash.160x43.png", (160, 43), (7, 7, 9, 9))
        self.assertEqual(self.splash((160, 43)).getbbox(), (7, 7, 9, 9))
        self.assertIsNotNone(self.splash((320, 86)))

    def test_a_bad_svg_gives_way_to_a_png(self):
        self.write("splash.svg", drawing("<script/>"))
        self.png("splash.png", (160, 43), (0, 0, 5, 5))
        self.assertEqual(self.splash((160, 43)).getbbox(), (0, 0, 5, 5))
        self.assertEqual(self.problems,
                         ["Show: splash.svg uses <script>, which isn't allowed; ignored"])

    def test_a_sized_file_must_fit_its_name(self):
        self.png("splash.160x43.png", (400, 400), (0, 0, 5, 5))
        self.write("splash.svg", drawing(RECT))
        with mock.patch("builtins.print"):
            self.assertEqual(self.splash((160, 43)).getbbox(), (40, 10, 120, 30))
        self.assertEqual(len(self.problems), 1)
