# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The super13 command."""
import argparse
import errno
import os
import signal
import sys
import time

from . import __version__, config, control
from .screens import SCREENS

SCREEN_NAMES = ["auto", *SCREENS]


def cmd_run(args):
    from . import service
    # Make SIGTERM (systemctl stop) run the cleanup.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    if args.config == config.CONFIG_PATH and not os.path.exists(args.config):
        cmd_migrate(args)   # first run
    service.run(args.config, args.screen, None if args.no_socket else config.socket_path())
    return 0


def _send(line):
    reply = control.request(line)
    if reply is None:
        sys.exit("super13: the service isn't running")
    status, _, rest = reply.partition("\n")
    if status != "ok":
        sys.exit(f"super13: {status.removeprefix('error ')}")
    if rest:
        print(rest)
    return 0


def cmd_status(args):
    return _send("status")


def cmd_screen(args):
    if args.save:
        def change(settings):
            if args.display and args.display not in settings["displays"]:
                sys.exit(f"super13: no display {args.display!r} in the config")
            for name in [args.display] if args.display else settings["displays"]:
                settings["displays"][name]["screen"] = args.name
        _update(change)
        print(f"saved in {config.CONFIG_PATH}")
        if control.request("status") is None:
            return 0
    return _send(" ".join(["screen", args.name, *([args.display] if args.display else [])]))


def _update(change):
    try:
        return config.update(change)
    except config.ConfigError as e:
        sys.exit(f"super13: {e}")


def _apply():
    """Have the service use the saved config now. Says so if it can't."""
    if control.request("reload") is None:
        print("The service isn't running, so the page won't open yet.")
        return False
    for line in (control.request("status") or "").splitlines():
        if line.startswith("web: ") and not line.startswith(("web: http", "web: off")):
            print(line.removeprefix("web: "))
            return False
    return True


def _address(settings, path=""):
    from .web.server import own_address
    return f"http://{own_address() or 'localhost'}:{settings['web']['port']}/{path}"


def cmd_phone(args):
    def switch(settings):
        pages = [d for d in settings["displays"].values() if d["type"] == "web"]
        if not pages:
            if "phone" in settings["displays"]:
                sys.exit("super13: the display called phone isn't a web page; add one by hand")
            pages = [{**config.DISPLAY_DEFAULTS, "type": "web"}]
            settings["displays"]["phone"] = pages[0]
        for d in pages:
            d["enabled"] = args.switch == "on"

    settings = _update(switch) if args.switch else config.load()[0]
    if args.switch:
        _apply()
    if any(d["type"] == "web" and d["enabled"] for d in settings["displays"].values()):
        print(f"On a phone on the same network, open:\n\n    {_address(settings)}\n")
        if control.request("phonecode") == "ok":
            print("Your displays, and devices that already have it open, show a QR code for a\n"
                  "minute or until another device opens the page.\n")
        if sys.stdout.isatty():
            from . import qr
            print("or scan this with its camera:\n\n" + qr.terminal(_address(settings)) + "\n")
    else:
        print("The phone page is off. Turn it on with: super13 phone on")
    return 0


def cmd_arduino_upload(args):
    from . import uno
    from .displays import arduino
    try:
        program = uno.read_program(args.file or uno.PROGRAM)
        settings = config.load()[0]["displays"].values()
        port = args.port or next((d["device"] for d in settings if d["type"] == "arduino" and d["device"]),
                                 None) or arduino.find()
        if not port:
            sys.exit("super13: no Arduino Uno found. If yours is a copy, give its port, such as\n"
                     "    super13 arduino upload --port /dev/ttyUSB0")
        if not args.yes:
            print(f"This replaces the program on the Arduino Uno at {port}.\n"
                  "The one it has now is saved first.")
            try:
                answer = input("Go ahead? [y/N] ")
            except EOFError:
                answer = ""
            if answer.strip().lower() not in ("y", "yes"):
                print("Nothing was changed.")
                return 1
        released = control.request("release arduino") == "ok"
        try:
            saved = uno.upload(port, program)
        finally:
            if released:
                control.request("reload")
    except OSError as e:
        why = "something else is using it, such as the Arduino IDE" if e.errno == errno.EBUSY else e
        sys.exit(f"super13: {why}")
    if saved:
        print(f"To put the old program back:\n    super13 arduino upload --file {saved}")
    if not args.file:
        print("If the screen isn't in use yet, turn it on with: super13 arduino on")
    return 0


