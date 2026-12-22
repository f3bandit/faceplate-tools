"""Draws the 64x54 stats screen as palette indexes and encodes it as a GIF."""

from . import gif
from .wire import WIDTH, HEIGHT

BG, MAIN, DIM, TRACK = 0, 1, 2, 3

# 5x7 glyphs for the big values, rows top to bottom, 5 bits each.
BIG = {
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E),
    "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F),
    "3": (0x1F, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02),
    "5": (0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E),
    "6": (0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E),
    "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E),
    "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C),
    "-": (0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00),
}
BIG_DOT = (0, 0, 0, 0, 0, 1, 1)  # 1 pixel wide

# 3x5 glyphs for labels and units, 3 bits each.
SMALL = {
    "A": (0x2, 0x5, 0x7, 0x5, 0x5), "C": (0x3, 0x4, 0x4, 0x4, 0x3), "F": (0x7, 0x4, 0x6, 0x4, 0x4),
    "G": (0x3, 0x4, 0x5, 0x5, 0x3), "M": (0x5, 0x7, 0x7, 0x5, 0x5), "N": (0x6, 0x5, 0x5, 0x5, 0x5),
    "P": (0x6, 0x5, 0x6, 0x4, 0x4), "R": (0x6, 0x5, 0x6, 0x5, 0x5), "U": (0x5, 0x5, 0x5, 0x5, 0x7),
    "W": (0x5, 0x5, 0x7, 0x7, 0x5), "%": (0x5, 0x1, 0x2, 0x4, 0x5), "o": (0x2, 0x5, 0x2, 0x0, 0x0),
}


class Canvas:
    def __init__(self, dx=0, dy=0):
        self.px = [BG] * (WIDTH * HEIGHT)
        self.dx, self.dy = dx, dy

    def dot(self, x, y, c):
        x, y = x + self.dx, y + self.dy
        if 0 <= x < WIDTH and 0 <= y < HEIGHT:
            self.px[y * WIDTH + x] = c

    def rect(self, x, y, w, h, c):
        for j in range(h):
            for i in range(w):
                self.dot(x + i, y + j, c)

    def small(self, x, y, text, c):
        for ch in text:
            for r, bits in enumerate(SMALL.get(ch, (0,) * 5)):
                for i in range(3):
                    if bits & (4 >> i):
                        self.dot(x + i, y + r, c)
            x += 4
        return x

    @staticmethod
    def big_width(text):
        return sum(2 if ch == "." else 6 for ch in text) - 1

    def big(self, right, y, text, c):
        """Right-aligned so the value's last pixel lands on column `right`."""
        x = right - self.big_width(text) + 1
        for ch in text:
            if ch == ".":
                for r, on in enumerate(BIG_DOT):
                    if on:
                        self.dot(x, y + r, c)
                x += 2
                continue
            for r, bits in enumerate(BIG.get(ch, (0,) * 7)):
                for i in range(5):
                    if bits & (16 >> i):
                        self.dot(x + i, y + r, c)
            x += 6


def _fmt(v, step=1, fmt="%d"):
    if v is None:
        return "--"
    v = round(v / step) * step
    return fmt % v


def _bar(cv, y, pct):
    cv.rect(0, y, 62, 2, TRACK)
    if pct:
        cv.rect(0, y, max(1, min(62, round(62 * pct / 100))), 2, MAIN)


def draw(s, rounding=True, shift=(0, 0)):
    """s: the dict from Stats.read(). Returns the palette-index list."""
    step = 5 if rounding else 1
    cv = Canvas(*shift)
    rows = (
        ("CPU", s.get("cpu"), s.get("cpu_temp")),
        ("GPU", s.get("gpu"), s.get("gpu_temp")),
    )
    y = 0
    for label, pct, temp in rows:
        cv.small(0, y + 1, label, DIM)
        cv.big(29, y, _fmt(pct, step), MAIN)
        cv.small(31, y + 2, "%", DIM)
        cv.big(52, y, _fmt(temp), MAIN)
        cv.small(54, y, "o", DIM)
        cv.small(58, y + 2, "C", DIM)
        _bar(cv, y + 9, None if pct is None else round(pct / step) * step)
        y += 13
    # RAM: percent and gigabytes used
    cv.small(0, y + 1, "RAM", DIM)
    ram = s.get("ram")
    cv.big(29, y, _fmt(ram, step), MAIN)
    cv.small(31, y + 2, "%", DIM)
    gb = s.get("ram_gb")
    cv.big(52, y, _fmt(gb, 0.1, "%.1f") if gb is not None and gb < 9.95 else _fmt(gb), MAIN)
    cv.small(54, y + 2, "G", DIM)
    _bar(cv, y + 9, None if ram is None else round(ram / step) * step)
    y += 13
    # Fan speed and GPU power, no bar
    cv.small(0, y + 1, "FAN", DIM)
    cv.big(34, y, _fmt(s.get("fan"), 50 if rounding else 1), MAIN)
    cv.big(55, y, _fmt(s.get("gpu_watts")), MAIN)
    cv.small(57, y + 2, "W", DIM)
    return cv.px


COLOURS = {
    "red": (255, 0, 0), "orange": (255, 110, 0), "amber": (255, 170, 0), "green": (0, 230, 60),
    "cyan": (0, 200, 255), "blue": (40, 90, 255), "purple": (170, 60, 255), "white": (230, 230, 230),
}


def palette(colour):
    r, g, b = COLOURS.get(colour, COLOURS["red"])
    return [(0, 0, 0), (r, g, b),
            (r * 45 // 100, g * 45 // 100, b * 45 // 100),
            (r * 14 // 100, g * 14 // 100, b * 14 // 100)]


def stats_gif(s, colour="red", rounding=True, shift=(0, 0)):
    return gif.encode(WIDTH, HEIGHT, draw(s, rounding, shift), palette(colour))


def blank_gif():
    return gif.encode(WIDTH, HEIGHT, [BG] * (WIDTH * HEIGHT), [(0, 0, 0), (0, 0, 0)])
