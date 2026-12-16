#!/usr/bin/env python3
"""Interlude: turn-based games in the Claude Code statusline, played with dot-commands.

The same commands work in every game: .wordle / .blackjack / .hangman pick a game,
.?<move> plays, .! shows what has been used, .coach grades blackjack plays, .? lists the commands for the
current game, .new restarts it, .off hides it.
"""
import contextlib
import json
import math
import os
import random
import re
import statistics
import sys
import time

try:
    import fcntl
except ImportError:  # shortcut: no lock on Windows, two windows there can still lose a move
    fcntl = None

os.umask(0o077)
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.expanduser("~/.claude/interlude")
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")  # session ids become file names
# Only these exact messages are taken from Claude; everything else passes through.
COMMAND = re.compile(r"^\.(\?[a-z]*|!|wordle|blackjack|hangman|new|off|mute|coach|plain|hide)$", re.I)
GAMES = ("wordle", "blackjack", "hangman")
BET = 10
OVER = "game over, .new for another"
BUDGET = 0.33  # share of the terminal's height a game may take; Claude Code shows about 37% above the prompt, focus bar included
SIZE = None  # (columns, rows) of the terminal, from the mod; None draws the default size (scale 1)
FORCE = None  # the scale being tried while fitting
SCALES = {}  # game -> scale chosen for SIZE; one process serves one size


def visible(text):
    return re.sub(r"\033\[[\d;]*m", "", text)


def scale(game):
    """How big to draw `game`: the largest scale (0 one-line cards and one-letter tiles, 1 the classic look, each step
    up bigger) at which its tallest everyday boards fit in BUDGET of the terminal's height and in its width."""
    global FORCE
    if FORCE is not None:
        return FORCE
    if SIZE is None:
        return 1
    if game not in SCALES:
        cols, rows = SIZE
        best = 0
        for k in range(1, 9):
            FORCE = k
            boards = [b.splitlines() for b in SAMPLE[game]()]
            FORCE = None
            # the last line is a footer of hints, which may wrap
            if not all(len(b) <= rows * BUDGET and max(len(visible(line)) for line in b[:-1]) <= cols - 2 for b in boards):
                break
            best = k
        SCALES[game] = best
    return SCALES[game]


def set_size(args):
    """The terminal's columns and rows as the mod passes them; ignored when missing or zero (not measured yet)."""
    global SIZE
    try:
        cols, rows = int(args[0]), int(args[1])
    except (IndexError, ValueError):
        return
    if cols > 0 and rows > 0:
        SIZE = (cols, rows)
        SCALES.clear()


# Card ranks drawn in thin strokes, 3 rows tall; `strokes` stretches them.
RANK = {
    "A": ("╭─╮", "├─┤", "╵ ╵"), "2": ("╶─╮", "╭─╯", "╰─╴"), "3": ("╶─╮", "╶─┤", "╶─╯"), "4": ("╷ ╷", "╰─┤", "  ╵"),
    "5": ("╭─╴", "╰─╮", "╶─╯"), "6": ("╭─╴", "├─╮", "╰─╯"), "7": ("╶─┐", "  │", "  ╵"), "8": ("╭─╮", "├─┤", "╰─╯"),
    "9": ("╭─╮", "╰─┤", "╶─╯"), "1": ("╷", "│", "╵"), "0": ("╭─╮", "│ │", "╰─╯"), "J": ("  ╷", "  │", "╰─╯"),
    "Q": ("╭─╮", "│ │", "╰─╳"), "K": ("│╭╯", "├┤ ", "│╰╮"),
}
RIGHT, DOWN = set("─╶╭╰├┌└"), set("│╷╭╮├┤┐┌")  # strokes that carry on to the right, and down
def suit_shape(suit, x, y):
    """Whether (x, y) in [-1, 1]² (y up) is inside the suit: a heart curve; a pointed heart upside down on a wide foot
    (spade); three lobes on a wide foot (club); straight sides tapering to four tips (diamond)."""
    def heart(X, Y):
        return (X * X + Y * Y - 1) ** 3 - X * X * Y ** 3 <= 0

    def foot(top):  # a stem from `top` down to the bottom edge, flaring out to a wide, flat foot
        t = (top - y) / (top + 1)
        return top > y > -0.97 and abs(x) < 0.07 + 0.62 * t * t

    if suit == "♦":
        return abs(x) / 0.85 + abs(y) <= 1
    if suit == "♥":
        return heart(x * 1.18, y * 1.2 + 0.15)
    if suit == "♠":
        return foot(-0.3) or (y > -0.55 and heart(x * 1.2, (-y + 0.31) * 1.56))
    return any((x - cx) ** 2 + (y - cy) ** 2 <= 0.37 ** 2 for cx, cy in ((0, 0.5), (-0.5, 0), (0.5, 0))) or foot(0.05)


BRAILLE = ((0, 0, 0x1), (0, 1, 0x2), (0, 2, 0x4), (1, 0, 0x8), (1, 1, 0x10), (1, 2, 0x20), (0, 3, 0x40), (1, 3, 0x80))


def dotted(suit, w, h):
    """The suit filled in braille dots, w by h cells, each cell 2 by 4 dots."""
    def on(c, r, dx, dy):
        return suit_shape(suit, (2 * c + dx + 0.5) / w - 1, 1 - (4 * r + dy + 0.5) / (2 * h))

    def cell(c, r):
        bits = sum(bit for dx, dy, bit in BRAILLE if on(c, r, dx, dy))
        return chr(0x2800 + bits) if bits else " "

    return ["".join(cell(c, r) for c in range(w)) for r in range(h)]


def strokes(ch, g):
    """A rank glyph 2g+1 rows tall: each stroke reaching right or down is drawn g times longer."""
    rows = [r[0] + ("─" if r[0] in RIGHT else " ") * (g - 1) + r[1:] for r in RANK[ch]]
    out = []
    for i, r in enumerate(rows):
        out.append(r)
        if i < len(rows) - 1:
            out += ["".join("│" if c in DOWN else " " for c in r)] * (g - 1)
    return out


def ellipse(cx, cy, rx, ry, n=20):
    return [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]


GLYPH = {  # each rank as strokes in a unit box (x right, y down), drawn in braille dots like the suit
    "A": [[(0.03, 1), (0.5, 0.02), (0.97, 1)], [(0.24, 0.64), (0.76, 0.64)]],
    "K": [[(0.1, 0), (0.1, 1)], [(0.9, 0), (0.12, 0.58)], [(0.38, 0.4), (0.92, 1)]],
    "Q": [ellipse(0.48, 0.47, 0.4, 0.44), [(0.55, 0.68), (0.95, 1)]],
    "J": [[(0.3, 0.03), (0.95, 0.03)], [(0.72, 0.03), (0.72, 0.75), (0.58, 0.95), (0.3, 0.97), (0.08, 0.78)]],
    "1": [[(0.1, 0.25), (0.75, 0.02), (0.75, 1)]],
    "0": [ellipse(0.5, 0.5, 0.4, 0.47)],
    "2": [[(0.1, 0.25), (0.25, 0.06), (0.5, 0.02), (0.78, 0.07), (0.9, 0.27), (0.82, 0.48), (0.08, 0.98), (0.95, 0.98)]],
    "3": [[(0.1, 0.04), (0.88, 0.04), (0.45, 0.42), (0.75, 0.47), (0.93, 0.7), (0.8, 0.92), (0.5, 0.99), (0.1, 0.9)]],
    "4": [[(0.72, 1), (0.72, 0.02), (0.05, 0.68), (0.97, 0.68)]],
    "5": [[(0.9, 0.04), (0.18, 0.04), (0.12, 0.45), (0.5, 0.38), (0.85, 0.52), (0.92, 0.78), (0.7, 0.97), (0.35, 0.99),
           (0.08, 0.88)]],
    "6": [[(0.85, 0.05), (0.45, 0.06), (0.16, 0.32), (0.1, 0.68)], ellipse(0.5, 0.7, 0.4, 0.28)],
    "7": [[(0.05, 0.04), (0.95, 0.04), (0.4, 1)]],
    "8": [ellipse(0.5, 0.26, 0.32, 0.23), ellipse(0.5, 0.73, 0.4, 0.26)],
    "9": [ellipse(0.5, 0.3, 0.4, 0.28), [(0.9, 0.32), (0.84, 0.7), (0.55, 0.96), (0.15, 0.96)]],
}


def near(px, py, path, thick):
    """Whether the point is within `thick` of the polyline."""
    for (x1, y1), (x2, y2) in zip(path, path[1:]):
        dx, dy = x2 - x1, y2 - y1
        t = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy or 1)))
        if math.hypot(px - x1 - t * dx, py - y1 - t * dy) <= thick:
            return True
    return False


def glyph_width(ch, h):
    """A rank glyph h rows tall is this many cells wide; a 1 is narrow."""
    return max(2, round(h * 0.4)) if ch == "1" else round(h * 0.8)


def dotted_rank(rank, h):
    """The rank in braille dots, h rows tall, its glyphs one cell apart; strokes thicken as it grows."""
    thick = 1.1 * h / 5

    def glyph(ch):
        w = glyph_width(ch, h)
        dw, dh = w * 2, h * 4
        paths = [[(x * (dw - 1), y * (dh - 1)) for x, y in path] for path in GLYPH[ch]]

        def cell(c, r):
            bits = sum(bit for dx, dy, bit in BRAILLE if any(near(2 * c + dx + 0.5, 4 * r + dy + 0.5, p, thick) for p in paths))
            return chr(0x2800 + bits) if bits else " "

        return ["".join(cell(c, r) for c in range(w)) for r in range(h)]

    return [" ".join(rows) for rows in zip(*(glyph(ch) for ch in rank))]


