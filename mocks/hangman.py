#!/usr/bin/env python3
"""Mock-ups of Hangman without the gallows: something runs out over six misses. Run: python3 mocks/hangman.py"""

Y, B, R, G, D, X = "\033[93m", "\033[94m", "\033[91m", "\033[92m", "\033[2m", "\033[0m"


def bomb(m):
    """A fuse burns shorter with each miss; the sixth sets the bomb off."""
    if m >= 6:
        return ["", f"{Y}  ╲  │  ╱{X}", f"{R} ── BOOM ──{X}", f"{Y}  ╱  │  ╲{X}", "", f"{D}   ·  ·  ·{X}", "", ""]
    fuse = "─" * (2 * (6 - m))
    return [f"     ╭╮{fuse}{Y}✸{X}", "   ╭─┴┴─╮", " ╭─╯     ╰─╮", " │         │", " │         │", " ╰─╮     ╭─╯",
            "   ╰─────╯", ""]


def tank(m):
    """Water rises a row with each miss; at six it is over the figure's head."""
    inside = ["   ", "   o    ", "  ╱│╲   ", "  ╱ ╲   ", "  ─┴─   ", "   │    ", "   │    "]
    rows = []
    for r, line in enumerate(inside):
        line = line.ljust(8)
        if r >= 7 - m:  # under water
            line = B + "".join("≈" if c == " " else c for c in line) + X
        elif m >= 6 and r == 0:
            line = f"{B}  °  °  {X}"
        rows.append(f"┃{line}┃")
    return rows + ["┗━━━━━━━━┛"]


def balloons(m):
    """Six balloons hold the basket up; each miss pops one and the basket sinks; at six it lands, crumpled."""
    up = [i >= m for i in range(6)]
    top = " " + " ".join(f"{G}◯{X}" if u else " " for u in up)
    strings = " " + " ".join(("╲" if i < 3 else "╱") if u else " " for i, u in enumerate(up))
    if m >= 6:
        return ["", "", "", "", "", "", f"{R}    ┌─╳─┐{X}", f"{R}    └───┘{X}", f"{D}▔▔▔▔▔▔▔▔▔▔▔▔▔{X}"]
    rows = [top, strings, *[""] * round(m * 3 / 5), "     ╲│╱", "    ┌───┐", "    └───┘"]
    return rows + [""] * (8 - len(rows)) + [f"{D}▔▔▔▔▔▔▔▔▔▔▔▔▔{X}"]


def candle(m):
    """The candle burns down a row with each miss; the sixth puts it out."""
    flame = [f"{Y}    ╭╮{X}", f"{Y}    ╰╯{X}"] if m < 6 else [f"{D}    ~{X}", f"{D}   ~{X}"]
    body = ["   ┌──┐", *["   │  │"] * (5 - min(m, 5)), "   └──┘"]
    rows = [""] * (min(m, 5)) + flame + body
    return rows[:9] + [""] * (9 - len(rows)) + ["  ══════"]


def word(m):
    shown = "P _ A N _ T"
    misses = " ".join("ZQXWVU"[:m])
    return [shown, f"{R}✗ {misses}{X}" if m else "", f"{6 - m} lives" if m < 6 else f"{R}it was PLANET{X}"]


def visible(s):
    import re
    return len(re.sub(r"\033\[[0-9;]*m", "", s))


if __name__ == "__main__":
    for name, draw in (("1  fuse bomb", bomb), ("2  rising water", tank), ("3  balloon ride", balloons), ("4  candle", candle)):
        print(f"\n{name}   (0, 3 and 6 misses)")
        boards = [draw(m) + [""] + word(m) for m in (0, 3, 6)]
        height = max(map(len, boards))
        for r in range(height):
            print("   ".join((b[r] if r < len(b) else "") + " " * (18 - visible(b[r] if r < len(b) else "")) for b in boards))
