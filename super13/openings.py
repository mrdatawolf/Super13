# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""Which opening a title gets, and when each part of it happens. Shared by
every kind of display; how it looks is up to each of them."""
import re
from datetime import datetime

LEAD_TIME = 2.0         # a transition starts this long before splash_seconds is up
SLIDE_TIME = 1.6        # seconds for the last picture to shrink into its place


def normalize(text):
    """Lower case, with every run of punctuation or spaces as one space, padded
    so whole-word tests are a simple substring check:
    "Star.Wars_Episode-IV" -> " star wars episode iv "."""
    return " " + " ".join(re.split(r"[\W_]+", text.lower())).strip() + " "


def match_pattern(match):
    """Regex for match as whole words, allowing any punctuation between them."""
    words = normalize(match).split()
    return re.compile(r"(?<![^\W_])" + r"[\W_]+".join(map(re.escape, words)) + r"(?![^\W_])",
                      re.IGNORECASE)


# What can be left of "The Lord of the Rings" without its franchise: no name.
ARTICLES = ("", "the", "a", "an")


def strip_word(title, pattern):
    """Remove the matched words from title and tidy what's left: the logo
    already says it. Returns the original title if nothing useful remains, or
    only half of a pair, as in "Deadpool & Wolverine"."""
    rest = pattern.sub(" ", title)
    rest = re.sub(r"\s+", " ", rest).strip(" -_.:|")
    return title if rest.lower() in ARTICLES or rest[0] in "&+" or rest[-1] in "&+" else rest


VIDEO = re.compile(r"\.(mkv|mp4|m4v|avi|mov|wmv|webm|mpe?g|m2?ts|ogv|flv|divx)$", re.IGNORECASE)
# Words that only describe the file. Some of them could be part of a name, so
# those count only with one of the others after them, or for 4K at the end.
_TAG = (r"(?:(?:480|576|720|1080|1440|2160)[pi]|blu-?ray|b[dr]rip|web-?(?:dl|rip)|web[ ._-]+[hx][ ._]?26[45]"
        r"|dvd-?rip|hdtv|hdrip|remux|[hx][ ._]?26[45]|hevc|xvid)(?![^\W_])")
FILE_TAGS = re.compile(
    r"(?<![^\W_])(?:(?:4k|uhd|hdr|remastered|extended|unrated|proper|repack|imax)[\W_]+)*"
    rf"(?:{_TAG}.*|(?:4k|uhd|hdr)[\W_]*$)", re.IGNORECASE)
YEAR = re.compile(r"(?:[ ._-]+|(?=[\[(]))([\[(]?)((?:19|20)\d\d)[\])]?$")


def clean_title(title, file):
    """title without what describes a video file rather than the film:
    "Highlander 1986.1080p.BluRay" -> "Highlander". Other titles, such as a
    song's or a web page's, stay as they are."""
    if not VIDEO.search(file):
        return title
    tags = FILE_TAGS.search(title)
    name = title[:tags.start()].rstrip(" -_.:|,[(") if tags else title
    # A year on its own may be part of the name, as in Death Race 2000.
    year = YEAR.search(name)
    if year and int(year[2]) <= datetime.now().year + 1 and (tags or year[1]):
        name = name[:year.start()]
    return name if re.search(r"[^\W_]", name) else title


def shown_title(state, pattern=None):
    """The track's title as displays show it, without the words in pattern if
    a logo already says them."""
    title = clean_title(state["title"], state["file"])
    if not pattern:
        return title
    rest = strip_word(title, pattern)
    if VIDEO.search(state["file"]) and re.fullmatch(r"(19|20)\d\d", rest) \
            and int(rest) <= datetime.now().year + 1:
        return YEAR.sub("", title)      # the name says more than the year it came out
    return rest


# Where the name ends and episode numbers or file details begin.
DETAILS = re.compile(r"\b(s\d{1,2}[ ._-]*e\d{1,3}|season[ ._]\d+|\d{3,4}p|4k|uhd|blu-?ray|web-?dl"
                     r"|webrip|dvdrip|remux)\b.*", re.IGNORECASE)
EPISODE = re.compile(r"^episode[ ._]+([ivx]+|\d+)\b[\W_]*(?=\w)", re.IGNORECASE)
MAX_NAME = 40
MAX_SHOUT = 24


COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def name_color(entry):
    """The color for an entry's lettered name, or "" for the usual one."""
    return entry["name_color"] if COLOR.fullmatch(entry["name_color"]) else ""


def name_edge(entry):
    """The color along one side of its letters, or "" for none."""
    return entry["name_edge"] if COLOR.fullmatch(entry["name_edge"]) else ""


def series_name(title, pattern):
    """What's left of title without the franchise, for lettering:
    "Star Wars: Andor S01E02" -> "Andor". None if there's no usable name."""
    def tidy(text):
        return re.sub(r"[\s_]+", " ", text).strip(" -_.:|,")

    name = DETAILS.sub("", pattern.sub(" ", title))
    name = tidy(re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", name))
    # A release year isn't part of the name, but the 2049 in Blade Runner is.
    name = re.sub(r"(?<!\d)(19|20)\d\d$",
                  lambda m: "" if int(m[0]) <= datetime.now().year + 1 else m[0], name)
    name = EPISODE.sub("", tidy(name))
    return name if name.lower() not in ARTICLES and len(name) <= MAX_NAME else None


def prepare(entry):
    """What find() needs from a config or module entry."""
    return {
        "match": normalize(entry["match"]),
        "pattern": match_pattern(entry["match"]),
        "titles": sorted(((normalize(t), t.strip()) for t in entry["titles"].split(",")
                          if normalize(t).strip()), key=lambda t: -len(t[0])),
        "studios": {normalize(s) for s in entry.get("studios", "").split(",") if normalize(s).strip()},
        "series_card": entry["series_card"],
        "decoys": entry.get("decoys", ()),
    }


def find(prepared, state):
    """(the first entry that fits the track, the show's name to letter or
    None), or (None, None). Entries are in the order to try them, so the more
    particular ones come first. A game that's in none of them by name can be
    there by who made it, or else has its own."""
    text = normalize(f"{state['title']} {state['file']}")
    makers = {normalize(m) for m in state.get("makers", ())}
    for e, by_maker in [(e, False) for e in prepared] + [(e, True) for e in prepared if makers]:
        listed = next((name for key, name in e["titles"] if key in text), None)
        if e["studios"] & makers if by_maker else listed or e["match"] in text:
            name = (listed or series_name(state["title"], e["pattern"])) if e["series_card"] else None
            if e.get("decoys"):     # its first picture is someone else's
                e = {**e, "intro": e["decoys"][state.get("pick", 0) % len(e["decoys"])]}
            return e, name.upper() if name else None
    own = state.get("egg")
    return own, own and own["name"]


def playing_id(state, entry):
    """Changes when an opening should start again. Players may correct the
    title just after opening a file, which isn't a reason to."""
    return state.get("game") or state["file"] or state["title"], entry and entry["match"]


def timeline(count, seconds, transition=0.0):
    """When each of count pictures ends, in seconds from the start. The change
    to the next one, transition seconds long, is the last part of a picture's
    time, so the next one still gets all of its own."""
    ends, now = [], 0.0
    for i in range(count):
        now += seconds
        if transition and i + 1 < count:
            now += transition - min(LEAD_TIME, seconds)
        ends.append(now)
    return ends
