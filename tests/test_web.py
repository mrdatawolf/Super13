import base64
import http.client
import io
import json
import re
import os
import shutil
import socket
import tempfile
import threading
import time
import unittest
from unittest import mock

from PIL import Image

from super13 import cli, config, keyboard, modules, mouse, service, web, workers
from super13.screens.transitions import TRANSITIONS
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
        w = web.WebWorker("p", settings, mock.Mock(media=self.media, notices=None))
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
        r, page = self.ask("GET", "/")
        self.assertEqual(r.status, 200)
        for path in re.findall(r'(?:script src|stylesheet" href)="(.*?)"', page.decode()):
            self.assertEqual(self.ask("GET", path)[0].status, 200, path)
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

    def test_scripts_on_a_page_share_no_names(self):
        # They share one scope, so using a name twice stops the whole page.
        for page in ("index.html", "setup.html"):
            with open(os.path.join(server.FOLDER, page)) as f:
                scripts = re.findall(r'script src="/(.*?)"', f.read())
            self.assertTrue(scripts)
            owner = {}
            for script in scripts:
                with open(os.path.join(server.FOLDER, script)) as f:
                    code = f.read()
                names = re.findall(r"^(?:async )?(?:function\*?|class) +([\w$]+)", code, re.MULTILINE)
                for line in re.findall(r"^(?:const|let|var) (.*?);[ \t]*(?://[^\n]*)?$", code, re.MULTILINE | re.DOTALL):
                    line = re.sub(r"//.*", "", line)
                    while (plain := re.sub(r"\([^()]*\)|\[[^\[\]]*\]|\{[^{}]*\}", "", line)) != line:
                        line = plain
                    line = re.split(r"[(\[{]", line)[0]     # the start of a longer function
                    names += re.findall(r"(?:^|,)\s*([\w$]+)\s*(?==(?!=)|,|$)", line)
                for name in names:
                    self.assertNotIn(name, owner, f"{name} is in {script} and {owner.get(name)}")
                    owner[name] = script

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
        w.stop()
        self.assertEqual(list(told), [])        # open pages are let go
        w.join(5)
        self.assertFalse(w.is_alive())

    def test_the_pages_know_every_transition(self):
        folder = os.path.dirname(web.__file__)
        for name in ("app.js", "setup.js"):
            with open(os.path.join(folder, name)) as f:
                script = f.read()
            for transition in TRANSITIONS:
                self.assertRegex(script, rf'\b{transition}: |"{transition}"', name)

    def test_pages_check_in(self):
        w = self.start()
        phone = {"X-Super13": "1", "User-Agent": "Mozilla/5.0 (Linux; Android 15)"}

        def tell(data, headers=phone):
            return self.ask("POST", "/open", json.dumps(data), headers)[0].status
        self.assertIn("open on=nothing", w.status())
        self.assertEqual(tell({"page": "abc123"}), 204)
        self.assertEqual(tell({"page": "abc123"}), 204)     # the same one again
        self.assertEqual(w.open_on(), ["Android over USB"])
        with mock.patch.object(web, "GONE", 0):
            self.assertEqual(w.open_on(), [])
        self.assertEqual(tell({"page": "abc123", "leaving": True}), 204)
        self.assertEqual(w.open_on(), [])
        for bad in ({}, {"page": 1}, {"page": "../x"}, {"page": "a" * 99}):
            self.assertEqual(tell(bad), 400)
        self.assertEqual(tell({"page": "abc123"}, {}), 404)
        for i in range(web.MAX_PAGES + 5):
            w.check_in(f"page{i}", "x")
        self.assertEqual(len(w.open_on()), web.MAX_PAGES)

    def test_phone_code(self):
        w = self.start()
        told, done = self.messages(), []
        self.assertIsNone(next(told)["code"])
        w.show_phone_code("10.0.0.1", 5000, lambda: bool(done))
        code = next(told)["code"]
        self.assertEqual(code["address"], "http://10.0.0.1:5000/")
        self.assertIn(b"<svg", self.ask("GET", code["src"])[1])
        done.append(1)
        self.assertIsNone(next(told)["code"])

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
                   {"match": "films", "titles": "One", "splash": svg, "series_card": True},
                   {"match": "gold", "titles": "Two", "splash": svg, "series_card": True, "name_color": "#ffd60a"})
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
        self.media.state = track("Two S01E01")
        m = next(x for x in self.messages() if x["opening"]["cards"][-1].get("text") == "TWO")
        self.assertEqual(m["media"]["panel"], {"text": "TWO", "color": "#ffd60a"})
        self.assertEqual(m["opening"]["cards"][-1], m["media"]["panel"])

    def test_opening_starts_with_the_playing(self):
        svg = os.path.join(self.dir, "a.svg")
        with open(svg, "w") as f:
            f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 4"><rect width="8" height="4" fill="#f00"/></svg>')
        settings = config.load("/none")[0]
        settings["displays"] = {"p": {**config.DISPLAY_DEFAULTS, "type": "web"}}
        settings["nowplaying"]["eggs"] = [{**config.EGG_DEFAULTS, "match": "show", "splash": svg}]
        media = FakeMedia()
        sources = mock.Mock(media=media, notices=None)
        w = web.WebWorker("p", settings, None)
        w._load(settings, sources)

        def opening(status, now):
            media.state = track("Show", status)
            w._state = w._look(now)
            with mock.patch("time.monotonic", return_value=now):
                o = w.message()["opening"]
            return o and (o["id"], o["age"])
        self.assertIsNone(opening("Paused", 100))
        started, age = opening("Playing", 109)
        self.assertEqual(age, 0)
        self.assertEqual(opening("Paused", 112), (started, 3))      # it carries on
        self.assertEqual(opening("Playing", 160), (started, 51))
        w._load(settings, sources)          # new artwork or settings: shown again
        again, age = opening("Playing", 161)
        self.assertNotEqual(again, started)
        self.assertEqual(age, 0)

    def test_eight_bit_sends_the_g13s_picture(self):
        w = self.start({"match": "Moon", "splash": "/none"})
        settings = {**w._settings, "eight_bit": True}
        w.apply(settings, w._sources)
        self.media.state = track("Moon")
        for m in self.messages():
            if m.get("lcd") and m["media"]:
                break
        self.assertEqual((m["screen"], m["media"]["status"], m["opening"]), ("nowplaying", "Playing", None))
        self.assertEqual((m["lcd"]["width"], m["lcd"]["height"]), (160, 43))
        img = Image.frombytes("1", (160, 43), base64.b64decode(m["lcd"]["bits"]))
        self.assertTrue(img.getbbox())
        w.apply({**settings, "eight_bit": False}, w._sources)
        for m in self.messages():
            if not m.get("lcd"):
                break
        self.assertEqual(m["media"]["title"], "Moon")

    def test_page_version_changes_with_any_page_file(self):
        def write(name, text):
            with open(os.path.join(self.dir, name), "w") as f:
                f.write(text)
        write("app.js", "1")
        first = web.page_version(self.dir)
        self.assertEqual(web.page_version(self.dir), first)
        write("notes.txt", "1")
        self.assertEqual(web.page_version(self.dir), first)
        write("app.js", "2")
        self.assertNotEqual(web.page_version(self.dir), first)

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

    def test_arduino_command(self):
        with mock.patch("builtins.print") as said, \
                mock.patch.object(cli.control, "request", return_value=None):
            cli.main(["arduino"])
            self.assertIn("off", said.call_args[0][0])
            self.assertNotIn("arduino", config.load()[0]["displays"])
            cli.main(["arduino", "on"])
            self.assertEqual(config.load()[0]["displays"]["arduino"]["type"], "arduino")
            cli.main(["arduino", "off"])
            self.assertIs(config.load()[0]["displays"]["arduino"]["enabled"], False)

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
        for kind in (keyboard, mouse):      # not the real ones
            p = mock.patch.object(kind, "find", lambda: None)
            p.start()
            self.addCleanup(p.stop)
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
        self.assertEqual([d["name"] for d in told["displays"]], ["g13", "phone", "arduino"])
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
                                  "nowplaying": {"player": "vlc"}, "clear_on_exit": False, "eight_bit": True})
        self.assertEqual(status, 200)
        self.assertIs(json.loads(body)["eight_bit"], True)
        self.assertIs(config.load()[0]["eight_bit"], True)
        self.assertIn(["%Y", time.strftime("%Y")], json.loads(body)["date_formats"])
        c = config.load()[0]
        self.assertEqual((c["clock"]["seconds"], c["nowplaying"]["player"], c["clear_on_exit"]),
                         (False, "vlc", False))
        self.assertEqual(self.post({"displays": {"g13": {"brightness": 90, "dim_again": True}}})[0], 200)
        self.assertEqual(config.load()[0]["displays"]["g13"]["brightness"], 90)
        self.assertIs(config.load()[0]["displays"]["g13"]["dim_again"], True)
        before = open(config.CONFIG_PATH).read()
        for bad in ({"clock": {"seconds": 1}}, {"clock": 1}, {"eight_bit": 1}, {"clock": {"x": 1}}, {"x": 1},
                    {"nowplaying": {"eggs": []}}, {"nowplaying": {"player": "a" * 100}},
                    {"nowplaying": {"player": "a\nb"}}, {"port": 80}, {"port": True}, {"port": "x"},
                    {"displays": {"new": {"enabled": True}}}, {"done": 1},
                    {"displays": {"g13": {"device": "/etc/x"}}},
                    {"displays": {"g13": {"brightness": 256}}}, {"displays": {"g13": {"dim_again": 1}}}, {"displays": {"g13": {"brightness": True}}},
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

    def test_keyboard(self):
        self.run_service("first_run = true")
        with mock.patch.object(keyboard, "find", lambda: "/x"):
            told = json.loads(self.ask("GET", "/settings")[1])
        self.assertEqual([d["name"] for d in told["displays"]], ["g13", "phone", "arduino", "keyboard"])
        self.assertEqual(self.post({"displays": {"keyboard": {"after": "#00ff88"}}})[0], 200)
        d = config.load()[0]["displays"]["keyboard"]
        self.assertEqual((d["type"], d["after"]), ("razer", "#00ff88"))
        for bad in ({"keyboard": {"after": "../x"}}, {"keyboard": {"after": 1}}, {"g13": {"after": "wave"}}):
            self.assertEqual(self.post({"displays": bad})[0], 400)

    def test_mouse(self):
        self.run_service("first_run = true")
        with mock.patch.object(mouse, "find", lambda: "/x"):
            told = json.loads(self.ask("GET", "/settings")[1])
        self.assertEqual([d["name"] for d in told["displays"]], ["g13", "phone", "arduino", "mouse"])
        self.assertEqual(self.post({"displays": {"mouse": {"enabled": True}}})[0], 200)
        self.assertEqual(config.load()[0]["displays"]["mouse"]["type"], "redragon")

    def add_modules(self):
        root = os.path.join(self.dir, "modules")
        for name, text in (("Films", 'match = "films"\ntitles = "One, Two"\nseries_card = true\n'
                                     'transition = "scroll"\nsplash_seconds = 1.0'),
                           ("Films/Three", 'match = "three"'), ("Bad", "match = ")):
            os.makedirs(os.path.join(root, name))
            with open(os.path.join(root, name, "module.toml"), "w") as f:
                f.write(text)
        for name, size in (("franchise", (160, 43)), ("logo", (50, 43))):
            Image.new("1", size, 1).save(os.path.join(root, "Films", name + ".png"))
        p = mock.patch.object(modules, "folders", lambda: [root])
        p.start()
        self.addCleanup(p.stop)

    def get(self, path):
        r, body = self.ask("GET", path)
        return r.status, json.loads(body)

    def test_modules(self):
        self.add_modules()
        s = self.run_service("first_run = true")
        _, told = self.get("/modules")
        self.assertEqual([(m["label"], m["enabled"], m["seconds"]) for m in told["modules"]],
                         [("Films", True, 1.0), ("Films/Three", True, 1.0)])
        self.assertEqual(told["modules"][0]["matches"], ["films", "One", "Two"])
        self.assertTrue(told["problems"][0].startswith("Bad: "))
        self.assertEqual(self.post({"modules": {"Films": {"splash_seconds": 2.5}}})[0], 200)
        self.assertEqual(self.post({"modules": {"Films/Three": {"enabled": False}}})[0], 200)
        _, told = self.get("/modules")
        self.assertEqual([(m["enabled"], m["seconds"], m["own_seconds"]) for m in told["modules"]],
                         [(True, 2.5, 2.5), (False, 2.5, 0)])
        s.check_config()
        entries, _ = modules.load(choices=config.load()[0]["modules"])
        self.assertEqual([(e["match"], e["splash_seconds"]) for e in entries], [("films", 2.5)])
        for bad in ({"Nope": {"enabled": True}}, {"Films": {"enabled": 1}}, {"Films": 1},
                    {"Films": {"splash_seconds": 61}}, {"Films": {"splash_seconds": -1}},
                    {"Films": {"splash_seconds": float("nan")}}, {"Films": {"splash_seconds": "2"}},
                    {"Films": {"match": "x"}}):
            self.assertEqual(self.post({"modules": bad})[0], 400, bad)
        # back to how they come: nothing is left in the config
        self.post({"modules": {"Films": {"splash_seconds": 0}, "Films/Three": {"enabled": True}}})
        self.assertEqual(config.load()[0]["modules"], {})

    def test_modules_to_and_from_a_file(self):
        self.add_modules()
        s = self.run_service("first_run = true")
        r, data = self.ask("GET", "/modules.zip")
        self.assertEqual(r.getheader("Content-Type"), "application/zip")
        self.assertIn("attachment", r.getheader("Content-Disposition"))
        shutil.move(os.path.join(self.dir, "modules", "Films"), os.path.join(self.dir, "moved"))
        header = {"X-Super13": "1"}
        self.assertEqual(self.ask("POST", "/modules.zip", data)[0].status, 404)
        r, body = self.ask("POST", "/modules.zip", data, header)
        self.assertEqual((r.status, json.loads(body)["added"]), (200, ["Films"]))
        self.assertEqual(self.get("/modules")[1]["modules"][0]["label"], "Films")
        with open(os.path.join(self.dir, "modules", "Films", "module.toml"), "a") as f:
            f.write("\n")
        for path, key in (("/modules.zip", "kept"), ("/modules.zip?replace=1", "replaced")):
            with mock.patch.dict(os.environ, XDG_STATE_HOME=os.path.join(self.dir, "state")):
                self.assertEqual(json.loads(self.ask("POST", path, data, header)[1])[key], ["Films"])
        r, body = self.ask("POST", "/modules.zip", b"hello", header)
        self.assertEqual(r.status, 400)
        self.assertIn("zip", json.loads(body)["error"])
        self.post({"done": True})
        config.update(lambda c: c["displays"].update(
            phone={**config.DISPLAY_DEFAULTS, "type": "web"}))
        s.check_config()
        self.assertEqual(self.ask("POST", "/modules.zip", data, header)[0].status, 403)

    def test_previews(self):
        self.add_modules()
        s = self.run_service('first_run = true\n[modules."films/three"]\nenabled = false')
        status, told = self.get("/preview.json?module=Films")
        self.assertEqual((status, told["title"]), (200, "One S01E01"))
        self.assertEqual(told["show"]["opening"]["cards"][1], {"text": "ONE"})
        self.assertEqual(told["show"]["media"]["title"], "S01E01")
        self.assertEqual(self.ask("GET", told["show"]["opening"]["cards"][0]["src"])[0].status, 200)
        self.assertEqual(self.get("/preview.json?title=Two+S01E02")[1]["module"], "Films")
        self.assertEqual(self.get("/preview.json?title=Three")[0], 404)     # it's off
        self.assertEqual(self.get("/preview.json?module=Films/Three")[1]["title"], "Three S01E01")
        for bad in ("", "?module=Nope", "?title=" + "a" * 300, "?title=Else"):
            self.assertTrue(self.get("/preview.json" + bad)[1]["error"])
        r, body = self.ask("GET", "/preview.gif?module=Films")
        with Image.open(io.BytesIO(body)) as gif:
            self.assertEqual((gif.format, gif.size), ("GIF", (640, 172)))
            self.assertGreater(gif.n_frames, 20)
        self.assertIn("frame-ancestors 'self'",
                      self.ask("GET", "/preview")[0].getheader("Content-Security-Policy"))
        self.post({"done": True})
        config.update(lambda c: c["displays"].update(
            phone={**config.DISPLAY_DEFAULTS, "type": "web"}))
        s.check_config()
        for path in ("/modules", "/preview", "/preview.json?module=Films", "/preview.gif"):
            self.assertEqual(self.ask("GET", path)[0].status, 403, path)

    def test_previews_on_displays(self):
        self.add_modules()
        for eight_bit in (False, True):
            with self.subTest(eight_bit=eight_bit):
                png = os.path.join(self.dir, "out.png")
                s = self.run_service(
                    f"first_run = true\neight_bit = {str(eight_bit).lower()}\n"
                    f'[displays.file]\ndevice = "{png}"\nscreen = "clock"\n'
                    '[displays.phone]\ntype = "web"\nscreen = "clock"\n')
                header = {"X-Super13": "1"}

                def send(data):
                    r, body = self.ask("POST", "/preview", json.dumps(data), header)
                    return r.status, body
                file, phone = s.workers["file"], s.workers["phone"]

                def shown():
                    return file.shown, phone.shown

                def wait(wanted):
                    end = time.monotonic() + 5
                    while shown() != wanted and time.monotonic() < end:
                        time.sleep(0.01)
                    self.assertEqual(shown(), wanted)
                wait(("clock", "clock"))
                self.assertEqual(json.loads(send({"module": "Films"})[1]), {"displays": []})   # it's off
                self.assertIsNone(file._preview)
                self.assertEqual(self.post({"preview_on_displays": True})[0], 200)
                s.check_config()
                self.assertEqual(json.loads(send({"module": "Films"})[1]), {"displays": ["file"]})
                wait(("nowplaying", "nowplaying"))
                told = phone.message()
                if eight_bit:
                    self.assertTrue(told["busy"])
                else:
                    card = told["opening"]["cards"][0]["src"]
                    s.site._art = {}
                    self.assertEqual(self.ask("GET", card)[0].status, 200)
                self.assertEqual(send({"stop": True})[0], 200)
                wait(("clock", "clock"))
                send({"title": "One S01E01"})
                wait(("nowplaying", "nowplaying"))
                file._preview.until = 0     # it ends by itself, for all of them
                wait(("clock", "clock"))
                self.assertEqual(send({"title": "Else"})[0], 404)
                self.assertEqual(send({"title": 1})[0], 400)
                self.assertEqual(self.ask("POST", "/preview", "{}")[0].status, 404)
                self.post({"done": True})
                s.check_config()
                self.assertEqual(send({"module": "Films"})[0], 403)
                s.stop()

    def test_qr_code(self):
        self.run_service("first_run = true")
        r, body = self.ask("GET", "/qr.svg")
        self.assertEqual((r.status, r.getheader("Content-Type")), (200, "image/svg+xml"))
        self.assertIn(b"<path", body)
        self.post({"done": True})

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
