#!/usr/bin/env python3
"""Mock-ups of how K Q J A can be drawn beside the C2 suit. Run: python3 mocks/ranks.py (colour in the terminal)."""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mod"))
import interlude as il  # noqa: E402

W, H = 15, 7  # a card's face at scale 3, as in suits.py
SUIT = (6, 5)  # the C2 suit's box in cells

LINES = {  # B: thin lines, with real diagonals for K and A
    "K": ("│  ╱", "│ ╱ ", "│╱  ", "│╲  ", "│ ╲ "),
    "Q": ("╭──╮ ", "│  │ ", "│  │ ", "│ ╲│ ", "╰──╯╲"),
    "J": ("  ─┬", "   │", "   │", "╷  │", "╰──╯"),
    "A": (" ╱╲ ", "╱  ╲", "├──┤", "│  │", "╵  ╵"),
}
HEAVY = {  # C: the same letters in heavy lines
    "K": ("┃  ╱", "┃ ╱ ", "┣━┓ ", "┃ ┃ ", "┃ ┗━"),
    "Q": ("┏━━┓ ", "┃  ┃ ", "┃  ┃ ", "┃ ┓┃ ", "┗━━┻┓"),
    "J": ("  ━┓", "   ┃", "   ┃", "╻  ┃", "┗━━┛"),
    "A": ("┏━━┓", "┃  ┃", "┣━━┫", "┃  ┃", "╹  ╹"),
}


def ellipse(cx, cy, rx, ry, n=16):
    return [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]


PATHS = {  # D and E: each letter as strokes in a unit box (y down), drawn in braille dots like the suit
    "K": [[(0.1, 0), (0.1, 1)], [(0.9, 0), (0.12, 0.58)], [(0.38, 0.4), (0.92, 1)]],
    "Q": [ellipse(0.48, 0.47, 0.4, 0.44), [(0.55, 0.68), (0.95, 1)]],
    "J": [[(0.3, 0.03), (0.95, 0.03)], [(0.72, 0.03), (0.72, 0.75), (0.58, 0.95), (0.3, 0.97), (0.08, 0.78)]],
    "A": [[(0.03, 1), (0.5, 0.02), (0.97, 1)], [(0.24, 0.64), (0.76, 0.64)]],
}


def near(px, py, path, thick):
    for (x1, y1), (x2, y2) in zip(path, path[1:]):
        dx, dy = x2 - x1, y2 - y1
        t = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy or 1)))
        if math.hypot(px - x1 - t * dx, py - y1 - t * dy) <= thick:
            return True
    return False


def dotted_letter(ch, w, h, thick=1.1):
    dw, dh = w * 2, h * 4
    on = lambda i, j: any(near(i + 0.5, j + 0.5, [(x * (dw - 1), y * (dh - 1)) for x, y in p], thick) for p in PATHS[ch])
    cell = lambda c, r: sum(bit for dx, dy, bit in il.BRAILLE if on(2 * c + dx, 4 * r + dy))
    return ["".join(chr(0x2800 + cell(c, r)) if cell(c, r) else " " for c in range(w)) for r in range(h)]


STYLES = {
    "A  lines (now)": lambda ch: il.strokes(ch, 2),
    "B  lines, redrawn (diagonal K, pointed A)": lambda ch: list(LINES[ch]),
    "C  heavy lines": lambda ch: list(HEAVY[ch]),
    "D  dotted, like the suit (4x5)": lambda ch: dotted_letter(ch, 4, 5),
    "E  dotted, smaller (3x3)": lambda ch: dotted_letter(ch, 3, 3, 0.9),
    "F  classic corner: plain letter over a small suit": None,
}


def card(rank, suit, style):
    st = il.dotted(suit, *SUIT)
    rk = [f"\033[1m{rank}\033[22m", suit] if STYLES[style] is None else STYLES[style](rank)
    lines = []
    for r in range(H):
        left = rk[r] if r < len(rk) else ""
        right = st[r - (H - len(st))] if r >= H - len(st) else ""
        lines.append(left + " " * (W - len(il.visible(left)) - len(right)) + right)
    tint = il.RED.format if suit in "♥♦" else (lambda x: x)
    return ["┌" + "─" * W + "┐", *(f"│{tint(line)}│" for line in lines), "└" + "─" * W + "┘"]


if __name__ == "__main__":
    for style in STYLES:
        print(f"\n{style}")
        cards = [card(r, s, style) for r, s in (("K", "♠"), ("Q", "♥"), ("J", "♣"), ("A", "♦"))]
        for row in zip(*cards):
            print(" " + " ".join(row))