def cmd_arduino(args):
    if args.switch == "upload":
        return cmd_arduino_upload(args)
    if args.file or args.port or args.yes:
        sys.exit("super13: --file, --port and --yes are only for upload")

    def switch(settings):
        from .web.setup import _display
        ours = [d for d in settings["displays"].values() if d["type"] == "arduino"]
        if not ours:
            _display(settings["displays"], "arduino", {})
            ours = [settings["displays"]["arduino"]]
        for d in ours:
            d["enabled"] = args.switch == "on"

    settings = _update(switch) if args.switch else config.load()[0]
    if not any(d["type"] == "arduino" and d["enabled"] for d in settings["displays"].values()):
        if args.switch:
            control.request("reload")
        print("The Arduino screen is off. Turn it on with: super13 arduino on")
        return 0
    if args.switch and control.request("reload") is None:
        print("It's on, but the service isn't running.")
        return 0
    for _ in range(16 if args.switch else 1):       # an Uno takes a few seconds to start
        status = control.request("status") or ""
        said = [line for line in status.splitlines() if " type=arduino " in line]
        if any("device=none" not in line for line in said):
            print("The Arduino screen is on and connected.")
            return 0
        if args.switch:
            time.sleep(0.5)
    print("It's on, but no Uno with the Super13 screen program was found. If it's new,\n"
          "put the program on it with: super13 arduino upload\n\nOtherwise, to see why:\n\n"
          "    journalctl --user -u super13 | grep arduino")
    return 1


def cmd_usb(args):
    def switch(settings):
        from .web.setup import _use_phone_page
        settings["usb"]["enabled"] = args.switch == "on"
        if args.switch == "on":
            _use_phone_page(settings["displays"])

    settings = _update(switch) if args.switch else config.load()[0]
    if args.switch and not _apply():
        return 1
    if not settings["usb"]["enabled"]:
        print("Phones aren't connected over USB. Turn it on with: super13 usb on")
        return 0
    for _ in range(10 if args.switch else 1):       # give it a moment to look
        status = control.request("status") or ""
        said = next((line for line in status.splitlines() if line.startswith("usb: ")), "")
        if said not in ("", "usb: Off"):
            break
        time.sleep(0.5)
    print(said.removeprefix("usb: ") or "The service isn't running.")
    return 0


def cmd_settings(args):
    def change(settings):
        if args.port:
            settings["web"]["port"] = args.port
        if args.switch:
            settings["web"]["settings"] = args.switch != "off"
        if args.switch == "off":
            settings["first_run"] = False

    changing = args.switch or args.port
    settings = _update(change) if changing else config.load()[0]
    ready = _apply() if changing else True
    if not (settings["web"]["settings"] or settings["first_run"]):
        print("The settings page is off. Turn it on with: super13 settings on")
        return 0
    print(f"Settings page:\n\n    {_address(settings, 'setup')}\n")
    if args.switch == "open" and ready:
        import webbrowser
        webbrowser.open(f"http://localhost:{settings['web']['port']}/setup")
    return 0


def cmd_migrate(args):
    if os.path.exists(config.CONFIG_PATH):
        print(f"{config.CONFIG_PATH} already exists; left as it is")
        return 0
    try:
        settings, problems = config.from_g13()
        print("copying g13-display's settings")
    except FileNotFoundError:
        settings, problems = config.load()
    for p in problems:
        print(f"warning: {p}", file=sys.stderr)
    settings["first_run"] = True
    config.save(settings)
    print(f"created {config.CONFIG_PATH}")
    return 0


def _port(text):
    if not text.isdigit() or not 1024 <= int(text) <= 65535:
        raise argparse.ArgumentTypeError("should be 1024 to 65535")
    return int(text)


def cmd_check(args):
    from . import checks
    return checks.run()


def cmd_module_check(args):
    from . import moduletool
    return moduletool.check(args.folder)


def cmd_module_preview(args):
    from . import moduletool
    return moduletool.preview(args.title, args.output, args.module)


