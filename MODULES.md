# Make your own easter-egg module

A module gives a film or show its own opening on the display. When you start
an episode, its pictures play full screen, and then the last one shrinks into
the left side of the normal now-playing layout.

A module is just a folder with some settings and pictures. There's no code to
write, and modules can't contain any.

## Start from the example

[`examples/MoonSnails`](examples/MoonSnails) is a complete module for an
invented series. See what it does:

```sh
super13 module preview "Shellbound S01E01" --module examples/MoonSnails -o snails.gif
```

Then copy the folder, rename it, and change things. To install a module, put
its folder in `~/.config/super13/modules`. It's picked up within a second or
so, and so is every change you make there.

### The one that comes with Super13

[`modules/Tarantino`](modules/Tarantino) works without being installed. It's for
films that have a director in common but no name: it lists them in `titles`, and
needs only one picture, as each film's name is lettered for it.

```sh
super13 module preview "Pulp Fiction" -o trunk.gif
```

Your own modules always win over it, whatever their folders are called. One in
a folder with the same name, `Tarantino`, replaces it completely. To change it,
copy it and edit your copy; `-n` leaves one you already have as it is:

```sh
cp -rn modules/Tarantino ~/.config/super13/modules/
```

You can also turn it off on the settings page.

## The smallest module

Make a folder with a file called `module.toml` in it, and one picture:

```
MyShow/
  module.toml
  splash.png
```

```toml
match = "my show"
```

That's enough. Whenever "my show" is in the title or file name, `splash.png`
fills the display, then shrinks into the left side.

`match` ignores capitals and punctuation, and only matches whole words. So
`my show` matches "My.Show.S01E02.mkv" but not "My Showreel".

## Pictures

| Name | When it's shown |
| --- | --- |
| `franchise` | first, for this folder and the shows inside it |
| `splash` | after the franchise, and whenever playback is paused |
| `logo` | on the left while playing; without one, `splash` is made smaller |

All of them are optional. Pausing shows `franchise` if there's no `splash`. Each
can be an SVG, PNG or JPEG file.

### Making them look good on a G13

The G13's display is 160 pixels wide, 43 high, and every pixel is either on or
off. The space for `logo` is 53 by 43.

- **Bright parts light up**, so use bright shapes on a black or clear
  background. A picture drawn only in dark ink on a clear background also
  works: its shape is lit.
- **Keep it bold.** Lines should be at least 2 pixels wide at that size.
- **In an SVG**, use `viewBox="0 0 160 43"` so that 1 unit is 1 pixel. Lines
  with an odd width are sharpest at half positions, such as `y="4.5"`; those
  with an even width, at whole ones.

If a picture is too detailed, add a version made by hand for that size, with
the size in its name:

```
splash.svg            for phones and larger displays
splash.160x43.png     for the G13
```

The size in the name is always the display's, so a logo for the G13 is
`logo.160x43.png`, even though the picture itself is up to 53 wide. To turn a
photo or poster into one, start with:

```sh
super13 g13 convert poster.jpg splash.160x43.png --size splash --preview
super13 g13 convert poster.jpg logo.160x43.png --size logo --preview
```

### SVG rules

Because modules get shared, only plain drawings are accepted. A file is
refused if it has scripts, animation, links to other files or websites,
embedded images, or filters such as blurs, or if it's over 1 MB. Two things
help when saving from a drawing program:

- save as **plain SVG**;
- turn text into paths, as other people may not have your font.

## A franchise with several shows

Put shows in folders inside their franchise:

```
MoonSnails/
  module.toml           match = "moon snails"
  franchise.svg
  logo.svg
  Shellbound/
    module.toml         match = "shellbound"
    splash.svg
    logo.svg
  NightGarden/
    module.toml         match = "night garden"
```

- Each show starts with the franchise's picture, and uses its settings unless
  it has its own.
- **Shellbound** has artwork, so that comes next.
- **NightGarden** has none, so its name is written in large letters instead.
- The innermost match wins: "Moon Snails: Shellbound" gets Shellbound.

