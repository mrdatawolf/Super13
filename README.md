# Super13

Puts a clock, what's playing and (later) PC stats on small displays. It grew
out of `g13-display`, which did this for the Logitech G13 only.
Super13 can run several displays at once, each with its own screen.

**Status:** the G13 does everything the original did. There is
a web page display for phones, a color screen on an Arduino Uno, and PC stats on
all of them. Other USB LCDs come next.

![A slide show of the settings page, the clock, PC stats and now playing, then easter-egg transitions on a phone and on the G13](docs/slideshow.gif)

The film and show modules pictured are the author's own and aren't included; only
[Moon Snails](examples/MoonSnails) is. They're shown as examples of what a
[module](MODULES.md) can do. Names and logos belong to their owners, who have no
connection with Super13.

## Install

You need Linux 6.19 or later (for the kernel's G13 driver), Python 3.11 or
later, Pillow, and `python3-gobject` for now playing. SVG artwork also needs
`python3-cairo` and `librsvg2`. Bazzite and Fedora
desktops already have the Python packages. The installer checks all this before
it changes anything, and says what to install if something is missing.

```sh
./install.sh            # copy to ~/.local/share/super13, link the command,
                        # install the user service (doesn't start it)
./install.sh --enable   # also switch from g13-display to super13
./install.sh --check    # only check this computer; `super13 check` does it later
```

The first install or run copies your `g13-display` settings. The old program, its
settings and its artwork are left in place, so you can switch back:

```sh
systemctl --user disable --now super13
systemctl --user enable --now g13-display
```

To try it from the repo without installing, stop any running service and use
`bin/super13 run`. Its log is `journalctl --user -u super13 -f` once installed.

## Use

```sh
super13 status                    # the running version, and what each display is doing
super13 --version                 # the installed version, from VERSION.txt
super13 screen clock              # on every display, until the config changes
super13 screen nowplaying g13     # on one display
super13 screen auto --save        # also save it
super13 g13 --help                # G13 test patterns, text, artwork, backlight
```

The screens are `clock`, `nowplaying` and `stats`. `auto` shows now playing while
a player is playing or paused, or a [Steam game](#steam-games) is running. Otherwise it shows the display's `idle` choice:
the clock, PC stats, or both in turn.

## Settings

The settings page is the easy way to change things. It's on after a fresh install
until you press "Finish setup", and off after that unless you turn it on:

```sh
super13 settings open     # turn it on and open it in a browser
super13 settings on       # turn it on and print its address
super13 settings off
```

"Super13 Settings" in the app menu does the same as `open`. While the page is
on, anyone on your network can open it, so turn it off when you've finished.

The page changes `~/.config/super13/config.toml`, which you can also edit by
hand. Every setting is optional, and changes are picked up within a second. The
page and the commands rewrite the file, so comments of your own aren't kept.

```toml
first_run = false       # true until setup is finished
clear_on_exit = true
eight_bit = false       # the G13's black and white pictures on every display
preview_on_displays = false     # the settings page's previews play on the displays too

[web]
port = 5000             # for the phone page and the settings page
settings = false        # whether the settings page is available

[usb]                   # an Android phone on a cable
enabled = false
open_page = true

[displays.g13]          # on by default; the name is up to you
type = "g13"            # g13 | arduino | razer | redragon | file | web
enabled = true
screen = "auto"         # auto | clock | nowplaying | stats
idle = "clock"          # when nothing is playing: clock | stats | both
device = ""             # empty finds the G13
brightness = 60         # its light is raised to this (up to 255) while an easter egg opens; 0 = never
dim_again = false       # whether to put the light back as it was afterwards

[displays.preview]      # a PNG file, for trying things without hardware
type = "file"
device = "/tmp/preview.png"

[clock]
twelve_hour = false
seconds = true
date = true
date_format = "%a %b %d %Y"

[stats]
fahrenheit = false

[nowplaying]
player = ""             # e.g. "vlc"; empty means whichever is playing
show_clock = true
show_paused = true

[steam]
enabled = true          # an opening when a Steam game starts
show_game = true        # then show the game while nothing else is playing
achievements = true     # announce achievements
welcome_back = true     # say how long it's been, after two months or more
downloads = true        # show large downloads, and when a new game is ready
```

Particular films and shows can have their own artwork: see
[Modules](#modules).

### Franchises

A track can open with two full-screen pictures, each for `splash_seconds`,
before the last one shrinks into the left panel of the normal layout. With your
own artwork for a show:

```toml
[[nowplaying.eggs]]             # Star Wars, then Ahsoka
match = "ahsoka"
intro = "~/.config/g13/eggs/star-wars-splash.png"
splash = "~/.config/g13/eggs/ahsoka-splash.png"
logo = "~/.config/g13/eggs/ahsoka-logo.png"
```

For the rest of a franchise, `series_card` letters the show's or film's name
from the title, and uses it in the left panel too:

```toml
[[nowplaying.eggs]]             # Star Wars, then ANDOR
match = "star wars"
titles = "Andor, The Mandalorian, Rogue One"
series_card = true
splash = "~/.config/g13/eggs/star-wars-splash.png"
logo = "~/.config/g13/eggs/star-wars-logo.png"   # when there's no other name
```

`transition` animates the change from the first picture to the second. It
starts two seconds before `splash_seconds` is up, and the second picture still
gets all of its own time.

- `"scroll"`: the first scrolls up off the display, with the second following.
- `"rain"`: rain washes the first away, then a wipe leaves the second. Phones show it in more
  detail: the picture runs down wet glass, and a wiper clears it.
- `"lightning"`: bolts strike the first, then a large one from the side leaves the second in a
  flash. The screen flashes at most twice a second.
- `"blossoms"`: cherry blossoms drift past, and the second appears behind them.
- `"kunai"`: a kunai on a chain flies across, then drags a fighter back, wiping in the second.
- `"web"`: a masked hero leaps in, lands and webs the screen, which tears open on the second.
- `"webbing"`: just the web, without the hero.
- `"sand"`: dunes rise in a sandstorm and bury the first picture, then the wind strips them off the second.
- `"speed"`: a car tears the first away as it arrives, races along through speed lines, then shoots off and leaves the second.
- `"beam"`: the first breaks up into rising sparkles, then the second forms out of falling ones.
- `"pullback"`: the first shrinks away down a long hall as glowing frames pass by, then the second fades in.
- `"inscription"`: letters of fire are written across the first, burning it away, then flare and cool as the second appears.
- `"katana"`: a masked swordsman looks in, waves and cuts the first into four. Three pieces fall off the second, and he kicks the last one away.
- `"trunk"`: a car's trunk is slammed on the first. Two people in suits open it, look in, and slam it again with the second on the lid.
- `"montage"`: a taxi, a plane, a drink and a passport slam in one after the other, then a rubber stamp comes down and leaves the second.
- `"breath"`: footsteps shake the first and stamp ゴジラ on it. Then a giant lizard comes up, its spines light up, and its breath burns through to the second.
- `"gust"`: someone small floats in over the grass under an umbrella. The wind turns it inside out, then blows them and the first away.
- `"overwrite"`: solid blocks land on everything there is to see, as on an old terminal, and crumble away in small pixels to leave the second.
- `"slime"`: a greedy green ghost flies around, then comes right at you. Its slime covers the first, and runs down off the second.

`titles` lists names that belong to the franchise even when `match` isn't in
the title. Pausing shows `splash`. The first matching entry wins, so keep
shows with their own artwork above their franchise.

### Modules

Easter eggs can also be folders in `~/.config/super13/modules`, which are
easier to share than config entries. They hold settings and pictures, never
code. **[Make your own easter-egg module](MODULES.md)** explains how, with an
example to copy in [`examples/MoonSnails`](examples/MoonSnails). One for
Tarantino's films comes with Super13, in [`modules`](modules); your own modules
always win over it.

While making a module, neither of these needs a G13 or the service:

```sh
super13 module check                      # every installed module
super13 module check ~/work/MyShow        # one folder, before installing it
super13 module preview "Ahsoka S01E01"    # stills in super13-preview.png
super13 module preview "Ahsoka S01E01" -o ahsoka.gif    # the G13 opening, moving
```

`preview` takes a title as your player would show it. The stills also show the
artwork at a phone's size. Add `--module FOLDER` to try one that isn't
installed.

The settings page lists the modules too. You can turn each one off, change its
timing, and preview its opening as a phone and the G13 would show it, with a
countdown for each step. "Try a
title" shows which opening a film or show gets. Turn on "Play previews on the
displays too" to see them on every connected screen as well. Closing the preview
puts the screens back. Keyboard and mouse lights don't join in.

The same changes in the config:

```toml
[modules.StarWars]
splash_seconds = 4              # also for the shows inside it

[modules."StarWars/Ahsoka"]
enabled = false
```

To back up your modules or move them to another computer:

```sh
super13 module export                     # writes super13-modules-DATE.zip
super13 module import super13-modules-DATE.zip
```

The settings page can do both too.

`[[nowplaying.eggs]]` entries in the config are tried before any module.

See [G13.md](G13.md) for testing the G13's display, preparing artwork for it, and
what else the kernel offers.

## Steam games

Starting a Steam game plays an opening on every display. If a
[module](#modules) matches the game's name, it's used, just as for a film.
Otherwise the opening is made from the artwork Steam already has on your
computer: the game's wide background, then its logo. Games without a logo get
their name in large letters.

After that, the displays show the game and how long you've been playing. Music or
a video that's playing comes back first, and the game is shown when it's paused. The
game's screen also has your playing time in all and how many achievements you have.

- **Achievements** interrupt every display for six seconds, with a gold sweep over a
  Razer keyboard. They appear when Steam saves them on your computer, which may not
  be right away; the service's log says how long each one took.
- **Welcome back:** after two months or more without a game, its opening is followed
  by how long it's been.
- **Downloads** over 200 MB are shown while nothing else is playing, and a newly
  installed game is announced when it's ready. How far a download is gets worked out from its
  speed, which Steam notes once a minute, so it's an estimate.
- **Studios:** a module can cover every game from a developer, publisher or
  franchise: see `studios` in [MODULES.md](MODULES.md).

Each part can be turned off in the settings page, or under `[steam]` in the config.

- **Nothing is sent or changed:** it needs no Steam account details or internet,
  and only reads Steam's files. Converted pictures are kept in `~/.cache/super13/steam`.
- **Not official:** Steam doesn't announce games, so Super13 looks for its launcher
  every two seconds. The rest comes from files that Steam keeps for itself. A Steam update could break any of it.
- Games from elsewhere that you've added to Steam aren't recognized yet.
- A Redragon mouse only joins in for games with a module, and for achievements that at most
  10% of players have, to save its few changes a day.

## PC stats

The `stats` screen shows how busy the processor and graphics card are, their
temperatures, and memory use. The phone also shows graphics memory and network
speed. NVIDIA cards are read through the driver's own library and AMD cards from
the kernel; Intel graphics aren't supported yet. Nothing is measured while no
display is showing it.

## Phone display

A phone, or anything else with a browser, can show the clock and what's playing
in color, with previous, play/pause and next buttons and the same easter eggs.

```sh
super13 phone on      # turn it on and print the address to open
super13 phone         # print the address again
super13 phone off
```

Open the address on a phone that's on the same network as the PC, or scan the QR
code, which `super13 phone` and the settings page both show. Your displays
show one too, as do phones that already have the page open, for a minute or
until another device opens it. `super13 status`
and the settings page list the devices that have it open. Tap the page
for full screen. It can also be turned on from the settings page.

- **Who can see it:** anyone on your network can see what's playing and use the
  buttons. Don't open the port to the internet.
- **The phone going to sleep:** browsers only let a page keep the screen on over
  HTTPS or `localhost`, so over Wi-Fi you may need a longer screen timeout. Over
  USB the page is on `localhost`, so it stays on.
- **Port:** 5000, shared with the settings page. To change it, use the settings
  page or `super13 settings --port 5001`. If another program is using the port,
  `super13 status` says so.

### 8-bit always

If you like the G13's black and white, low-resolution look better than color, turn
on "8-bit always" in the settings page, or set `eight_bit = true` in the config.
Phones, tablets and the Arduino screen then show the same pictures as the G13,
enlarged with square pixels. The phone keeps its buttons, and keyboard and mouse
lights keep their colors.

### Over USB

An Android phone can use a cable instead of the network:

1. Install `adb` on the PC: `brew install --cask android-platform-tools` on
   Bazzite, or `sudo dnf install android-tools` on Fedora.
2. On the phone, open Settings, About phone, and tap "Build number" seven times.
   Then turn on "USB debugging" in the developer options.
3. Run `super13 usb on`, or use the settings page.
4. Plug the phone in, and allow USB debugging when it asks.

The page then opens by itself whenever the phone is plugged in. `super13 usb`
says how it's going. USB debugging gives a computer a lot of control over the
phone, so only allow it for computers you trust.

## Arduino screen

A 480x320 color screen shield on an Arduino Uno can be a display. Plug it in, then:

```sh
super13 arduino upload  # put the screen program on the Uno
super13 arduino on      # or turn it on in the settings page
```

`upload` saves the program the Uno had in `~/.local/state/super13`, and says how
to put it back. You don't need the Arduino IDE.

It's tested with a 3.5" shield that has an ILI9486 chip. A copy of an Uno may not
be found by itself: set `device` to its port, such as `/dev/ttyUSB0`,
and give `upload` the same with `--port`. Moving
pictures have simpler colors, and run at 6 to 15 frames a second.

## Razer keyboard

The keys can light up along with easter eggs: rain for Blade Runner, falling
petals for The Last Samurai, a bar of blue dragged across for Mortal Kombat, and so
on. Turn on "Razer keyboard" in the settings page, or:

```toml
[displays.keyboard]
type = "razer"
after = "spectrum"      # the lighting to go back to: spectrum | wave | off | "#rrggbb"
```

It needs [OpenRazer](https://openrazer.github.io)'s driver, which Bazzite has
already, and your user in the `plugdev` group; not its background service. The
lights are left alone until the first easter egg. It's tested with a Cynosa Chroma.
Other programs that control the lights may get in the way.

## Redragon mouse

The light of a Redragon M908 Impact can join in too, with one of the mouse's own
effects: blue breathing for Blade Runner, flashing blue for Mortal Kombat, and so
on. Turn on "Redragon mouse" in the settings page, or:

```toml
[displays.mouse]
type = "redragon"
```

- **Only the light is changed**, never the buttons, DPI or profiles. It's put back
  afterwards, even if Super13 was stopped or the mouse unplugged in between.
- **Only the first 3 easter eggs a day.** The mouse saves every change in its own
  memory, which can only be written so many times. Nobody seems to know how many.
- Other Redragon mice aren't supported, as they keep their settings in other places.

## How it's put together

| Path | Purpose |
| --- | --- |
| `super13/service.py` | Starts the displays, config reloading, control commands |
| `super13/workers.py` | One worker thread per display |
| `super13/displays/` | Displays the PC draws pictures for: `g13`, `arduino`, `file` |
| `arduino/` | The program for the Arduino Uno: its source, a built copy, and `build.sh` to build it |
| `super13/lightworker.py` | What displays that are only lights share |
| `super13/keyboard.py`, `lights.py` | A Razer keyboard, and what its lights do for each transition |
| `super13/mouse.py` | A Redragon mouse |
| `super13/uno.py` | Puts it there: `super13 arduino upload` |
| `super13/web/` | The web server, the phone display (`web`), and the settings page (`setup`, `eggs`) |
| `super13/openings.py` | Easter-egg matching and timing, shared by every display |
| `super13/screens/` | What can be shown; layouts are designed for 160x43 so far |
| `super13/modules.py` | Loads easter-egg modules from `~/.config/super13/modules` (see [MODULES.md](MODULES.md)) |
| `super13/pictures.py`, `svg.py` | Loading artwork; checking SVGs and drawing them in a limited process |
| `super13/sources/` | Data collected once and shared by all displays |
| `super13/sources/steam.py`, `playing.py` | Finds the Steam game and converts its artwork; chooses between it and the media player |
| `super13/sources/steamfiles.py`, `notices.py` | Reads Steam's own files: achievements, playing times, downloads; announcements for every display |
| `super13/usb.py` | Connects Android phones over USB with `adb reverse` |
| `super13/qr.py` | Draws the QR code for the phone's address |
| `super13/control.py` | The control socket, `$XDG_RUNTIME_DIR/super13.sock` |
| `super13/checks.py` | `super13 check`: is everything it needs installed? |
| `super13/moduletool.py` | `super13 module check` and `preview` |
| `super13/moduleshare.py` | `super13 module export` and `import` |
| `super13/g13tool.py` | `super13 g13 ...` |
| `super13/vendor/turing/` | LCD drivers from turing-smart-screen-python, not connected yet |

Displays on serial ports should never be found by guessing: other devices, such
as radios and 3D printers, use the same ports. The Arduino screen has to be turned
on first, and then only an Uno's own USB ID counts.

Run the tests with `python3 -m unittest`. They don't touch the G13.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE). The LCD drivers in
`super13/vendor/turing` are by Matthieu Houdebine and contributors, under the
same license.