def cmd_module_share(args):
    from . import moduleshare
    try:
        if args.tool == "export":
            return moduleshare.export_command(args.names, args.output)
        return moduleshare.import_command(args.file, args.replace)
    except (moduleshare.ShareError, OSError) as e:
        sys.exit(f"super13: {e}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["g13"]:     # has its own subcommands and help
        from . import g13tool
        return g13tool.main(argv[1:])

    ap = argparse.ArgumentParser(prog="super13", description="Screens for small displays")
    ap.add_argument("--version", action="version", version=f"super13 {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("run", help="run the service")
    p.add_argument("--config", default=config.CONFIG_PATH,
                   help=f"config file (default: {config.CONFIG_PATH})")
    p.add_argument("--screen", choices=SCREEN_NAMES,
                   help="show this on every display until the config changes")
    p.add_argument("--no-socket", action="store_true", help="don't listen for control commands")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("status", help="show what each display is doing")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("screen", help="switch screens")
    p.add_argument("name", choices=SCREEN_NAMES)
    p.add_argument("display", nargs="?", help="only this display (default: all)")
    p.add_argument("--save", action="store_true", help="also save it in the config file")
    p.set_defaults(func=cmd_screen)

    p = sub.add_parser("phone", help="show the address of the phone page, or turn it on or off")
    p.add_argument("switch", nargs="?", choices=["on", "off"])
    p.set_defaults(func=cmd_phone)

    p = sub.add_parser("arduino", help="use a color screen on an Arduino Uno, or show how that's going")
    p.add_argument("switch", nargs="?", choices=["on", "off", "upload"],
                   help="upload: put the screen program on the Uno, saving the one it has")
    p.add_argument("--port", help="with upload: the Uno's port, if it isn't found by itself")
    p.add_argument("--file", help="with upload: a .hex or .bin to use instead, such as a saved one")
    p.add_argument("--yes", action="store_true", help="with upload: don't ask first")
    p.set_defaults(func=cmd_arduino)

    p = sub.add_parser("usb", help="use an Android phone over a USB cable, or show how that's going")
    p.add_argument("switch", nargs="?", choices=["on", "off"])
    p.set_defaults(func=cmd_usb)

    p = sub.add_parser("settings", help="show the address of the settings page, or turn it on "
                                        "or off")
    p.add_argument("switch", nargs="?", choices=["on", "off", "open"],
                   help="open: turn it on and open it in a browser")
    p.add_argument("--port", type=_port, help="change the port of the web pages")
    p.set_defaults(func=cmd_settings)

    p = sub.add_parser("migrate", help="create the config if there isn't one, with the older "
                                       "g13-display's settings if there are any")
    p.set_defaults(func=cmd_migrate)

    p = sub.add_parser("check", help="see whether this computer has everything super13 can use")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("module", help="check, preview, export or import easter-egg modules")
    tools = p.add_subparsers(dest="tool", required=True)
    p = tools.add_parser("check", help="find mistakes")
    p.add_argument("folder", nargs="?", help="a module's folder (default: all installed ones)")
    p.set_defaults(func=cmd_module_check)
    p = tools.add_parser("preview", help="save the opening for a title as a picture or animation")
    p.add_argument("title", help='what the player would show, e.g. "Ahsoka S01E01"')
    p.add_argument("--module", metavar="FOLDER", help="use this module instead of the installed ones")
    p.add_argument("-o", "--output", default="super13-preview.png",
                   help="file to write: .png for stills, .gif for an animation "
                        "(default: %(default)s)")
    p.set_defaults(func=cmd_module_preview)
    p = tools.add_parser("export", help="save your modules in a zip file, as a backup or for another computer")
    p.add_argument("names", nargs="*", metavar="NAME", help="only these (default: all of them)")
    p.add_argument("-o", "--output", help="the file to write (default: super13-modules-DATE.zip here)")
    p.set_defaults(func=cmd_module_share)
    p = tools.add_parser("import", help="add the modules in a zip file")
    p.add_argument("file")
    p.add_argument("--replace", action="store_true",
                   help="also replace modules that you already have; the old ones are moved aside")
    p.set_defaults(func=cmd_module_share)

    sub.add_parser("g13", help="G13 tools: test patterns, text, images, artwork, backlight")

    args = ap.parse_args(argv)
    return args.func(args)
