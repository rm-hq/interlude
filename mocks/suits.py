#!/usr/bin/env python3
"""Mock-ups of card suit styles to choose from. Run: python3 mocks/suits.py (colour in the terminal)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mod"))
import interlude as il  # noqa: E402

W, H = 15, 7  # a card's face at scale 3
LINES = {  # style A, the line drawings the cards used before C2
    "♥": ("╭─╮╭─╮", "│ ╰╯ │", "╰╮  ╭╯", " ╰╮╭╯ ", "  ╰╯  "),
    "♦": ("  ╱╲  ", " ╱  ╲ ", "╱    ╲", " ╲  ╱ ", "  ╲╱  "),
    "♠": ("  ╱╲  ", " ╱  ╲ ", "╱    ╲", "╰─╮╭─╯", "  ╱╲  "),
    "♣": (" ╭──╮ ", "╭┴╮╭┴╮", "╰─┤├─╯", "  ││  ", " ╱  ╲ "),
}
SW, SH = 6, 5  # the suit's box, in cells


def inside(suit, x, y):
    """Whether (x, y) in [-1, 1]² (y up) is in the suit's shape."""
    if suit == "♦":
        return abs(x) / 0.72 + abs(y) <= 1
    if suit in "♥♠":
        if suit == "♠":
            if y < -0.35 and abs(x) < (-0.35 - y) * 0.55 + 0.06:  # the stem
                return True
            y = -y + 0.25  # a heart upside down
        X, Y = x * 1.18, y * 1.2 + 0.15
        return (X * X + Y * Y - 1) ** 3 - X * X * Y ** 3 <= 0
    lobes = ((0, 0.42), (-0.46, -0.08), (0.46, -0.08))  # the club: three lobes and a stem
    if any((x - cx) ** 2 + (y - cy) ** 2 <= 0.36 ** 2 for cx, cy in lobes):
        return True
    return y < -0.1 and y > -1 and abs(x) < (-0.1 - y) * 0.45 + 0.07


def foot(x, y, top, width):
    """A stem from y = top down to the bottom edge, flaring out to a wide, flat foot."""
    t = (top - y) / (top + 1)
    return top > y > -0.97 and abs(x) < 0.07 + width * t * t


def inside_sharp(suit, x, y):
    """C2: the diamond's sides curve in to sharp tips; the spade and club stand on a wide foot."""
    if suit == "♦":
        return abs(x) / 0.85 + abs(y) <= 1  # straight sides taper into all four tips without stray dots
    if suit == "♠":
        if foot(x, y, -0.3, 0.62):
            return True
        X, Y = x * 1.2, (-y + 0.31) * 1.56  # a heart upside down, its point just inside the top
        return y > -0.55 and (X * X + Y * Y - 1) ** 3 - X * X * Y ** 3 <= 0
    if suit == "♣":
        lobes = ((0, 0.5), (-0.5, 0.0), (0.5, 0.0))
        return any((x - cx) ** 2 + (y - cy) ** 2 <= 0.37 ** 2 for cx, cy in lobes) or foot(x, y, 0.05, 0.62)
    return inside(suit, x, y)


def bitmap(suit, w, h, outline=False, shape=inside):
    px = [[shape(suit, (i + 0.5) / w * 2 - 1, 1 - (j + 0.5) / h * 2) for i in range(w)] for j in range(h)]
    if not outline:
        return px
    on = lambda i, j: 0 <= i < w and 0 <= j < h and px[j][i]
    return [[px[j][i] and not all(on(i + a, j + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))) for i in range(w)]
            for j in range(h)]


def braille(suit, outline, shape=inside):
    px = bitmap(suit, SW * 2, SH * 4, outline, shape)
    dots = ((0, 0, 0x1), (0, 1, 0x2), (0, 2, 0x4), (1, 0, 0x8), (1, 1, 0x10), (1, 2, 0x20), (0, 3, 0x40), (1, 3, 0x80))
    return ["".join(chr(0x2800 + sum(bit for dx, dy, bit in dots if px[r * 4 + dy][c * 2 + dx])) for c in range(SW))
            for r in range(SH)]


def blocks(suit):
    px = bitmap(suit, SW, SH * 2)
    return ["".join({(1, 1): "█", (1, 0): "▀", (0, 1): "▄", (0, 0): " "}[(px[2 * r][c], px[2 * r + 1][c])] for c in range(SW))
            for r in range(SH)]


STYLES = {
    "A  lines": lambda s: list(LINES[s]),
    "B  dotted outline": lambda s: braille(s, True),
    "C  dotted, filled": lambda s: braille(s, False),
    "C2 dotted, filled, sharper": lambda s: braille(s, False, inside_sharp),
    "D  solid shape": blocks,
    "E  one symbol, centred": None,
}


def card(rank, suit, style):
    rk = [" ".join(parts) for parts in zip(*(il.strokes(ch, 2) for ch in rank))]
    face = [" " * W for _ in range(H)]
    if STYLES[style] is None:  # the classic card: the plain symbol in the middle
        free = len(rk[0]) + (W - len(rk[0])) // 2  # the middle of the space right of the rank
        face[H // 2] = " " * free + suit + " " * (W - free - 1)
        st = []
    else:
        st = STYLES[style](suit)
    lines = []
    for r in range(H):
        left = rk[r] if r < len(rk) else ""
        right = st[r - (H - len(st))] if st and r >= H - len(st) else ""
        line = left + face[r][len(left):W - len(right)] + right if st else (left + face[r][len(left):])
        line = line[:W].ljust(W)
        lines.append(il.RED.format(line) if suit in "♥♦" else line)
    return ["┌" + "─" * W + "┐", *(f"│{line}│" for line in lines), "└" + "─" * W + "┘"]


if __name__ == "__main__":
    for style in STYLES:
        print(f"\n{style}")
        cards = [card(r, s, style) for r, s in (("A", "♥"), ("K", "♠"), ("10", "♦"), ("Q", "♣"))]
        for row in zip(*cards):
            print(" " + " ".join(row))
