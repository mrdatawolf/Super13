import http.client
import json
import os
import stat
import tempfile
import threading
import time
import unittest
from unittest import mock

from PIL import Image

from super13 import cli, config, web, workers


class FakeMedia:
    error = None

    def __init__(self):
        self.state = None
        self.done = []

    def get(self, now):
        return self.state, now

    def control(self, action):
        self.done.append(action)
        return self.state is not None


def track(title, status="Playing", position=10.0):
    return {"player": "vlc", "status": status, "title": title, "file": "",
            "position": position, "length": 100.0}


class WebTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        for p in (mock.patch.object(config, "CONFIG_DIR", d.name),
                  mock.patch.object(config, "CONFIG_PATH", os.path.join(d.name, "config.toml")),
                  mock.patch.object(web, "POLL_TIME", 0.02), mock.patch.object(web, "log"),
                  mock.patch.object(workers, "log")):
            p.start()
            self.addCleanup(p.stop)

    def start(self, *eggs, **clock):
        settings = config.load("/none")[0]
        settings["displays"] = {"p": {**config.DISPLAY_DEFAULTS, "type": "web",
                                      "device": "127.0.0.1:0"}}
        settings["nowplaying"]["eggs"] = [{**config.EGG_DEFAULTS, **e} for e in eggs]
        settings["clock"].update(clock)
        self.media = FakeMedia()
        w = web.WebWorker("p", settings, mock.Mock(media=self.media))
        w.start()
        self.addCleanup(w.join, 5)
        self.addCleanup(w.stop)
        end = time.monotonic() + 5
        while not w._state and time.monotonic() < end:
            time.sleep(0.01)
        self.port = w._server.server_address[1]
        self.cookie = {"Cookie": f"super13={w.key}"}
        return w

    def ask(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(c.close)
        c.request(method, path, body, self.cookie if headers is None else headers)
        r = c.getresponse()
        return r, (r.read() if r.getheader("Content-Type") != "text/event-stream" else None)

    def messages(self):
        r, _ = self.ask("GET", "/events")
        while line := r.readline():
            if line.startswith(b"data: "):
                yield json.loads(line[6:])

    def test_the_key_is_needed_for_everything(self):
        w = self.start()
        for path in ("/", "/app.js", "/events", "/art/x", "/wrongkey", "/%2e%2e/config.toml"):
            for headers in ({}, {"Cookie": "super13=nope"}, {"Cookie": "super13="},
                            {"Cookie": "super13=\u00e9"}):
                r, body = self.ask("GET", path, headers=headers)
                self.assertEqual(r.status, 403, (path, headers))
                self.assertNotIn(w.key.encode(), body)
        self.assertEqual(self.ask("POST", "/control", '{"action":"next"}',
                                  {"X-Super13": "1"})[0].status, 403)
        self.assertEqual(self.media.done, [])
        r, _ = self.ask("GET", "/" + w.key, headers={})
        self.assertEqual((r.status, r.getheader("Location")), (303, "/"))
        self.assertIn("HttpOnly", r.getheader("Set-Cookie"))
        r, body = self.ask("GET", "/")
        self.assertEqual(r.status, 200)
        self.assertIn("default-src 'none'", r.getheader("Content-Security-Policy"))
        for path in ("/../config.toml", "/index.html", "/__init__.py", "/art/", "/art/../app.js"):
            self.assertEqual(self.ask("GET", path)[0].status, 404, path)

    def test_the_key_is_private_and_kept(self):
        first = web.key()
        self.assertEqual(first, web.key())
        path = os.path.join(self.dir, "web-key")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        with open(path, "w") as f:
            f.write("short")
        self.assertGreaterEqual(len(web.key()), web.KEY_LENGTH)

    def test_controls(self):
        self.start()
        self.media.state = track("X")
        ok = {**self.cookie, "X-Super13": "1"}
        self.assertEqual(self.ask("POST", "/control", '{"action":"playpause"}', ok)[0].status, 204)
        self.assertEqual(self.media.done, ["playpause"])
        for body, headers, want in (
                ('{"action":"next"}', self.cookie, 404),    # as another website would send it
                ('{"action":"Quit"}', ok, 400), ("[]", ok, 400), ("", ok, 400),
                ('"x"', ok, 400), ("{" * 500, ok, 400), ("x" * 2000, ok, 400)):
            self.assertEqual(self.ask("POST", "/control", body, headers)[0].status, want, body[:20])
        self.assertEqual(self.media.done, ["playpause"])

    def test_messages_follow_the_player(self):
        w = self.start()
        told = self.messages()
        self.assertEqual(next(told)["screen"], "clock")
        self.media.state = track("Song")
        m = next(told)
        self.assertEqual((m["screen"], m["media"]["title"]), ("nowplaying", "Song"))
        self.assertAlmostEqual(m["media"]["position"], 10, delta=0.5)
        self.media.state = track("Song", position=60.0)     # someone skipped ahead
        self.assertAlmostEqual(next(told)["media"]["position"], 60, delta=0.5)
        self.media.state = track("Song", "Paused", 60.0)
        self.assertEqual(next(told)["media"]["status"], "Paused")
        w.choose("clock")
        self.assertEqual(next(told)["screen"], "clock")
        self.assertIn("open pages=1", w.status())
        w.stop()
        self.assertEqual(list(told), [])        # open pages are let go
        w.join(5)
        self.assertFalse(w.is_alive())

    def test_steady_playing_sends_nothing(self):
        w = self.start()
        start = time.monotonic()
        with mock.patch.object(FakeMedia, "get", lambda s, now: (
                track("X", position=now - start), now)):
            time.sleep(0.2)
            before = w.revision
            time.sleep(0.4)
            self.assertEqual(w.revision, before)

    def test_openings_and_art(self):
        svg, png, bad = (os.path.join(self.dir, n) for n in ("a.svg", "b.png", "c.svg"))
        with open(svg, "w") as f:
            f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 40">'
                    '<rect width="80" height="40" fill="#f00"/></svg>')
        with open(bad, "w") as f:
            f.write('<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>')
        Image.new("1", (160, 43), 1).save(png)
        self.start({"match": "show", "intro": svg, "splash": png, "logo": bad,
                    "transition": "rain", "splash_seconds": 6.0},
                   {"match": "films", "titles": "One", "splash": svg, "series_card": True})
        self.media.state = track("Show S01E01")
        m = next(x for x in self.messages() if x["opening"])
        o = m["opening"]
        self.assertEqual(o["ends"], [7.2, 13.2])
        self.assertEqual([c["pixels"] for c in o["cards"]], [False, True])
        self.assertEqual([c["ratio"] for c in o["cards"]], [2, 3.7209])
        self.assertIsNone(m["media"]["panel"])      # its picture isn't allowed
        r, body = self.ask("GET", o["cards"][0]["src"])
        self.assertEqual(r.getheader("Content-Type"), "image/svg+xml")
        self.assertIn("sandbox", r.getheader("Content-Security-Policy"))
        r, body = self.ask("GET", o["cards"][1]["src"])
        self.assertTrue(body.startswith(b"\x89PNG"))
        self.media.state = track("One S01E01")
        m = next(x for x in self.messages() if x["opening"]["cards"][-1].get("text") == "ONE")
        self.assertEqual((m["media"]["title"], m["media"]["panel"]), ("S01E01", {"text": "ONE"}))
        self.assertNotEqual(m["opening"]["id"], o["id"])

    def test_addresses(self):
        self.assertEqual(web.address(""), web.DEFAULT_ADDRESS)
        self.assertEqual(web.address("9000"), ("0.0.0.0", 9000))
        self.assertEqual(web.address("127.0.0.1:80"), ("127.0.0.1", 80))
        for bad in ("host", "1.2.3.4:x", "99999"):
            with self.assertRaises(OSError):
                web.address(bad)

    def test_phone_command(self):
        with mock.patch("builtins.print") as said, \
                mock.patch.object(cli.control, "request", return_value=None):
            cli.main(["phone"])
            self.assertIn("off", said.call_args[0][0])
            cli.main(["phone", "on"])
            self.assertEqual(config.load()[0]["displays"]["phone"]["type"], "web")
            self.assertTrue(any(web.key() in str(c) for c in said.call_args_list))
            cli.main(["phone", "off"])
            self.assertIs(config.load()[0]["displays"]["phone"]["enabled"], False)
