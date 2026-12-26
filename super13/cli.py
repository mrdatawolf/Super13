# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""The super13 command."""
import argparse
import os
import signal
import sys

from . import __version__, config, control
from .screens import SCREENS

SCREEN_NAMES = ["auto", *SCREENS]


def cmd_run(args):
    from . import service
    # Make SIGTERM (systemctl stop) run the cleanup.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    if args.config == config.CONFIG_PATH and not os.path.exists(args.config):
        cmd_migrate(args)   # first run: bring g13-display's settings along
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
        settings, problems = config.load()
        for p in problems:
            print(f"warning: config: {p}", file=sys.stderr)
        if args.display and args.display not in settings["displays"]:
            sys.exit(f"super13: no display {args.display!r} in the config")
        for name in [args.display] if args.display else settings["displays"]:
            settings["displays"][name]["screen"] = args.name
        config.save(settings)
        print(f"saved in {config.CONFIG_PATH}")
        if control.request("status") is None:
            return 0
    return _send(" ".join(["screen", args.name, *([args.display] if args.display else [])]))


def cmd_phone(args):
    from . import web
    settings, problems = config.load()
    for p in problems:
        print(f"warning: config: {p}", file=sys.stderr)
    pages = {n: d for n, d in settings["displays"].items() if d["type"] == "web"}
    if args.switch:
        if not pages:
            if "phone" in settings["displays"]:
                sys.exit("super13: the display called phone isn't a web page; add one by hand")
            pages = {"phone": {**config.DISPLAY_DEFAULTS, "type": "web"}}
            settings["displays"].update(pages)
        for d in pages.values():
            d["enabled"] = args.switch == "on"
        config.save(settings)
        print(f"turned {args.switch} in {config.CONFIG_PATH}")
    pages = {n: d for n, d in pages.items() if d["enabled"]}
    if not pages:
        if not args.switch:
            print("The phone page is off. Turn it on with: super13 phone on")
        return 0
    for name, d in pages.items():
        try:
            host, port = web.address(d["device"])
        except OSError as e:
            sys.exit(f"super13: {name}: {e}")
        if host == "0.0.0.0":
            host = web.own_address() or "localhost"
        print(f"\nOn a phone on the same network, open:\n\n    http://{host}:{port}/{web.key()}\n")
    print("Anyone with this address can see what's playing and control the player.")
    if control.request("status") is None:
        print("The service isn't running, so the page won't open yet.")
    return 0


def cmd_migrate(args):
    if os.path.exists(config.CONFIG_PATH):
        print(f"{config.CONFIG_PATH} already exists; left as it is")
        return 0
    try:
        settings, problems = config.from_g13()
    except FileNotFoundError:
        print("no g13-display settings to copy; the defaults will be used")
        return 0
    for p in problems:
        print(f"warning: {p}", file=sys.stderr)
    config.save(settings)
    print(f"copied g13-display's settings to {config.CONFIG_PATH}")
    return 0


def cmd_module_check(args):
    from . import moduletool
    return moduletool.check(args.folder)


def cmd_module_preview(args):
    from . import moduletool
    return moduletool.preview(args.title, args.output, args.module)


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

    p = sub.add_parser("migrate", help="copy the older g13-display's settings, if there are "
                                       "no super13 settings yet")
    p.set_defaults(func=cmd_migrate)

    p = sub.add_parser("module", help="check or preview easter-egg modules")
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

    sub.add_parser("g13", help="G13 tools: test patterns, text, images, artwork, backlight")

    args = ap.parse_args(argv)
    return args.func(args)
