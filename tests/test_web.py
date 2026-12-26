import http.client
import json
import os
import socket
import tempfile
import threading
import time
import unittest
from unittest import mock

from PIL import Image

from super13 import cli, config, modules, service, web, workers
from super13.web import server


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


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class WebBase(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        for p in (mock.patch.object(config, "CONFIG_DIR", d.name),
                  mock.patch.object(config, "CONFIG_PATH", os.path.join(d.name, "config.toml")),
                  mock.patch.object(modules, "folders", lambda: []),
                  mock.patch.object(server, "LISTEN", "127.0.0.1"),
                  mock.patch.object(server, "log"), mock.patch.object(service, "log"),
                  mock.patch.object(web, "POLL_TIME", 0.02), mock.patch.object(web, "log"),
                  mock.patch.object(workers, "log")):
            p.start()
            self.addCleanup(p.stop)

    def start(self, *eggs, **clock):
        settings = config.load("/none")[0]
        settings["displays"] = {"p": {**config.DISPLAY_DEFAULTS, "type": "web"}}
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
        settings["web"]["port"] = self.port = free_port()
        self.site = server.Site(mock.Mock(workers={"p": w}))
        self.site.apply(settings)
        self.addCleanup(self.site.close)
        return w

    def ask(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(c.close)
        c.request(method, path, body, headers or {})
        r = c.getresponse()
        return r, (r.read() if r.getheader("Content-Type") != "text/event-stream" else None)

    def messages(self):
        r, _ = self.ask("GET", "/events")
        while line := r.readline():
            if line.startswith(b"data: "):
                yield json.loads(line[6:])


class WebTest(WebBase):
    def test_only_known_paths_and_local_names(self):
        self.start()
        r, _ = self.ask("GET", "/")
        self.assertEqual(r.status, 200)
        self.assertIn("default-src 'none'", r.getheader("Content-Security-Policy"))
        for path in ("/../config.toml", "/index.html", "/__init__.py", "/setup.py", "/art/",
                     "/art/../app.js", "/%2e%2e/config.toml"):
            self.assertEqual(self.ask("GET", path)[0].status, 404, path)
        for host, want in (("192.168.1.5:5000", 200), ("[::1]:5000", 200), ("mypc", 200),
                           ("mypc.local:5000", 200), ("evil.example:5000", 403),
                           ("192.168.1.5.evil.example", 403), ("", 403)):
            self.assertEqual(self.ask("GET", "/", headers={"Host": host})[0].status, want, host)
        self.assertEqual(self.ask("POST", "/control", '{"action":"next"}',
                                  {"Host": "evil.example", "X-Super13": "1"})[0].status, 403)
        self.assertEqual(self.media.done, [])

    def test_controls(self):
        self.start()
        self.media.state = track("X")
        ok = {"X-Super13": "1"}
        self.assertEqual(self.ask("POST", "/control", '{"action":"playpause"}', ok)[0].status, 204)
        self.assertEqual(self.media.done, ["playpause"])
        for body, headers, want in (
                ('{"action":"next"}', {}, 404),    # as another website would send it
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

    def test_phone_command(self):
        with mock.patch("builtins.print") as said, \
                mock.patch.object(cli.control, "request", return_value=None):
            cli.main(["phone"])
            self.assertIn("off", said.call_args[0][0])
            cli.main(["phone", "on"])
            self.assertEqual(config.load()[0]["displays"]["phone"]["type"], "web")
            self.assertTrue(any(":5000/" in str(c) for c in said.call_args_list))
            cli.main(["phone", "off"])
            self.assertIs(config.load()[0]["displays"]["phone"]["enabled"], False)

    def test_settings_command(self):
        def web_table():
            return config.load()[0]["web"]
        with mock.patch("builtins.print"), mock.patch("webbrowser.open") as browser, \
                mock.patch.object(cli.control, "request", return_value="ok"):
            cli.main(["settings", "on", "--port", "5050"])
            self.assertEqual(web_table(), {"port": 5050, "settings": True})
            browser.assert_not_called()
            cli.main(["settings", "off"])
            self.assertEqual(web_table(), {"port": 5050, "settings": False})
            cli.main(["settings", "open"])
            browser.assert_called_once_with("http://localhost:5050/setup")
            with open(config.CONFIG_PATH, "w") as f:
                f.write("[web\n")
            for command in (["settings", "on"], ["phone", "on"], ["screen", "clock", "--save"]):
                with self.assertRaises(SystemExit):
                    cli.main(command)
            with open(config.CONFIG_PATH) as f:
                self.assertEqual(f.read(), "[web\n")     # a broken file isn't replaced


class SetupTest(WebBase):
    """The settings page, with the whole service."""

    def run_service(self, text=""):
        self.port = free_port()
        with open(config.CONFIG_PATH, "w") as f:
            f.write(f"{text}\n[web]\nport = {self.port}\n[displays.g13]\nenabled = false\n")
        s = service.Service(config.CONFIG_PATH)
        self.addCleanup(s.stop)
        return s

    def post(self, data, headers=None):
        r, body = self.ask("POST", "/settings", json.dumps(data), headers or {"X-Super13": "1"})
        return r.status, body

    def listening(self):
        with socket.socket() as c:
            return c.connect_ex(("127.0.0.1", self.port)) == 0

    def test_off_unless_asked_for(self):
        s = self.run_service()
        self.assertFalse(self.listening())
        self.assertIn("web: off", s.command("status"))
        config.update(lambda c: c["displays"].update(
            phone={**config.DISPLAY_DEFAULTS, "type": "web"}))
        s.check_config()
        self.assertEqual(self.ask("GET", "/")[0].status, 200)       # the phone page only
        for path in ("/setup", "/setup.js", "/settings"):
            self.assertEqual(self.ask("GET", path)[0].status, 403)
        self.assertEqual(self.post({"clock": {"seconds": False}})[0], 403)
        self.assertTrue(config.load()[0]["clock"]["seconds"])

    def test_first_run(self):
        s = self.run_service("first_run = true")
        r, _ = self.ask("GET", "/")
        self.assertEqual((r.status, r.getheader("Location")), (303, "/setup"))
        self.assertEqual(self.ask("GET", "/setup")[0].status, 200)
        told = json.loads(self.ask("GET", "/settings")[1])
        self.assertTrue(told["first_run"])
        self.assertEqual([d["name"] for d in told["displays"]], ["g13", "phone"])
        self.assertEqual(self.post({"displays": {"phone": {"enabled": True}}})[0], 200)
        self.assertEqual(self.post({"done": True})[0], 200)
        s.check_config()
        self.assertEqual(self.ask("GET", "/setup")[0].status, 403)
        self.assertEqual(self.ask("GET", "/")[0].status, 200)
        c = config.load()[0]
        self.assertEqual((c["first_run"], c["web"]["settings"]), (False, False))

    def test_changes(self):
        self.run_service("first_run = true")
        status, body = self.post({"clock": {"seconds": False, "date_format": "%Y"},
                                  "nowplaying": {"player": "vlc"}, "clear_on_exit": False})
        self.assertEqual(status, 200)
        self.assertIn(["%Y", time.strftime("%Y")], json.loads(body)["date_formats"])
        c = config.load()[0]
        self.assertEqual((c["clock"]["seconds"], c["nowplaying"]["player"], c["clear_on_exit"]),
                         (False, "vlc", False))
        before = open(config.CONFIG_PATH).read()
        for bad in ({"clock": {"seconds": 1}}, {"clock": 1}, {"clock": {"x": 1}}, {"x": 1},
                    {"nowplaying": {"eggs": []}}, {"nowplaying": {"player": "a" * 100}},
                    {"nowplaying": {"player": "a\nb"}}, {"port": 80}, {"port": True}, {"port": "x"},
                    {"displays": {"new": {"enabled": True}}}, {"done": 1},
                    {"displays": {"g13": {"device": "/etc/x"}}},
                    {"displays": {"g13": {"screen": "x"}}}, {"displays": {"g13": {"screen": []}}},
                    {"clock": {"seconds": True}, "x": 1}):
            status, body = self.post(bad)
            self.assertEqual(status, 400, bad)
            self.assertTrue(json.loads(body)["error"])
        self.assertEqual(self.post({"clock": {"seconds": True}}, {"X-Other": "1"})[0], 404)
        self.assertEqual(open(config.CONFIG_PATH).read(), before)
        with open(config.CONFIG_PATH, "a") as f:
            f.write("oops")
        status, body = self.post({"clock": {"seconds": True}})
        self.assertEqual(status, 400)
        self.assertIn("mistake", json.loads(body)["error"])

    def test_ports(self):
        with socket.socket() as other:
            other.bind(("127.0.0.1", 0))
            other.listen()
            taken = other.getsockname()[1]
            s = self.run_service("first_run = true")
            status, body = self.post({"port": taken})
            self.assertEqual(status, 400)
            self.assertIn("another program", json.loads(body)["error"])
            old, new = self.port, free_port()
            self.assertEqual(self.post({"port": new})[0], 200)
            s.check_config()
            self.assertFalse(self.listening())
            self.port = new
            self.assertTrue(self.listening())
            config.update(lambda c: c["web"].update(port=taken))    # by hand, unchecked
            s.check_config()
            self.assertIn(f"web: port {taken} is being used", s.command("status"))
        s.check_config()        # it's free now
        self.assertIn(f":{taken}/ settings page=on", s.command("status"))
