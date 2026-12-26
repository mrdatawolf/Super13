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


def strip_word(title, pattern):
    """Remove the matched words from title and tidy what's left: the logo
    already says it. Returns the original title if nothing useful remains."""
    rest = pattern.sub(" ", title)
    rest = re.sub(r"\s+", " ", rest).strip(" -_.:|")
    return rest or title


# Where the name ends and episode numbers or file details begin.
DETAILS = re.compile(r"\b(s\d{1,2}[ ._-]*e\d{1,3}|season[ ._]\d+|\d{3,4}p|4k|uhd|blu-?ray|web-?dl"
                     r"|webrip|dvdrip|remux)\b.*", re.IGNORECASE)
EPISODE = re.compile(r"^episode[ ._]+([ivx]+|\d+)\b[\W_]*(?=\w)", re.IGNORECASE)
MAX_NAME = 40
MAX_SHOUT = 24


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
    return name if name and len(name) <= MAX_NAME else None


def prepare(entry):
    """What find() needs from a config or module entry."""
    return {
        "match": normalize(entry["match"]),
        "pattern": match_pattern(entry["match"]),
        "titles": sorted(((normalize(t), t.strip()) for t in entry["titles"].split(",")
                          if normalize(t).strip()), key=lambda t: -len(t[0])),
        "series_card": entry["series_card"],
    }


def find(prepared, state):
    """(the first entry that fits the track, the show's name to letter or
    None), or (None, None). Entries are in the order to try them, so the more
    particular ones come first."""
    text = normalize(f"{state['title']} {state['file']}")
    for e in prepared:
        listed = next((name for key, name in e["titles"] if key in text), None)
        if listed or e["match"] in text:
            name = (listed or series_name(state["title"], e["pattern"])) if e["series_card"] else None
            return e, name.upper() if name else None
    return None, None


def playing_id(state, entry):
    """Changes when an opening should start again. Players may correct the
    title just after opening a file, which isn't a reason to."""
    return state["file"] or state["title"], entry and entry["match"]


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