## Settings

Everything that can go in `module.toml`:

| Setting | What it does | If left out |
| --- | --- | --- |
| `match` | the name to look for (required) | |
| `titles` | more names, separated by commas, for shows or films that don't mention the franchise | none |
| `studios` | for Steam games: developers, publishers or franchises, separated by commas. All of their games match, unless a module has the game's own name | none |
| `series_card` | `true` writes the show's or film's name in large letters after the first picture | `false`, but always on for a show with no `splash` |
| `decoy` | `true` starts with a random other module's first picture, as if the wrong film were on. It takes the place of `franchise`, and needs a `splash` to follow it. Modules that are turned off aren't used | `false` |
| `name_color` | the color of that name on color displays, such as `"#ffd60a"` | white |
| `name_edge` | a second color along one side of those letters, such as `"#e0202a"` | none |
| `transition` | from the first picture to the second: `"scroll"`, `"rain"`, `"lightning"`, `"blossoms"`, `"kunai"`, `"web"`, `"webbing"`, `"sand"`, `"speed"`, `"beam"`, `"pullback"`, `"inscription"`, `"katana"`, `"trunk"`, `"montage"`, `"breath"`, `"gust"`, `"overwrite"`, `"slime"`, or `""` for a straight cut | `""` |
| `shout` | a few words over the first picture, up to 24 letters. With the kunai they appear as it hits; otherwise they're under the picture from the start, or take its place halfway on a small display. Only shown when there are two pictures | none |
| `splash_seconds` | how long each picture gets, from 0 to 60 | 6 |
| `panel_width` | width of the space on the left, in pixels | 53 |

With `studios` and `series_card = true`, one module can cover everything a studio
has made. Use the names on the game's page in Steam:

```toml
match = "shiro games"
studios = "Shiro Games"
series_card = true
```

Shows inherit the last seven from their franchise. `series_card` isn't
inherited by a show that has its own `splash`.

`transition` starts 2 seconds before the first picture's time is up. The scroll
takes 2 seconds; the rain takes 3.2, the lightning 2.4, the blossoms 4, the kunai 3.4, the web 4.8, the webbing 3.2,
the sand 5, the speed 3.6, the beam 4.4, the pullback 4.2, the inscription 4.8, the katana 7, the trunk 6, the montage 4.4, the breath 6.4, the gust 5.4, the overwrite 4.2 and the slime 5.4.

## Check your work

Neither of these needs a G13:

```sh
super13 module check MyShow
super13 module preview "My Show S01E01" --module MyShow
super13 module preview "My Show S01E01" --module MyShow -o myshow.gif
```

`check` lists what was found, and explains any mistakes. `preview` takes a
title as your player would show it. It saves either stills, including the
artwork at a phone's size, or an animation of the whole opening.

If an installed module doesn't show up, run `super13 module check` with no
folder. If that's fine, compare `match` with the title your player shows.

Once it's installed, the settings page can preview it too: run
`super13 settings open` and look under "Easter eggs". That plays the phone
version as well, with its animation.

## Sharing

`export` puts modules in one zip file, and `import` adds them on another
computer. The settings page has buttons for both, under "Easter eggs".

```sh
super13 module export                     # all of yours, as a backup
super13 module export MyShow -o myshow.zip
super13 module import myshow.zip
```

- The file also remembers which modules you turned off, and any times you changed.
- If you already have a different module with the same name, yours is kept.
  `--replace` uses the one in the file, and moves yours to `~/.local/state/super13`.
- Only `module.toml`, the pictures, and a `README` or `LICENSE` go in.
- A zip that you made by hand works too, if each module is a folder in it.

Before you give a module to someone else:

- run `super13 module check` on it;
- only include artwork you're allowed to share. Logos and stills from films
  and shows usually belong to someone else, so making a module for yourself is
  one thing and publishing it is another. Drawing your own is the safe choice.

Super13 treats every module as untrusted: it reads only the settings and
picture names above, checks each file, and skips anything that's wrong.
