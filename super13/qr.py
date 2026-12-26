# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Patrick Moon
"""QR codes for short addresses.

Two kinds are enough, which leaves out most of what a general QR library has
to do. NORMAL holds 42 bytes: more than http:// with any IPv4 address and port
needs. SMALL is the smallest there is, for LCDs with few pixels, and holds only
25 characters from LETTERS.
"""
import collections
import ipaddress

# size: squares along each side. data, check: codewords. level: the error
# correction, as it's written in the code.
Kind = collections.namedtuple("Kind", "size data check level")
NORMAL = Kind(29, 44, 26, 0b00)     # version 3, medium
SMALL = Kind(21, 19, 7, 0b01)       # version 1, low
MAX_BYTES, MAX_LETTERS = 42, 25
LETTERS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"
QUIET = 4                   # the blank border scanners need, in squares

MASKS = (lambda x, y: (x + y) % 2, lambda x, y: y % 2, lambda x, y: x % 3,
         lambda x, y: (x + y) % 3, lambda x, y: (y // 2 + x // 3) % 2,
         lambda x, y: x * y % 2 + x * y % 3, lambda x, y: (x * y % 2 + x * y % 3) % 2,
         lambda x, y: ((x + y) % 2 + x * y % 3) % 2)


def _multiply(a, b):
    """In the field QR codes use: GF(256) with 0x11d."""
    out = 0
    while b:
        if b & 1:
            out ^= a
        a = a << 1 ^ (0x11d if a & 0x80 else 0)
        b >>= 1
    return out


def _check_words(data, count):
    """The Reed-Solomon error correction for data."""
    divisor, root = [1], 1
    for _ in range(count):
        divisor = [a ^ _multiply(b, root) for a, b in zip([*divisor, 0], [0, *divisor])]
        root = _multiply(root, 2)
    rest = [*data, *[0] * count]
    for i in range(len(data)):
        factor = rest[i]
        for j, d in enumerate(divisor):
            rest[i + j] ^= _multiply(d, factor)
    return rest[len(data):]


def _codewords(text, kind):
    if kind is SMALL:
        if len(text) > MAX_LETTERS or not set(text) <= set(LETTERS):
            raise ValueError(f"not {MAX_LETTERS} or fewer of {LETTERS}")
        n = [LETTERS.index(c) for c in text]
        bits = f"0010{len(n):09b}" + "".join(
            f"{n[i] * 45 + n[i + 1]:011b}" if i + 1 < len(n) else f"{n[i]:06b}"
            for i in range(0, len(n), 2))
    else:
        raw = text.encode()
        if len(raw) > MAX_BYTES:
            raise ValueError(f"longer than {MAX_BYTES} bytes")
        bits = f"0100{len(raw):08b}" + "".join(f"{b:08b}" for b in raw)
    bits = (bits + "0000")[:kind.data * 8]
    bits += "0" * (-len(bits) % 8)
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    data += [(0xec, 0x11)[i % 2] for i in range(kind.data - len(data))]
    return data + _check_words(data, kind.check)


def _fixed(size):
    """{(x, y): dark} for the patterns that are the same in every code."""
    out = {}
    for i in range(size):       # the dotted lines
        out[i, 6] = out[6, i] = i % 2 == 0
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):       # the corners
        for x in range(max(0, cx - 4), min(size, cx + 5)):
            for y in range(max(0, cy - 4), min(size, cy + 5)):
                out[x, y] = max(abs(x - cx), abs(y - cy)) not in (2, 4)
    if size == NORMAL.size:     # the small square
        for x in range(20, 25):
            for y in range(20, 25):
                out[x, y] = max(abs(x - 22), abs(y - 22)) != 1
    return out


def _format(mask, kind):
    """{(x, y): dark} for the squares that say how the code was made."""
    size = kind.size
    value = rest = kind.level << 3 | mask
    for _ in range(10):
        rest = rest << 1 ^ (rest >> 9) * 0x537
    value = (value << 10 | rest) ^ 0x5412
    first = [(8, i) for i in (0, 1, 2, 3, 4, 5, 7, 8)] + [(i, 8) for i in (7, 5, 4, 3, 2, 1, 0)]
    second = [(size - 1 - i, 8) for i in range(8)] + [(8, size - 15 + i) for i in range(8, 15)]
    out = {(8, size - 8): True}
    for places in (first, second):
        for i, place in enumerate(places):
            out[place] = bool(value >> i & 1)
    return out


def _free(taken, size):
    """The squares left for data, in the order they're filled."""
    up = True
    for right in (*range(size - 1, 6, -2), 5, 3, 1):
        for y in (range(size - 1, -1, -1) if up else range(size)):
            for x in (right, right - 1):
                if (x, y) not in taken:
                    yield x, y
        up = not up


def _score(rows):
    """How hard a code would be to scan: lower is better."""
    score, size = 0, len(rows)
    for line in (*rows, *zip(*rows)):
        text = "".join("#" if dark else "." for dark in line)
        for run in text.replace("#.", "# .").replace(".#", ". #").split():
            score += len(run) - 2 if len(run) >= 5 else 0
        for lookalike in ("#.###.#....", "....#.###.#"):    # like a corner
            score += 40 * sum(text.startswith(lookalike, i) for i in range(size))
    for a, b in zip(rows, rows[1:]):
        score += 3 * sum(a[i] == a[i + 1] == b[i] == b[i + 1] for i in range(size - 1))
    dark = sum(map(sum, rows)) / size ** 2
    return score + 10 * int(abs(dark - 0.5) * 20)


def code(text, kind=NORMAL):
    """Rows of squares, True for dark. Raises ValueError if text doesn't fit."""
    size = kind.size
    bits = "".join(f"{w:08b}" for w in _codewords(text, kind)) + "0" * 7
    fixed = _fixed(size)
    places = list(zip(_free({**fixed, **_format(0, kind)}, size), bits))
    made = []
    for number, mask in enumerate(MASKS):
        squares = {**fixed, **_format(number, kind)}
        for (x, y), bit in places:
            squares[x, y] = (bit == "1") != (mask(x, y) == 0)
        made.append([[squares[x, y] for x in range(size)] for y in range(size)])
    return min(made, key=_score)


def small_address(host, port):
    """The address of a web page on an IPv4 address, short enough for SMALL. If
    need be, the IP address is written as a single number, which browsers
    also accept: 192.168.229.29 is 3232294173."""
    text = f"HTTP://{host}:{port}"
    return text if len(text) <= MAX_LETTERS else f"HTTP://{int(ipaddress.IPv4Address(host))}:{port}"


def svg(text):
    path = "".join(f"M{x + QUIET} {y + QUIET}h1v1h-1z" for y, row in enumerate(code(text))
                   for x, dark in enumerate(row) if dark)
    side = NORMAL.size + 2 * QUIET
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side} {side}" '
            f'shape-rendering="crispEdges"><path fill="#fff" d="M0 0h{side}v{side}H0z"/>'
            f'<path d="{path}"/></svg>')


def terminal(text):
    """Lines to print, two rows of squares to each, always black on white."""
    side = range(-QUIET, NORMAL.size + QUIET)
    dark = {(x, y) for y, row in enumerate(code(text)) for x, d in enumerate(row) if d}
    return "\n".join("\033[38;5;16;48;5;231m" + "".join(
        " ▀▄█"[((x, y) in dark) + 2 * ((x, y + 1) in dark)] for x in side) + "\033[0m"
        for y in side[::2])