def card_face(rank, suit, W, H):
    """A big card's face: the rank top left and the suit bottom right, both in braille dots and as tall as each other,
    as big as the card allows; red for hearts and diamonds. A card too small for that keeps the rank in thin strokes
    and the plain suit symbol."""
    for h in range(H - 2, 4, -1):  # cells are twice as tall as wide: a suit 6 by 5 cells draws square
        wide = sum(glyph_width(ch, h) for ch in rank) + len(rank) - 1
        if wide + 1 + h * 6 // 5 <= W:
            rk, st = dotted_rank(rank, h), dotted(suit, h * 6 // 5, h)
            break
    else:
        g = max(1, min((W - 10) // 2, H // 3))
        rk, st = [" ".join(parts) for parts in zip(*(strokes(ch, g) for ch in rank))], [suit]
    face = []
    for r in range(H):
        left = rk[r] if r < len(rk) else " " * len(rk[0])
        right = st[r - (H - len(st))] if r >= H - len(st) else " " * len(st[0])
        line = left + " " * (W - len(left) - len(right)) + right
        face.append(RED.format(line) if suit in "♥♦" else line)
    return face


def hjoin(blocks, gap=" "):
    """Multi-line blocks side by side."""
    return "\n".join(gap.join(parts) for parts in zip(*(b.split("\n") for b in blocks)))


def words(lo, hi, name="words"):
    with open(f"{HERE}/{name}.txt") as f:
        return [w for w in f.read().split() if lo <= len(w) <= hi]


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write_json(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        json.dump(value, f)
    os.replace(tmp, path)


# --- wordle ---

def wordle_score(guess, answer):
    """g = right spot, y = elsewhere, x = absent. A repeated letter is matched once."""
    marks = ["x"] * 5
    spare = []
    for i, (g, a) in enumerate(zip(guess, answer)):
        if g == a:
            marks[i] = "g"
        else:
            spare.append(a)
    for i, g in enumerate(guess):
        if marks[i] == "x" and g in spare:
            marks[i] = "y"
            spare.remove(g)
    return "".join(marks)


def wordle_solved(g):
    return bool(g["guesses"]) and g["guesses"][-1] == g["answer"]


def guessable():
    """Words Wordle accepts: the five-letter words of ENABLE (public domain, guesses.txt) and every answer."""
    with open(f"{HERE}/guesses.txt") as f:
        return set(f.read().split()) | set(words(5, 5))


def wordle_move(g, arg):
    if wordle_solved(g) or len(g["guesses"]) >= 6:
        return OVER
    if len(arg) != 5:
        return "guess five letters, e.g. .?crane"
    if arg in g["guesses"]:
        return f"already guessed {arg.upper()}"
    if arg not in guessable():
        return f"{arg.upper()} is not in the word list"
    g["guesses"].append(arg)
    return "ok"


TILE = {"g": "\033[30;42m", "y": "\033[30;43m", "x": "\033[97;100m"}
BLANK = "\033[30;47m"  # a tile typed in but not turned over yet
HOT = "\033[97;41m"  # white on red: a guess that does not count, the answer after a loss


def tile(code, c=" "):
    """A letter on its coloured tile: one cell at scale 0, three at 1, then taller and wider (lines joined by \\n)."""
    k = scale("wordle")
    if k <= 1:
        return f"{code}{' ' * k}{c.upper()}{' ' * k}{PLAIN}"
    w, h = 4 * k - 1, 2 * k - 1
    return "\n".join(f"{code}{(c.upper() if r == h // 2 else ' '):^{w}}{PLAIN}" for r in range(h))


def gap_tile():
    """Empty space the size of a tile."""
    return "\n".join(" " * len(visible(line)) for line in tile("").split("\n"))


def wordle_tail(g):
    s = g.get("stats")
    record = f" · won {s['won']} of {s['played']} · streak {s['streak']}" if s and g.get("counted") else ""
    if wordle_solved(g):
        return f"solved in {len(g['guesses'])} · .new{record}"
    if len(g["guesses"]) >= 6:
        return f"answer {g['answer'].upper()} · .new{record}"
    return f"{6 - len(g['guesses'])} left · .?guess"


def wordle_render(g):
    rows = [
        "".join(TILE[m] + c.upper() for c, m in zip(guess, wordle_score(guess, g["answer"]))) + "\033[0m"
        for guess in g["guesses"]
    ]
    return " ".join(["WORDLE", *rows, wordle_tail(g)])


WORDS = {"g": "right", "y": "elsewhere", "x": "no"}


def wordle_plain(g):
    """The board as words, for a screen reader: each guess's letters with their marks spelled out."""
    rows = [f"{guess.upper()}: " + ", ".join(f"{c.upper()} {WORDS[m]}" for c, m in zip(guess, wordle_score(guess, g["answer"])))
            for guess in g["guesses"]]
    return "\n".join(["WORDLE", *rows, wordle_tail(g)])


def wordle_row(guess, answer, flipped=5, edge=None, dim=False):
    """One guess, each letter on its coloured tile; tiles from `flipped` on are still blank, tile `edge` is mid-turn."""
    marks = wordle_score(guess, answer)
    return hjoin([tile(TILE["x"], "─") if i == edge else tile(TILE["x" if dim else m], c) if i < flipped else tile(BLANK, c)
                  for i, (c, m) in enumerate(zip(guess, marks))])


def typed(letters, code=BLANK):
    """A row being typed: the letters so far, then empty tiles up to five."""
    return hjoin([*(tile(code, c) for c in letters), *[tile(BLANK)] * (5 - len(letters))])


def wordle_lost(g):
    return len(g["guesses"]) >= 6 and not wordle_solved(g)


def wordle_inline(g, last=None, tail=None, extra=None, dim=False, banner=None):
    """One row of tiles per guess; the arguments draw a frame: `last` replaces the newest row, `extra` adds a row
    under the guesses (being typed, or the answer), `dim` greys every tile. A lost game shows the answer in red."""
    rows = [wordle_row(guess, g["answer"], dim=dim) for guess in g["guesses"]]
    if last:
        rows[-1] = last
    if extra is None and wordle_lost(g):
        extra = typed(g["answer"], HOT)
    if banner is None:
        banner = big("SOLVED!", lambda i: "1;92", "wordle") if wordle_solved(g) else []
    if scale("wordle") == 0:  # one-cell tiles: two guesses a line
        rows = ["  ".join(rows[i:i + 2]) for i in range(0, len(rows), 2)]
    body = ("\n\n" if scale("wordle") >= 2 else "\n").join([*rows, *([extra] if extra else [])])  # tall tiles need air
    return "\n".join(["WORDLE", *([body] if body else []), *banner, tail or wordle_tail(g)])


def wordle_frames(g):
    """Frames of [text, ms, sound] for the guess just made: typed in, the tiles turn one by one, then a solved row
    hops and shimmers, or a lost board greys and shakes while the answer is typed in red and flashes."""
    guess, answer = g["guesses"][-1], g["answer"]
    before = {**g, "guesses": g["guesses"][:-1]}
    frames = [[wordle_inline(before, extra=typed(guess[:k])), 80, "type"] for k in range(1, 6)]
    for k in range(5):
        frames.append([wordle_inline(g, last=wordle_row(guess, answer, k, edge=k), tail=wordle_tail(before)), 70, None])
        frames.append([wordle_inline(g, last=wordle_row(guess, answer, k + 1), tail=wordle_tail(before)), 110, "flip"])
    if wordle_solved(g):
        green = [tile(TILE["g"], c) for c in guess]
        for k in range(5 if scale("wordle") else 0):  # each tile hops up in turn (no room at scale 0)
            up = hjoin([t if i == k else gap_tile() for i, t in enumerate(green)])
            down = hjoin([gap_tile() if i == k else t for i, t in enumerate(green)])
            frames.append([wordle_inline(g, last=f"{up}\n{down}", tail=" ", banner=[]), 90, "win" if k == 0 else None])
        for f in range(6):
            shine = hjoin([tile(f"\033[{SHIMMER_CODES[(i + f) % 6]};42m", c) for i, c in enumerate(guess)])
            frames.append([wordle_inline(g, last=shine, tail=" ", banner=[]), 90, None])
        word = "SOLVED!"
        return frames + [[wordle_inline(g, tail=GOOD.format(word[:k]) + "▌", banner=big(word[:k], lambda i: "1;92", "wordle")), 90, None]
                         for k in range(1, len(word) + 1)]
    if not wordle_lost(g):
        return frames
    grey = wordle_inline(g, dim=True, extra="")
    frames += [[grey, 250, "miss"], *shake(grey, None)]
    frames += [[wordle_inline(g, dim=True, extra=typed(answer[:k], HOT)), 130, "type"] for k in range(1, 6)]
    plain = hjoin([tile(BLANK, c) for c in answer])
    frames += [[wordle_inline(g, dim=True, extra=typed(answer, HOT) if f % 2 == 0 else plain), 150, None if f else "lose"]
               for f in range(7)]
    return frames


def wordle_miss_frames(g, guess, why="five letters, e.g. .?crane"):
    """A guess that does not count (not five letters, or not a word): typed in, crossed out in red, shaken off."""
    guess = guess[:8]
    frames = [[wordle_inline(g, extra=typed(guess[:k]), tail=" "), 80, "type"] for k in range(1, len(guess) + 1)]
    crossed = wordle_inline(g, extra=hjoin([tile(HOT, "✗") for _ in guess]), tail=RED.format(f"✗ {why}"))
    return frames + [[crossed, 200, "miss"], *shake(crossed, None), [crossed, 300, None]]


# --- hangman ---

def hangman_lives(g):
    return 6 - sum(c not in g["word"] for c in g["tried"]) - len(g.get("wrong_words", []))


def hangman_won(g):
    return all(c in g["tried"] for c in g["word"])


def hangman_move(g, arg):
    if hangman_won(g) or hangman_lives(g) <= 0:
        return OVER
    if len(arg) == len(g["word"]) > 1:  # the whole word: right wins, wrong costs a life
        if arg == g["word"]:
            g["tried"] += "".join(dict.fromkeys(c for c in arg if c not in g["tried"]))
            return "ok"
        if arg in g.get("wrong_words", []):
            return f"already tried {arg}"
        g.setdefault("wrong_words", []).append(arg)
        return f"{arg.upper()} is not it · one life gone"
    if len(arg) != 1:
        return f"one letter, or the whole {len(g['word'])}-letter word"
    if arg in g["tried"]:
        return f"already tried {arg}"
    g["tried"] += arg
    return "ok"


def hangman_letters(g):
    shown = " ".join(c if c in g["tried"] else "_" for c in g["word"])
    wrong = " ".join(c for c in g["tried"] if c not in g["word"])
    return shown, wrong


def hangman_tail(g):
    if hangman_won(g):
        return f"solved · .new · {hangman_score(g)}"
    if hangman_lives(g) <= 0:
        return f"it was {g['word']} · .new · {hangman_score(g)}"
    return f"{hangman_lives(g)} lives · .?letter or word · {hangman_score(g)}"


def hangman_render(g):
    shown, wrong = hangman_letters(g)
    return " · ".join(p for p in (f"HANGMAN {shown}", wrong and f"✗ {wrong}", hangman_tail(g)) if p)


# Each figure: the drawing, then which miss draws each cell under it (0 head, 1 body, 2 left arm, 3 right arm,
# 4 left leg, 5 right leg; "." the gallows, a space nothing). Small, medium, large; scale picks the one that fits.
FIGURES = [
    (["  ┌───┐",
      "  │   O",
      "  │  /|\\",
      "  │  / \\",
      "  │",
      "══╧══"],
     ["  .....",
      "  .   0",
      "  .  213",
      "  .  4 5",
      "  .",
      "....."]),
    (["  ┌─────┐",
      "  │     │",
      "  │    ( )",
      "  │    /|\\",
      "  │   / | \\",
      "  │     |",
      "  │    / \\",
      "  │   /   \\",
      "  │",
      "══╧══════"],
     ["  .......",
      "  .     .",
      "  .    000",
      "  .    213",
      "  .   2 1 3",
      "  .     1",
      "  .    4 5",
      "  .   4   5",
      "  .",
      "........."]),
    (["  ┌─────────┐",
      "  │         │",
      "  │       ╭───╮",
      "  │       │   │",
      "  │       ╰─┬─╯",
      "  │        /│\\",
      "  │       / │ \\",
      "  │      /  │  \\",
      "  │         │",
      "  │        / \\",
      "  │       /   \\",
      "  │      /     \\",
      "  │",
      "══╧══════════"],
     ["  ...........",
      "  .         .",
      "  .       00000",
      "  .       0   0",
      "  .       00000",
      "  .        213",
      "  .       2 1 3",
      "  .      2  1  3",
      "  .         1",
      "  .        4 5",
      "  .       4   5",
      "  .      4     5",
      "  .",
      "............."]),
    ([" O", "/|\\", "/ \\"],  # the smallest layout: no gallows
     [" 0", "213", "4 5"]),
]


def figure_size():
    k = scale("hangman")
    return 3 if SIZE and k == 0 else 0 if k <= 1 else 1 if k <= 3 else 2


def figure_strokes(part):
    """The cells of body part `part` in drawing order: top down, and outward from the body on each row."""
    art, mask = FIGURES[figure_size()]
    middle = art[0].index("┐") if "┐" in art[0] else 1
    cells = [(r, c) for r, line in enumerate(mask) for c, m in enumerate(line) if m == str(part)]
    return sorted(cells, key=lambda rc: (rc[0], abs(rc[1] - middle)))


def hangman_figure(wrong, red=None, drawn=None):
    """The gallows and the first `wrong` body parts. Part `red` is red ("all": every part, -1: none); `drawn` lists
    the cells of the newest part drawn so far while it draws in (all of it when None)."""
    art, mask = FIGURES[figure_size()]
    out = []
    for r, (line, parts) in enumerate(zip(art, mask)):
        runs = []  # [style, text]: neighbouring cells of one style share one colour code
        for c, (ch, part) in enumerate(zip(line, parts)):
            if part == ".":
                style = WOOD
            elif part == " ":
                style = None
            else:
                n = int(part)
                shown = n < wrong and (n != wrong - 1 or drawn is None or (r, c) in drawn)
                style = "hidden" if not shown else RED if red == "all" or n == red else BODY
            if style == "hidden":
                style, ch = None, " "
            if runs and runs[-1][0] == style:
                runs[-1][1] += ch
            else:
                runs.append([style, ch])
        out.append("".join(style.format(text) if style else text for style, text in runs))
    return out


def hangman_cells(g, glow=(), tint=None):
    """The word row: tried letters shown, `glow` positions lit green, a lost word's missing letters in red."""
    lost = hangman_lives(g) <= 0
    return " ".join([
        GLOW.format(c.upper()) if i in glow
        else tint(i, c.upper()) if tint
        else LETTER.format(c.upper()) if c in g["tried"]
        else RED.format(c.upper()) if lost
        else "\033[2m_" + PLAIN
        for i, c in enumerate(g["word"])
    ])


def hangman_inline(g, cells=None, misses=None, red=None, shift=0, tail=None, drawn=None):
    """The board; the arguments draw one frame of an animation instead of the board at rest."""
    _, wrong = hangman_letters(g)
    misses = 6 - hangman_lives(g) if misses is None else misses
    lives = hangman_lives(g)
    mood = "92" if hangman_won(g) or lives >= 4 else "93" if lives >= 2 else "91"  # green, amber, red as lives run out
    red = ("all" if lives <= 0 else None) if red is None else red  # a lost figure stays red
    figure, word = hangman_figure(misses, red, drawn), cells or hangman_cells(g)
    if figure_size() == 3:  # the smallest layout: the word shares the title's line
        rows = [f"{TITLE.format('HANGMAN')}  {word}", *figure]
    else:
        rows = [TITLE.format("HANGMAN"), *figure, word]
    rows += [*([RED.format(f"✗ {wrong.upper()}")] if wrong else []), tail or f"\033[{mood}m{hangman_tail(g)}{PLAIN}"]
    return "\n".join(" " * shift + r for r in rows)


def hangman_frames(g):
    """Frames of [text, ms] for the guess just made, and the sound to play with them."""
    letter, word = g["tried"][-1], g["word"]
    before = {**g, "tried": g["tried"][:-1]}
    if letter not in word:
        misses = 6 - hangman_lives(g)
        # the new body part blinks red while the board shakes
        cells = hangman_cells(before)  # a losing miss keeps the word hidden until the reveal below
        # the new part draws in stroke by stroke, then blinks red while the board shakes
        strokes = figure_strokes(misses - 1)
        frames = [[hangman_inline(g, cells=cells, misses=misses, red=misses - 1, drawn=strokes[:k]), 60] for k in range(1, len(strokes) + 1)]
        frames += [[hangman_inline(g, cells=cells, misses=misses - i % 2, red=misses - 1, shift=1 - i % 2), 90] for i in range(6)]
        if hangman_lives(g) > 0:
            return frames, "miss"
        # then the missing letters appear one by one
        missing = [i for i, c in enumerate(word) if c not in g["tried"]]
        for k in range(1, len(missing) + 1):
            shown = set(missing[:k])
            cells = hangman_cells(before, tint=lambda i, c: RED.format(c) if i in shown else c if word[i] in g["tried"] else "_")
            frames.append([hangman_inline(g, cells=cells), 120])
        frames += [[hangman_inline(g, red=-1 if f % 2 else "all"), 160] for f in range(4)]  # the whole figure flashes red
        return frames, "lose"
    # each copy of the letter pops in green, left to right
    spots = [i for i, c in enumerate(word) if c == letter]
    frames = [[hangman_inline(g, cells=hangman_cells(before, glow=spots[:k])), 110] for k in range(1, len(spots) + 1)]
    frames[-1][1] = 350
    if not hangman_won(g):
        return frames, "hit"
    # the solved word shimmers
    for f in range(10):
        cells = hangman_cells(g, tint=lambda i, c: SHIMMER[(i + f) % len(SHIMMER)].format(c))
        frames.append([hangman_inline(g, cells=cells, tail=("✦ solved ✦" if f % 2 else "✧ solved ✧") + " · .new"), 90])
    return frames, "win"


# --- blackjack ---

def card_value(card):
    return 11 if card[0] == "A" else 10 if card[0] in "TJQK" else int(card[0])


def hand_value(cards):
    total = sum(card_value(c) for c in cards)
    aces = sum(c[0] == "A" for c in cards)
    while total > 21 and aces:
        total -= 10
        aces -= 1
    return total


def is_soft(cards):
    """An ace is still counted as 11."""
    return any(c[0] == "A" for c in cards) and sum(1 if c[0] == "A" else card_value(c) for c in cards) + 10 == hand_value(cards)


def blackjack_upgrade(g):
    """A table saved before splits existed had one hand under "player"."""
    if "player" in g:
        g["hands"], g["at"] = [{"cards": g.pop("player"), "bet": BET, "result": g.get("result", "")}], 0
    g.setdefault("log", [])
    return g


def blackjack_deal(g):
    chips, note = g.get("chips", 100), None
    if chips < BET:  # broke: start over, and count it
        chips, g["resets"] = 100, g.get("resets", 0) + 1
        note = f"broke · chips reset to 100 · reset #{g['resets']}"
    deck = [r + s for r in "A23456789TJQK" for s in "♠♥♦♣"]
    random.shuffle(deck)
    g.pop("player", None)
    g.update(chips=chips - BET, hands=[{"cards": deck[:2], "bet": BET}], at=0, dealer=deck[2:4], deck=deck[4:],
             result="", won=0, log=[])
    # the dealer peeks: a natural on either side ends the hand at once; under an ace the peek waits for insurance
    if hand_value(deck[:2]) == 21 or (hand_value(deck[2:4]) == 21 and deck[2][0] != "A"):
        blackjack_settle(g)
    elif deck[2][0] == "A":
        g["offer"] = True
    return note


def blackjack_settle(g):
    hands, dealer = g["hands"], g["dealer"]
    natural = len(hands) == 1 and len(hands[0]["cards"]) == 2 and hand_value(hands[0]["cards"]) == 21
    dealer_natural = len(dealer) == 2 and hand_value(dealer) == 21
    if not natural and any(hand_value(h["cards"]) <= 21 for h in hands):
        while hand_value(dealer) < 17:
            dealer.append(g["deck"].pop())
    d = hand_value(dealer)
    g["won"] = 3 * (BET // 2) if g.pop("insured", False) and dealer_natural else 0  # the stake back and 2:1
    for h in hands:
        p, bet = hand_value(h["cards"]), h["bet"]
        if p > 21:
            h["result"], back = "bust", 0
        elif natural and not dealer_natural:
            h["result"], back = "blackjack", bet * 5 // 2
        elif dealer_natural and not natural:
            h["result"], back = "lose", 0
        elif d > 21 or p > d:
            h["result"], back = "win", bet * 2
        elif p == d:
            h["result"], back = "push", bet
        else:
            h["result"], back = "lose", 0
        g["won"] += back
    g["chips"] += g["won"]
    g["result"] = " / ".join(h["result"] for h in hands)


def can_double(g):
    """On a hand's first two cards, split hands too, but not split aces (they get one card)."""
    return not g["result"] and len(g["hands"][g["at"]]["cards"]) == 2 and g["chips"] >= BET and not split_aces(g)


def can_split(g):
    """A first pair of equal value, once a hand."""
    cards = g["hands"][0]["cards"]
    return can_surrender(g) and card_value(cards[0]) == card_value(cards[1]) and g["chips"] >= BET


def can_surrender(g):
    """Late surrender: the first two cards of an unsplit hand."""
    return not g["result"] and len(g["hands"]) == 1 and len(g["hands"][0]["cards"]) == 2


def split_aces(g):
    return len(g["hands"]) == 2 and g["hands"][0]["cards"][0][0] == "A"


def blackjack_next(g):
    """The hand in play is finished: play the next split hand, or settle once none is left."""
    while g["at"] + 1 < len(g["hands"]):
        g["at"] += 1
        # split aces take one card each; a split hand that makes 21 has nothing left to decide
        if not split_aces(g) and hand_value(g["hands"][g["at"]]["cards"]) < 21:
            return
    blackjack_settle(g)


MOVES = ".?h hit · .?s stand · .?d double · .?p split · .?r surrender · .?i insurance"
ALIAS = {"hit": "h", "stand": "s", "double": "x", "split": "p", "surrender": "r", "insure": "i", "insurance": "i", "deal": "d"}


def blackjack_key(g, arg):
    """A move as the table keys it: words become letters; d doubles while a hand is live and deals once it is over
    (x is the old key for double and still works)."""
    arg = ALIAS.get(arg, arg)
    return "x" if arg == "d" and not g["result"] else arg
INSURANCE = ("Insurance pays 2:1, so it only pays off if the hole card is a 10 more than 1 time in 3. "
             "From one deck that's at best 16 in 49, just under. Don't take it.")


def blackjack_move(g, arg):
    blackjack_upgrade(g)
    arg = blackjack_key(g, arg)
    if g["result"]:
        if arg != "d":
            return "hand over, .?d to deal"
        return blackjack_deal(g) or "ok"
    if arg not in ("h", "s", "x", "p", "r", "i"):
        return MOVES
    if arg == "x" and not can_double(g):
        return "double only on a hand's first two cards, with 10 chips to spare"
    if arg == "p" and not can_split(g):
        return "split only a first pair, once a hand, with 10 chips to spare"
    if arg == "r" and not can_surrender(g):
        return "surrender only on your first two cards, before a split"
    if arg == "i" and not g.get("offer"):
        return "insurance only when the dealer shows an ace, before your first move"
    if g.pop("offer", False):  # insured or not, the dealer now peeks under the ace
        if arg == "i":
            g["chips"] -= BET // 2
            g["insured"] = True
            g["log"].append(["insurance vs A", "i", "n", INSURANCE, *([True] if g.pop("hinted", False) else [])])
        if hand_value(g["dealer"]) == 21:
            blackjack_settle(g)
            return "the dealer has blackjack" + (" · insurance pays 15" if arg == "i" else "")
        if arg == "i":
            return "no dealer blackjack · the 5 for insurance is lost"
    g["log"].append([situation(g), arg, chart_play(g), chart_why(g), *([True] if g.pop("hinted", False) else [])])
    hand = g["hands"][g["at"]]
    if arg == "r":  # half the bet back, the hand is over
        hand["result"], g["won"] = "surrender", hand["bet"] // 2
        g["chips"] += g["won"]
        g["result"] = "surrender"
        return "ok"
    if arg == "p":
        g["chips"] -= BET
        first, second = hand["cards"]
        g["hands"] = [{"cards": [first, g["deck"].pop()], "bet": BET}, {"cards": [second, g["deck"].pop()], "bet": BET}]
        done = split_aces(g) or hand_value(g["hands"][0]["cards"]) == 21
    elif arg == "s":
        done = True
    else:
        if arg == "x":
            g["chips"] -= BET
            hand["bet"] += BET
        hand["cards"].append(g["deck"].pop())
        done = arg == "x" or hand_value(hand["cards"]) >= 21
    if done:
        blackjack_next(g)
    return "ok"


def blackjack_render(g):
    blackjack_upgrade(g)

    def show(cards):
        return " ".join(c.replace("T", "10") for c in cards)

    you = "BLACKJACK you " + " / ".join(f"{show(h['cards'])} ={hand_value(h['cards'])}" for h in g["hands"])
    if g["result"]:
        dealer = f"dealer {show(g['dealer'])} ={hand_value(g['dealer'])}"
        return " · ".join([you, dealer, g["result"], f"chips {g['chips']}", ".?d deal"])
    return " · ".join([you, f"dealer {show(g['dealer'][:1])} ??", f"chips {g['chips']}", ".?h hit .?s stand"])


# --- blackjack strategy (.coach) ---

# Wizard of Odds, "Single-Deck, Dealer Stands on Soft 17" (https://wizardofodds.com/games/blackjack/strategy/1-deck/),
# copied cell by cell from its chart image bj_1d_s17.gif on 2026-12-13; nothing here is computed.
# Columns are the dealer's card: 2 3 4 5 6 7 8 9 10 A.
# H hit · S stand · Dh double else hit · Ds double else stand · P split · Ph split if doubling after a split
# is allowed, else hit · Pd split if doubling after a split is allowed, else double · Rh/Rs surrender else hit/stand
HARD = {  # the chart's rows "5-7" (also used for 4, a pair of 2s that cannot be split) and "17+"
    7: "H H H H H H H H H H",
    8: "H H H Dh Dh H H H H H",
    9: "Dh Dh Dh Dh Dh H H H H H",
    10: "Dh Dh Dh Dh Dh Dh Dh Dh H H",
    11: "Dh Dh Dh Dh Dh Dh Dh Dh Dh Dh",
    12: "H H S S S H H H H H",
    13: "S S S S S H H H H H",
    14: "S S S S S H H H H H",
    15: "S S S S S H H H H H",
    16: "S S S S S H H H Rh Rh",
    17: "S S S S S S S S S S",
}
SOFT = {  # the chart's rows 13-19 and "20+"; 12 is from the page's text: aces that cannot be split
    12: "H H H Dh Dh H H H H H",  # double against 5 or 6, otherwise hit
    13: "H H Dh Dh Dh H H H H H",
    14: "H H Dh Dh Dh H H H H H",
    15: "H H Dh Dh Dh H H H H H",
    16: "H H Dh Dh Dh H H H H H",
    17: "Dh Dh Dh Dh Dh H H H H H",
    18: "S Ds Ds Ds Ds S S H H S",
    19: "S S S S Ds S S S S S",
    20: "S S S S S S S S S S",
}
PAIRS = {  # the chart has no row for 5s or tens: those are read as hard 10 and 20
    "2": "Ph P P P P P H H H H",
    "3": "Ph Ph P P P P Ph H H H",
    "4": "H H Ph Pd Pd H H H H H",
    "6": "P P P P P Ph H H H H",
    "7": "P P P P P P Ph H Rs H",
    "8": "P P P P P P P P P P",
    "9": "P P P P P S P P S S",
    "A": "P P P P P P P P P P",
}
UP = ("2", "3", "4", "5", "6", "7", "8", "9", "T", "A")
PLAY = {"h": "hit", "s": "stand", "x": "double", "p": "split", "r": "surrender", "n": "no insurance"}


def chart_code(g):
    """The chart's cell for the hand in play."""
    cards, up = g["hands"][g["at"]]["cards"], g["dealer"][0][0]
    col = UP.index("T" if up in "JQK" else up)
    rank = "A" if cards[0][0] == "A" else str(card_value(cards[0]))
    if can_split(g) and rank in PAIRS:
        return PAIRS[rank].split()[col]
    total = hand_value(cards)
    return (SOFT[min(total, 20)] if is_soft(cards) else HARD[min(max(total, 7), 17)]).split()[col]


def chart_play(g):
    """The chart's move for the hand in play, as this table's rules allow it: doubling after a split is allowed (so
    Ph and Pd split), surrender only on the first two cards."""
    double, give_up = "x" if can_double(g) else None, "r" if can_surrender(g) else None
    return {"H": "h", "S": "s", "Dh": double or "h", "Ds": double or "s", "P": "p", "Ph": "p", "Pd": "p",
            "Rh": give_up or "h", "Rs": give_up or "s"}[chart_code(g)]


def chart_why(g):
    """One plain reason for the chart's move, in words; no odds are worked out here."""
    cards, code, best = g["hands"][g["at"]]["cards"], chart_code(g), chart_play(g)
    total, soft, up = hand_value(cards), is_soft(cards), card_value(g["dealer"][0])
    dealer = "an ace" if up == 11 else f"a {up}"
    if best == "r":
        return f"Your {total} against {dealer} loses more often than not. Surrender: give up half the bet, keep the other half."
    if code in ("Rh", "Rs"):
        return f"The chart surrenders here, but only on your first two cards. The next best move: {PLAY[best]}."
    if best == "p":
        if cards[0][0] == "A":
            return "Two aces together are a weak 12. Split them: each ace starts its own hand toward 21."
        if card_value(cards[0]) == 8:
            return "Two 8s make 16, the hardest total to play. Split them into two hands that start from 8."
        return f"The chart says two hands from {card_value(cards[0])} do better than one {total} against {dealer}. Split."
    if best == "x":
        if soft:
            return f"One card can't bust a soft {total}, and {dealer} is a weak dealer card. Double: twice the bet, one card."
        if total >= 10:
            return f"{total} is a strong total to take one card on. Double: twice the bet, one card."
        return f"{dealer.capitalize()} is a weak dealer card. Double on your {total}: twice the bet, one card."
    if best == "h":
        if soft:
            return f"One card can't bust a soft {total}. Hit to make it better."
        if total <= 11:
            return f"No single card can bust {total}. Hit."
        if up <= 6:  # only 12 against a 2 or 3 is a hit against a low card
            return f"{dealer.capitalize()} isn't weak enough to wait on. Only a 10-value card busts your 12. Hit."
        return f"{dealer.capitalize()} often ends on 17 or more, and {total} loses to that. Hit, even with the bust risk."
    if soft or total >= 17:
        return f"{'Soft ' if soft else ''}{total} is already a good hand. Stand."
    return f"{dealer.capitalize()} is a weak dealer card: the dealer must draw to 17 and often busts. Stand and let that happen."


def situation(g):
    """The hand in play against the dealer's card, as the chart names it: hard 16 vs 10, soft 18 vs 6, 8s vs A."""
    cards, up = g["hands"][g["at"]]["cards"], g["dealer"][0][0]
    up = "10" if up in "TJQK" else up
    if can_split(g):
        return f"{'A' if cards[0][0] == 'A' else card_value(cards[0])}s vs {up}"
    return f"{'soft' if is_soft(cards) else 'hard'} {hand_value(cards)} vs {up}"


DID = {"h": "hit", "s": "stood", "x": "doubled", "p": "split", "r": "surrendered", "i": "took insurance"}


def coach(g):
    """While a hand is live: the chart's next move first, then why. After it: the score, then each play, with the
    reason under any miss. A play made right after asking is marked hinted and left out of the score."""
    blackjack_upgrade(g)
    graded = [entry for entry in g["log"] if len(entry) < 5]
    right = sum(entry[1] == entry[2] for entry in graded)
    hinted = len(g["log"]) - len(graded)
    score = f"{right} of {len(graded)} by the book" + (f" · {hinted} hinted, not counted" if hinted else "")
    if not g["result"]:
        best = chart_play(g)
        key = "d" if best == "x" else best
        rows = [f"COACH {GOOD.format(f'▶ .?{key}  {PLAY[best]}')} · {situation(g)}", f"  {WHY.format(chart_why(g))}"]
        if g.get("offer"):
            rows += [f"  {GOOD.format('no insurance')} · {WHY.format(INSURANCE)}"]
        return "\n".join(rows + ([f"  so far: {score}"] if g["log"] else []))
    if not g["log"]:
        return "COACH · no plays to grade this hand · next: .?d"
    rows = [f"COACH · {score} · next: .?d"]
    for where, did, best, *why in g["log"][-5:]:  # a hand rarely has more; the newest matter most
        hint = " · hinted" if len(why) > 1 else ""
        if did == best:
            rows.append(f"{GOOD.format('✓')} {where} · you {DID[did]}{hint}")
        else:
            rows.append(f"{RED.format('✗')} {where} · you {DID[did]} · chart: {PLAY[best]}{hint}")
            rows += [f"  {WHY.format(why[0])}"] if why else []
    return "\n".join(rows)


# --- blackjack table ---

PLAIN = "\033[0m"
RED = "\033[91m{}" + PLAIN
GOOD = "\033[92m{}" + PLAIN
GLOW = "\033[30;42m{}" + PLAIN  # a letter just found
WOOD = "\033[33m{}" + PLAIN  # the gallows
BODY = "\033[1;96m{}" + PLAIN  # the hanged figure
LETTER = "\033[1;97m{}" + PLAIN  # a letter found
TITLE = "\033[1;95m{}" + PLAIN
SHIMMER_CODES = (91, 93, 92, 96, 94, 95)
SHIMMER = tuple(f"\033[{n}m{{}}" + PLAIN for n in SHIMMER_CODES)
DEALER = "\033[1;95m{}" + PLAIN
YOU = "\033[1;96m{}" + PLAIN
ALARM = "\033[97;41m {} " + PLAIN  # white on red, for BUST flashing
WORD = {"bust": RED.format("BUST!"), "lose": RED.format("LOSE")}
WHY = "\033[3m{}" + PLAIN  # italic, for the coach's reasons
BIG = {  # two rows of half blocks per letter, for the big moments
    "A": ("▄▀█", "█▀█"), "B": ("█▄▄", "█▄█"), "C": ("█▀▀", "█▄▄"), "D": ("█▀▄", "█▄▀"), "E": ("█▀▀", "██▄"),
    "I": ("█", "█"), "J": ("  █", "█▄█"), "K": ("█▄▀", "█ █"), "L": ("█  ", "█▄▄"), "N": ("█▄ █", "█ ▀█"),
    "O": ("█▀█", "█▄█"), "S": ("█▀", "▄█"), "T": ("▀█▀", " █ "), "U": ("█ █", "█▄█"), "V": ("█ █", "▀▄▀"),
    "W": ("█ █ █", "▀▄▀▄▀"), "!": ("█", "▄"),
}


HALF = {"█": (1, 1), "▀": (1, 0), "▄": (0, 1), " ": (0, 0)}  # a cell's top and bottom pixel
CELL = {pixels: c for c, pixels in HALF.items()}


def grow(glyph, b):
    """A two-row glyph b times bigger: each half-cell pixel becomes b by b."""
    px = [[HALF[c][half] for c in glyph[row]] for row in (0, 1) for half in (0, 1)]
    px = [[p for p in line for _ in range(b)] for line in px for _ in range(b)]
    return ["".join(CELL[(top, bottom)] for top, bottom in zip(px[r], px[r + 1])) for r in range(0, len(px), 2)]


def big(word, code=lambda i: "1", game="blackjack"):
    """`word` in block letters, letter i coloured by the SGR code code(i); 2 rows, more as `game` is drawn bigger."""
    if scale(game) == 0:
        return []
    b = max(1, (scale(game) + 1) // 2)
    glyphs = [grow(BIG[c], b) for c in word]
    return [" " + (" " * b).join(f"\033[{code(i)}m{g[row]}{PLAIN}" for i, g in enumerate(glyphs)) for row in range(2 * b)]


def result_banner(result):
    """A finished single hand's result in block letters; none for a push."""
    if result == "blackjack":
        return big("BLACKJACK", lambda i: SHIMMER_CODES[i % 6])
    words = {"win": ("WIN", "1;92")}  # block letters only celebrate
    return big(words[result][0], lambda i: words[result][1]) if result in words else []


SAMPLE = {  # each game's tallest everyday boards: fitted once per size so a game keeps one size
    "blackjack": lambda: [blackjack_inline({"chips": 100, "hands": [{"cards": ["T♠", "2♦", "3♣", "4♥"], "bet": 10, "result": "win"}],
                                            "at": 0, "dealer": ["Q♥", "7♣", "A♠"], "deck": [], "result": "win", "won": 20, "log": []})],
    "wordle": lambda: [wordle_inline({"answer": "crane", "guesses": ["slate"] * 6}),
                       wordle_inline({"answer": "crane", "guesses": ["slate"] * 5 + ["crane"]})],
    "hangman": lambda: [hangman_inline({"word": "planetary", "tried": "qxwvuz", "stats": {"score": 18}})],
}


def cards_art(cards, hidden=(), motion=None):
    """Cards side by side, those at `hidden` face down; hearts and diamonds in red. At scale 0 a card is one cell
    group like [10♠]; from scale 1 a box 4k+1 wide with 2k+1 rows of face. `motion` = (pad, width) draws the last card
    on its way in: `pad` spaces from its place and 0-5 wide, both as at scale 1."""
    k = scale("blackjack")
    W, H = 4 * k + (1 if k <= 1 else 3), 2 * k + 1  # from scale 2 a little wider: the big rank and suit side by side
    rows = [""] * (1 if k == 0 else H + 2)
    for i, c in enumerate(cards):
        pad, w = motion if motion and i == len(cards) - 1 else (0, 5)
        rank, suit = ("10" if c[0] == "T" else c[0]), c[1]
        pip = RED.format(suit) if suit in "♥♦" else suit
        if k == 0:
            face = "░░" if i in hidden else rank + pip
            card = ["[" + (face if w == 5 else "░" * (w // 2)) + "]"]
        else:
            pad, w = pad * W // 5, w * W // 5
            if w < W:
                face = [("░" if i in hidden else " ") * w] * H
            elif i in hidden:
                face = ["░" * W] * H
            elif k == 1:
                face = [" " * W] * H
                face[0], face[-1] = f"{rank:<{W}}", f"{rank:>{W}}"
                face[H // 2] = " " * ((W - 1) // 2) + pip + " " * (W // 2)
            else:
                face = card_face(rank, suit, W, H)
            card = ["┌" + "─" * w + "┐", *(f"│{f}│" for f in face), "└" + "─" * w + "┘"]
        rows = [r + (" " if r else "") + " " * pad + part for r, part in zip(rows, card)]
    return [f" {r}" for r in rows]


def result_word(result):
    return WORD.get(result, result.upper())


def blackjack_inline(g, hands=None, dealer=None, hide=None, chips=None, footer=None, move=None, dtotal=None, banner=None):
    """The table; the arguments draw one frame: the cards dealt so far, the hole card, chips mid-count, the dealer's
    total mid-count, and `move` = (row, pad, width, face down) for the last card of a row on its way in, where the
    row is "dealer" or a hand's number."""
    blackjack_upgrade(g)
    over = bool(g["result"])
    hands = [h["cards"] for h in g["hands"]] if hands is None else hands
    dealer = g["dealer"] if dealer is None else dealer
    hide = not over if hide is None else hide
    chips = g["chips"] if chips is None else chips

    def art(row, cards, hidden):
        if not move or move[0] != row:
            return hidden, cards_art(cards, hidden)
        hidden = {*hidden, len(cards) - 1} if move[3] else hidden
        return hidden, cards_art(cards, hidden, move[1:3])

    k = scale("blackjack")

    def section(label, art_rows):
        # at scale 0 a hand sits on its label's line
        return [f" {label}  {art_rows[0].strip()}"] if k == 0 else [" " + label, *art_rows]

    hidden, dealer_rows = art("dealer", dealer, {1} if hide else set())
    shown = [c for i, c in enumerate(dealer) if i not in hidden]
    total = dtotal or (f"{hand_value(shown)} + ?" if len(shown) < len(dealer) else hand_value(dealer))
    bet = sum(h["bet"] for h in g["hands"])
    head = f"BLACKJACK · chips {chips} · bet {bet}" if k == 0 else f"═══════ BLACKJACK ═══════ chips {chips} · bet {bet}"
    rows = [head, *section(DEALER.format(f"DEALER {total}"), dealer_rows)]
    blocks = []
    for i, cards in enumerate(hands):
        hidden, hand_rows = art(i, cards, set())
        value = hand_value([c for j, c in enumerate(cards) if j not in hidden])
        if len(hands) == 1:
            label = YOU.format(f"YOU {value}")
        else:
            mark = f" · {result_word(g['hands'][i]['result'])}" if over else " ◂" if i == g["at"] else ""
            label = YOU.format(f"YOU hand {i + 1} · {value}") + mark
        blocks.append(section(label, hand_rows))
    if len(blocks) > 1 and k >= 1:  # split hands side by side, so a split is no taller than one hand
        width = max(len(visible(line)) for line in blocks[0])
        blocks = [[a + " " * (width - len(visible(a))) + "   " + b.lstrip() for a, b in zip(*blocks)]]
    rows += [line for block in blocks for line in block]
    if not footer:
        moves = ("\033[2m.?h hit · .?s stand" + (" · .?d double" if can_double(g) else "") + (" · .?p split" if can_split(g) else "")
                 + (" · .?r surrender" if can_surrender(g) else "") + (" · .?i insure" if g.get("offer") else ""))
        words = " / ".join(result_word(h["result"]) for h in g["hands"]) if over else ""
        footer = f"{words} · chips {chips} · .?d deal · .coach" if over else moves + PLAIN
    if banner is None:
        banner = result_banner(g["hands"][0]["result"]) if over and len(g["hands"]) == 1 else []
    rail = "═" * (max(len(visible(r)) for r in rows) if k >= 2 else 25)
    return "\n".join([*rows, *banner, rail, footer])


def arrive(g, row, steps, **kw):
    """Frames of the last card of `row` coming in, one per (pad, width, face down, ms, sound) step."""
    return [[blackjack_inline(g, move=(row, pad, w, down), **kw), ms, sound] for pad, w, down, ms, sound in steps]


LAND = ((0, 0, False, 90, "card"), (0, 2, False, 90, None), (0, 5, False, 120, None))  # edge, half, whole card
TURN = ((0, 5, True, 250, None), (0, 3, True, 120, None), (0, 0, True, 120, None), (0, 3, False, 120, None),
        (0, 5, False, 350, "flip"))  # face down, narrowing to its edge, opening face up
# the hole card slides in from the right, rests, and teases a turn without showing its face: about 1.4 s
SLIDE = ((9, 0, True, 120, "card"), (6, 1, True, 120, None), (3, 3, True, 120, None), (0, 5, True, 400, None),
         (0, 3, True, 120, None), (0, 0, True, 120, None), (0, 3, True, 120, None), (0, 5, True, 300, None))


def blackjack_settle_frames(g, start):
    """The hole card turns and the dealer's total counts up, the dealer draws card by card, then the chips count
    up, or the result is typed out in red, flashes and the table shakes."""
    dealer, live = g["dealer"], {**g, "result": ""}  # results stay hidden until the dealer is done
    kw = {"hide": False, "chips": start}
    frames = arrive(live, "dealer", TURN, dealer=dealer[:2], footer="dealer's turn", **kw)
    up, two = hand_value(dealer[:1]), hand_value(dealer[:2])
    frames += [[blackjack_inline(live, dealer=dealer[:2], dtotal=str(up + (two - up) * s // 3), footer="dealer's turn", **kw), 110, None]
               for s in (1, 2, 3)]
    for k in range(3, len(dealer) + 1):
        frames += arrive(live, "dealer", (*LAND[:-1], (0, 5, False, 450, None)), dealer=dealer[:k], footer="dealer draws", **kw)
    bets = sum(h["bet"] for h in g["hands"])
    if not g["won"]:
        word = "BUST!" if all(h["result"] == "bust" for h in g["hands"]) else "LOSE"
        frames += [[blackjack_inline(g, chips=start, footer=RED.format(word[:k]) + "▌", banner=[]), 120, "type"]
                   for k in range(1, len(word) + 1)]
        frames += [[blackjack_inline(g, footer=RED.format(word) if f % 2 else ALARM.format(word),
                                     banner=[]), 150, None if f else "lose"] for f in range(6)]
        red = tint(blackjack_inline(g), 91)
        return frames + shake(red, None) + [[red, 180, None], [blackjack_inline(g), 180, None]]
    natural = g["hands"][0]["result"] == "blackjack"
    for s in range(1, 7):
        chips = start + g["won"] * s // 6
        footer = None
        if natural:
            footer = "".join(SHIMMER[(i + s) % len(SHIMMER)].format(c) for i, c in enumerate("✦ BLACKJACK ✦")) + f" · chips {chips}"
        sound = ("win" if natural else "chips" if g["won"] > bets else None) if s == 1 else None
        banner = big("BLACKJACK", lambda i: SHIMMER_CODES[(i + s) % 6]) if natural else None
        board = blackjack_inline(g, chips=chips, footer=footer, banner=banner)
        # a win pulses green while the chips count; a push stays plain
        frames.append([tint(board, 92) if g["won"] > bets and s % 2 else board, 110, sound])
    return frames


def tint(board, code):
    """The table's rails, header and footer in one colour (an SGR code), for a win or a loss."""
    rows = board.splitlines()
    return "\n".join(f"\033[{code}m{row}{PLAIN}" if "═" in row or i == len(rows) - 1 else row for i, row in enumerate(rows))


def blackjack_frames(old, g, cmd):
    """Frames of [text, ms, sound] for a deal, a hit, a double, a split or a stand; none for a move that changed nothing."""
    start = g["chips"] - g.get("won", 0) if g["result"] else g["chips"]
    if old:
        blackjack_upgrade(old)
        if cmd.startswith("?"):
            cmd = "?" + blackjack_key(old, cmd[1:])
    if cmd == "new" or (cmd == "blackjack" and not old) or (cmd == "?d" and old and old["result"]):
        player, dealer = g["hands"][0]["cards"], g["dealer"]
        live, kw = {**g, "result": ""}, {"chips": start, "footer": "dealing…"}
        frames = arrive(live, 0, LAND, hands=[player[:1]], dealer=[], **kw)
        frames += arrive(live, "dealer", LAND, hands=[player[:1]], dealer=dealer[:1], **kw)
        frames += arrive(live, 0, LAND, hands=[player], dealer=dealer[:1], **kw)
        frames += arrive(live, "dealer", SLIDE, hands=[player], dealer=dealer, hide=True, **kw)
        return frames + (blackjack_settle_frames(g, start) if g["result"] else [])
    if not old or old["result"] or cmd not in ("?h", "?s", "?x", "?p", "?r", "?i") or len(g["log"]) <= len(old["log"]):
        return []
    at, hands = old["at"], [h["cards"] for h in g["hands"]]
    live = {**g, "result": "", "at": at}  # the hand just played stays marked until its card is in
    frames = []
    if cmd == "?p":
        frames = [[blackjack_inline(live, hands=[cards[:1] for cards in hands], chips=start), 300, "card"]]
        frames += arrive(live, 0, LAND, hands=[hands[0], hands[1][:1]], chips=start)
        frames += arrive(live, 1, LAND, hands=hands, chips=start)
    elif cmd in ("?h", "?x"):
        frames = arrive(live, at, ((0, 0, True, 90, "card"), (0, 2, True, 90, None), *TURN), hands=hands, chips=start)
    return frames + (blackjack_settle_frames(g, start) if g["result"] else [])


# --- stats and word pools ---

LEVELS = (15, 35)  # the Hangman score that starts levels 2 and 3
RARE = {**dict.fromkeys("jqxz", 3), **dict.fromkeys("kvwyfb", 1)}


def level(score):
    return 1 + sum(score >= t for t in LEVELS)


def hangman_score(g):
    score = g.get("stats", {}).get("score", 0)
    lv = level(score)
    return f"score {score} · level {lv}" + (f", {LEVELS[lv - 1]} for the next" if lv <= len(LEVELS) else "")


def difficulty(word):
    """Rarer letters and fewer different letters make a word harder to find one letter at a time."""
    return sum(RARE.get(c, 0) for c in set(word)) + max(0, 8 - len(set(word)))


def hangman_pool(score):
    """The third of the Hangman words, sorted by difficulty, for the player's level."""
    pool = sorted(set(words(6, 10)) | set(words(4, 10, "hard")), key=lambda w: (difficulty(w), w))
    n, lv = len(pool) // 3, level(score)
    return pool[(lv - 1) * n:lv * n if lv < 3 else None]


def game_over(name, g):
    return wordle_solved(g) or len(g["guesses"]) >= 6 if name == "wordle" else hangman_won(g) or hangman_lives(g) <= 0


def record(state, name, won):
    """Count the open Wordle or Hangman game once in the player's stats; returns a note when the level changes."""
    g = state[name]
    s = state.setdefault("stats", {}).setdefault(name, {"played": 0, "won": 0, "streak": 0, "best": 0, "score": 0})
    before = level(s["score"])
    s["played"] += 1
    s["won"] += won
    s["streak"] = s["streak"] + 1 if won else 0
    s["best"] = max(s["best"], s["streak"])
    if name == "hangman":
        s["score"] = max(0, s["score"] + (1 + hangman_lives(g) if won else -3))
    g["counted"], g["stats"] = True, dict(s)
    after = level(s["score"])
    if name != "hangman" or after == before:
        return ""
    return f"LEVEL {after} · harder words from here" if after > before else f"back to level {after} · easier words"


def finish(state, name):
    """Count a Wordle or Hangman game that just ended."""
    g = state[name]
    if name in ("wordle", "hangman") and not g.get("counted") and game_over(name, g):
        return record(state, name, wordle_solved(g) if name == "wordle" else hangman_won(g))
    return ""


# --- commands ---

MOVE = {"wordle": wordle_move, "hangman": hangman_move, "blackjack": blackjack_move}
RENDER = {"wordle": wordle_render, "hangman": hangman_render, "blackjack": blackjack_render}
INLINE = {"wordle": wordle_inline, "hangman": hangman_inline, "blackjack": blackjack_inline}  # what a move prints into the chat


def letters_used(tried, target):
    tried = set(tried)

    def row(label, letters):
        return f"{label}: " + (" ".join(sorted(letters)).upper() or "none")

    return "\n".join([
        row("in the word", tried & set(target)),
        row("not in it", tried - set(target)),
        row("untried", set("abcdefghijklmnopqrstuvwxyz") - tried),
    ])


USED = {
    "wordle": lambda g: letters_used("".join(g["guesses"]), g["answer"]),
    "hangman": lambda g: letters_used(g["tried"], g["word"]),
}
# per game: example move, what a move does, what .! shows, what .new does
HELP = {
    "wordle": (".?crane", "guess a five-letter word", "letters used so far", "new word"),
    "hangman": (".?e", "guess a letter, or the whole word (a wrong word costs a life)", "letters used so far", "new word"),
    "blackjack": (".?h .?s .?d .?p .?r .?i", "hit, stand, double (deal once a hand is over), split, surrender, insurance; or the words: .?hit .?stand .?double .?deal", None,
                  "new hand, the bet is lost"),
}


def help_text(name):
    move, does, used, new = HELP[name]
    rows = [(move, does), *([(".coach", "the chart's next move, or your plays graded (Wizard of Odds basic strategy)")] if name == "blackjack" else []), *([(".!", used)] if used else []), (".?", "this list"), (".new", new), (".off", "hide the game"), (".hide", "fold the game away; any move brings it back"), (".mute", "sound on/off"), (".plain", "text only, no animation: for screen readers or terminals that draw ♠ ▀ wrong"),
            (".wordle .blackjack .hangman", "switch game, each one is saved")]
    return "\n".join([f"{name.upper()} commands", *(f"{cmd}  {what}" for cmd, what in rows)])


def new_game(name, state):
    """A fresh game; Wordle and Hangman skip answers seen in the last half of their pool."""
    if name == "blackjack":
        old = state.get("blackjack") or {}
        g = {"chips": old.get("chips", 100), "resets": old.get("resets", 0)}
        blackjack_deal(g)
        return g
    stats = dict(state.get("stats", {}).get(name, {}))
    pool = words(5, 5) if name == "wordle" else hangman_pool(stats.get("score", 0))
    recent = state.setdefault("recent", {}).get(name, [])
    pick = random.choice([w for w in pool if w not in recent] or pool)
    state["recent"][name] = (recent + [pick])[-(len(pool) // 2):]
    return {"answer": pick, "guesses": [], "stats": stats} if name == "wordle" else {"word": pick, "tried": "", "stats": stats}


def board_of(state, name):
    """The open game as the band shows it: drawn, or one plain line (`.plain`) for screen readers and terminals that
    draw ♠ or ▀ at the wrong width."""
    if not state.get("plain"):
        return INLINE[name](state[name])
    return wordle_plain(state[name]) if name == "wordle" else RENDER[name](state[name])


def command(state, cmd):
    """Apply one dot-command (without the dot) to state and return the text to show in the chat."""
    cmd = cmd.lower()
    if cmd in ("off", "hide"):  # without the mod there is no band to fold: .hide hides
        state["active"] = None
        return "game hidden"
    if cmd == "plain":
        state["plain"] = not state.get("plain")
        return ("plain text on: no pictures or animation · .plain again to undo" if state["plain"] else "plain text off") + (
            f"\n{board_of(state, state['active'])}" if state.get("active") else "")
    if cmd == "mute":
        state["mute"] = not state.get("mute")
        return "sound off, .mute turns it back on" if state["mute"] else "sound on"
    if cmd in GAMES:
        state["active"] = cmd
        if cmd not in state:
            state[cmd] = new_game(cmd, state)
        return f"{cmd} on · .? lists commands\n{board_of(state, cmd)}"
    name = state.get("active")
    if not name:
        return "pick a game: .wordle .blackjack .hangman"
    if cmd == "?":
        return help_text(name)
    if cmd == "!":
        return USED[name](state[name]) if name in USED else f"no .! in {name}"
    if cmd == "coach":
        if name != "blackjack":
            return "the coach is for .blackjack"
        state[name]["hinted"] = not state[name]["result"]  # the next play was told, so it isn't graded
        return f"{coach(state[name])}\n{board_of(state, name)}"
    if name == "blackjack" and cmd == "new" and not state[name]["result"] and not state[name].pop("confirm_new", False):
        state[name]["confirm_new"] = True
        return f"the {sum(h['bet'] for h in state[name]['hands'])} bet is lost · .new again to confirm\n{board_of(state, name)}"
    if name == "blackjack":
        state[name].pop("confirm_new", None)  # any other command cancels it
    if cmd == "new":
        reply = f"new {name}"
        if name != "blackjack" and not finish(state, name) and not state[name].get("counted"):
            record(state, name, False)
            reply += " · the last one counted as a loss"
        state[name] = new_game(name, state)
    else:
        reply = MOVE[name](state[name], cmd[1:])
        note = finish(state, name)
        if note:
            reply = note if reply == "ok" else f"{note} · {reply}"
    board = board_of(state, name)
    return board if reply == "ok" else f"{reply}\n{board}"


# --- response-time estimate ---

def bucket(chars):
    return 0 if chars < 100 else 1 if chars < 500 else 2


def estimate(chars):
    """Median seconds of recent turns with a similar prompt length, or None with no history."""
    # shortcut: prompt length is a weak predictor, add features if the estimates are useless
    try:
        with open(f"{DATA}/turns.jsonl") as f:
            turns = [json.loads(line) for line in f]
    except (OSError, ValueError):
        return None
    same = [t["duration"] for t in turns if bucket(t["chars"]) == bucket(chars)][-20:]
    recent = same or [t["duration"] for t in turns][-20:]
    return statistics.median(recent) if recent else None


def suggest(est):
    return ".blackjack" if est < 20 else ".hangman" if est < 90 else ".wordle"


def pending_path(sid):
    return f"{DATA}/pending/{sid}.json"


# --- entry points ---

@contextlib.contextmanager
def locked():
    """Hold the save while one command reads, changes and writes it, so two windows can't lose each other's moves."""
    os.makedirs(DATA, mode=0o700, exist_ok=True)
    with open(f"{DATA}/state.lock", "w") as f:
        if fcntl:
            fcntl.flock(f, fcntl.LOCK_EX)
        yield


def play(cmd, flash):
    """Apply one dot-command (without the dot) to the saved state and return the reply."""
    state = read_json(f"{DATA}/state.json") or {}
    reply = command(state, cmd)
    name = state.get("active")
    board = board_of(state, name) if name else ""
    # The chat does not show replies while Claude is busy, so the statusline
    # repeats whatever is not already on the board for a few seconds.
    extra = reply[: len(reply) - len(board)].strip() if board and reply.endswith(board) else reply
    state["flash"] = {"text": extra, "at": time.time()} if flash and extra else None
    write_json(f"{DATA}/state.json", state)
    return reply


def shake(board, sound):
    """The board nudged right and back twice, for a guess that did not count or a lost hand."""
    shifted = "\n".join(" " + row for row in board.splitlines())
    return [[shifted, 80, sound], [board, 80, None], [shifted, 80, None], [board, 80, None]]


def animate(before, after, cmd, reply):
    """What the mod plays: frames of [text, ms, sound] ending on the reply; no sounds when muted."""
    name, frames = after.get("active"), []
    old, new = before.get(name), after.get(name)
    if name == "hangman" and cmd.startswith("?") and old and len(new["tried"]) > len(old["tried"]):
        frames, sound = hangman_frames(new)
        frames = [[text, ms, sound if i == 0 else None] for i, (text, ms) in enumerate(frames)]
    elif name == "wordle" and cmd.startswith("?") and old and len(new["guesses"]) > len(old["guesses"]):
        frames = wordle_frames(new)
    elif name == "wordle" and reply.startswith("guess five"):
        frames = wordle_miss_frames(new, cmd[1:])
    elif name == "wordle" and reply.split("\n", 1)[0].endswith("not in the word list"):
        frames = wordle_miss_frames(new, cmd[1:], "not in the word list")
    elif name == "blackjack" and not new.get("confirm_new"):
        frames = blackjack_frames(old, new, cmd)
    if after.get("plain"):
        frames = []  # the reply alone: nothing for a screen reader to read twenty times
    if after.get("mute"):
        frames = [[text, ms, None] for text, ms, _ in frames]
    return {"frames": [*frames, [reply, 0, None]]}


def mod():
    """A dot-command from the Claude Code mod (argv[2]), the terminal's columns and rows after it; prints, as JSON,
    the frames its band plays, drawn to fit that terminal."""
    set_size(sys.argv[3:])
    match = COMMAND.match(sys.argv[2] if len(sys.argv) > 2 else "")
    if match:
        with locked():
            before = read_json(f"{DATA}/state.json") or {}
            reply = play(match.group(1), flash=False)  # the band shows the whole reply, nothing to flash
            after = read_json(f"{DATA}/state.json")
        print(json.dumps(animate(before, after, match.group(1).lower(), reply)))


def redraw():
    """The open game's board at rest for a terminal of argv[2] columns and argv[3] rows, after a resize; prints
    nothing with no game open. Changes nothing saved."""
    set_size(sys.argv[2:])
    state = read_json(f"{DATA}/state.json") or {}
    name = state.get("active")
    if name:
        print(board_of(state, name))


def estimate_cmd():
    """Seconds the turn for a prompt of argv[2] characters is likely to take; prints nothing with no history."""
    est = estimate(int(sys.argv[2]))
    if est:
        print(round(est))


def add_kept(state, seconds, today):
    """Add a turn the user spent playing to today's total, starting over on a new day; returns minutes."""
    kept = state.get("kept") or {}
    total = (kept.get("seconds", 0) if kept.get("date") == today else 0) + seconds
    state["kept"] = {"date": today, "seconds": total}
    return round(total / 60)


def kept_cmd():
    """The mod reports a turn of argv[2] seconds the user played through; prints today's minutes."""
    with locked():
        state = read_json(f"{DATA}/state.json") or {}
        minutes = add_kept(state, max(0.0, float(sys.argv[2])), time.strftime("%Y-%m-%d"))
        write_json(f"{DATA}/state.json", state)
    print(minutes)


def prompt_hook():
    data = json.load(sys.stdin)
    text, sid = data.get("prompt", "").strip(), data.get("session_id", "")
    match = COMMAND.match(text)
    if match:
        with locked():
            reply = play(match.group(1), flash=True)
            state = read_json(f"{DATA}/state.json") or {}
            if not state.get("told_nomod"):  # this hook only runs where the mod did not load
                state["told_nomod"] = True
                write_json(f"{DATA}/state.json", state)
                reply = "(no game band here: it needs Claude Code 2.1.300 or later; the status line shows the game)\n" + reply
        print(json.dumps({
            "decision": "block",
            # Claude Code draws block notices yellow; a colour reset per line undoes it for our text.
            "reason": "\n".join(PLAIN + line for line in reply.splitlines()),
            "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "suppressOriginalPrompt": True},
        }))
    elif SAFE_ID.match(sid):
        # A message sent mid-turn restarts the clock; rare enough to accept.
        # No stdout here: anything printed would be added to Claude's context.
        write_json(pending_path(sid), {"start": time.time(), "chars": len(text), "estimate": estimate(len(text))})


def stop_hook():
    sid = json.load(sys.stdin).get("session_id", "")
    if not SAFE_ID.match(sid):
        return
    turn = read_json(pending_path(sid))
    if not turn:
        return
    os.remove(pending_path(sid))
    with open(f"{DATA}/turns.jsonl", "a") as f:
        f.write(json.dumps({"chars": turn["chars"], "duration": round(time.time() - turn["start"], 1)}) + "\n")


def statusline():
    try:
        sid = json.load(sys.stdin).get("session_id", "")
    except ValueError:
        sid = ""
    parts = []
    turn = read_json(pending_path(sid)) if SAFE_ID.match(sid) else None
    est = turn and turn.get("estimate")
    if turn:
        elapsed = int(time.time() - turn["start"])
        # An interrupted turn never reports its end; hide a clock that is clearly dead.
        if elapsed < 1800:
            parts.append(f"{elapsed}s / ~{round(est)}s" if est else f"{elapsed}s")
    state = read_json(f"{DATA}/state.json") or {}
    name = state.get("active")
    if name:
        parts.append(RENDER[name](state[name]))
    elif est:
        parts.append(f"try {suggest(est)}")
    else:
        parts.append("games: .wordle .blackjack .hangman")
    print(" │ ".join(parts))
    flash = state.get("flash")
    if flash and time.time() - flash["at"] < 20:
        print(flash["text"])


def unhook(path=os.path.expanduser("~/.claude/settings.json")):
    """Take a hand-made install out of settings.json once the plugin is installed: the plugin-folder env entry, the
    prompt and stop hooks and the statusline that run interlude.py. Everything else stays; a backup is kept first."""
    with open(path) as f:
        settings = json.load(f)
    backup = f"{path}.bak-interlude-{time.strftime('%Y%m%d-%H%M%S')}"
    with open(backup, "w") as f:
        json.dump(settings, f, indent=2)
    env = settings.get("env", {})
    dirs = [d for d in env.get("CLAUDE_CODE_PLUGIN_DIRS", "").split(os.pathsep) if d and "interlude" not in d]
    if "CLAUDE_CODE_PLUGIN_DIRS" in env:
        if dirs:
            env["CLAUDE_CODE_PLUGIN_DIRS"] = os.pathsep.join(dirs)
        else:
            del env["CLAUDE_CODE_PLUGIN_DIRS"]
    for event, groups in list(settings.get("hooks", {}).items()):
        for group in groups:
            group["hooks"] = [h for h in group.get("hooks", []) if "interlude.py" not in h.get("command", "")]
        settings["hooks"][event] = [g for g in groups if g["hooks"]]
        if not settings["hooks"][event]:
            del settings["hooks"][event]
    if "interlude.py" in (settings.get("statusLine") or {}).get("command", ""):
        del settings["statusLine"]
    write_json(path, settings)
    print(f"interlude's hand-made setup removed; backup at {backup}")


if __name__ == "__main__":
    entry = {"prompt": prompt_hook, "stop": stop_hook, "statusline": statusline, "mod": mod,
             "estimate": estimate_cmd, "kept": kept_cmd, "redraw": redraw, "unhook": unhook}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if not entry:
        sys.exit("usage: interlude.py prompt | stop | statusline | mod <command> [columns rows] | redraw <columns> <rows> | estimate <chars> | kept <seconds> | unhook")
    entry()
