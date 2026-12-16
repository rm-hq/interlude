#!/usr/bin/env python3
"""Run with: python3 test_interlude.py"""
import contextlib
import io
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mod"))
import interlude as il  # noqa: E402

il.DATA = tempfile.mkdtemp()  # keep tests away from the real game state


def run(entry, payload):
    sys.stdin = io.StringIO(json.dumps(payload))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        entry()
    return out.getvalue()


# word list
assert all(w.isalpha() and w.islower() for w in il.words(1, 99))
assert len(il.words(5, 5)) > 100 and len(il.words(6, 10)) > 50

# wordle scoring, including repeated letters
assert il.wordle_score("crane", "crane") == "ggggg"
assert il.wordle_score("eerie", "crane") == "xxyxg"
assert il.wordle_score("allay", "label") == "yyyxx"

# blackjack hand values
assert il.hand_value(["A♠", "K♦"]) == 21
assert il.hand_value(["A♠", "A♦", "9♣"]) == 21
assert il.hand_value(["A♠", "9♦", "5♣"]) == 15
assert il.hand_value(["T♠", "K♦", "5♣"]) == 25


def hand(player, dealer, deck=(), chips=90):
    return {"chips": chips, "hands": [{"cards": list(player), "bet": 10}], "at": 0, "dealer": list(dealer),
            "deck": list(deck), "result": "", "won": 0, "log": []}


g = hand(["T♠", "9♦"], ["T♥", "7♣"])
assert il.blackjack_move(g, "s") == "ok" and g["result"] == "win" and g["chips"] == 110
g = hand(["T♠", "9♦"], ["T♥", "7♣"], ["5♣"])
il.blackjack_move(g, "h")
assert g["result"] == "bust" and g["chips"] == 90
g = hand(["A♠", "K♦"], ["9♥", "7♣"])
il.blackjack_settle(g)
assert g["result"] == "blackjack" and g["chips"] == 115
g = hand(["T♠", "8♦"], ["T♥", "6♣"], ["5♦"])
il.blackjack_move(g, "s")
assert g["result"] == "lose" and g["dealer"] == ["T♥", "6♣", "5♦"]
g = hand(["T♠", "9♦"], ["T♥", "9♣"])
il.blackjack_move(g, "s")
assert g["result"] == "push" and g["chips"] == 100
g = hand(["7♠", "7♦", "7♥"], ["A♥", "K♣"])
il.blackjack_settle(g)
assert g["result"] == "lose"  # a two-card 21 beats a three-card 21
assert il.blackjack_move(g, "h") == "hand over, .?d to deal"
il.blackjack_move(g, "d")
assert len(g["hands"][0]["cards"]) == 2 and len(g["deck"]) == 48 and g["log"] == []
g = {"chips": 5}
il.blackjack_deal(g)
assert g["chips"] in (90, 115, 100) and g["resets"] == 1  # broke resets to 100 before the bet, and it's counted
g["chips"] = 0
assert il.blackjack_move({**g, "result": "lose"}, "d") == "broke · chips reset to 100 · reset #2"

# surrender, double after a split, insurance
g = hand(["T♠", "6♦"], ["T♥", "7♣"])
assert il.blackjack_move(g, "r") == "ok" and g["result"] == "surrender" and g["chips"] == 95
assert il.blackjack_move(hand(["T♠", "2♦", "4♣"], ["T♥", "7♣"]), "r").startswith("surrender only")
g = hand(["8♠", "8♦"], ["6♥", "T♣"], ["9♥", "3♦", "2♣", "T♠"])
il.blackjack_move(g, "p")  # 8 T, then 8 2: the 10 may double
il.blackjack_move(g, "s")
assert g["at"] == 1 and il.can_double(g) and il.blackjack_move(g, "x") == "ok" and g["hands"][1]["bet"] == 20
g = hand(["T♠", "7♦"], ["A♥", "K♣"])
g["offer"] = True
assert il.blackjack_move(g, "i") == "the dealer has blackjack · insurance pays 15" and g["chips"] == 100  # 90 - 5 + 15
g = hand(["T♠", "7♦"], ["A♥", "6♣"], ["9♣"])
g["offer"] = True
assert il.blackjack_move(g, "i") == "no dealer blackjack · the 5 for insurance is lost" and g["chips"] == 85 and not g["result"]
assert il.blackjack_move(g, "i").startswith("insurance only")
g = hand(["T♠", "7♦"], ["A♥", "K♣"])
g["offer"] = True
assert il.blackjack_move(g, "h") == "the dealer has blackjack" and g["result"] == "lose" and len(g["hands"][0]["cards"]) == 2

# hangman
g = {"word": "planet", "tried": ""}
assert il.hangman_move(g, "pl") == "one letter, or the whole 6-letter word"
assert il.hangman_move(g, "planes") == "PLANES is not it · one life gone" and il.hangman_lives(g) == 5
assert il.hangman_move(g, "planes") == "already tried planes" and il.hangman_lives(g) == 5
g = {"word": "planet", "tried": "a"}
assert il.hangman_move(g, "planet") == "ok" and il.hangman_won(g) and g["tried"][-1] == "t"  # the whole word wins
g = {"word": "planet", "tried": ""}
for c in "planet":
    assert il.hangman_move(g, c) == "ok"
assert il.hangman_won(g) and il.hangman_move(g, "z") == il.OVER
g = {"word": "planet", "tried": ""}
il.hangman_move(g, "z")
assert il.hangman_move(g, "z") == "already tried z" and il.hangman_lives(g) == 5
for c in "qxwvu":
    il.hangman_move(g, c)
assert il.hangman_lives(g) == 0 and "it was planet" in il.hangman_render(g)
def plain_lines(lines):
    return [il.visible(line) for line in lines]


assert plain_lines(il.hangman_figure(0)[1:4]) == ["  │    ", "  │     ", "  │     "]
assert plain_lines(il.hangman_figure(6)[1:4]) == ["  │   O", "  │  /|\\", "  │  / \\"]
assert il.visible(il.hangman_figure(3)[2]) == "  │  /| "  # body parts arrive in order
board = il.hangman_inline({"word": "planet", "tried": "pz"}).splitlines()
assert plain_lines(board)[0] == "HANGMAN" and plain_lines(board)[-3:] == ["P _ _ _ _ _", "✗ Z", "5 lives · .?letter or word · score 0 · level 1, 15 for the next"]
assert il.WOOD.format("┌───┐") in board[1] and il.BODY.format("O") in il.hangman_figure(1)[1]  # wood and figure in colour
assert il.LETTER.format("P") in board[-3] and il.RED.format("✗ Z") == board[-2] and board[-1].startswith("\033[92m")
assert il.hangman_inline({"word": "planet", "tried": "zxqwv"}).splitlines()[-1].startswith("\033[91m")  # one life: red

# blackjack table
art = il.cards_art(["T♠", "A♥"], hidden={1})
assert art == [" ┌─────┐ ┌─────┐", " │10   │ │░░░░░│", " │  ♠  │ │░░░░░│", " │   10│ │░░░░░│", " └─────┘ └─────┘"]
assert il.RED.format("♥") in il.cards_art(["A♥"])[2]
g = hand(["T♠", "9♦"], ["T♥", "7♣"])
assert " " + il.DEALER.format("DEALER 10 + ?") in il.blackjack_inline(g).splitlines() and "░" in il.blackjack_inline(g)
assert " " + il.YOU.format("YOU 19") in il.blackjack_inline(g).splitlines()
il.blackjack_move(g, "s")
assert il.blackjack_inline(g).endswith("WIN · chips 110 · .?d deal · .coach") and "░" not in il.blackjack_inline(g)
g = hand(["T♠", "9♦"], ["T♥", "7♣"], ["5♣"])
il.blackjack_move(g, "h")
assert il.blackjack_inline(g).endswith(il.RED.format("BUST!") + " · chips 90 · .?d deal · .coach")
assert il.cards_art(["T♠", "A♥"], hidden={1}, motion=(3, 0))[1] == " │10   │    ││"  # a card on its way in

# which messages are taken from Claude
for taken in (".wordle", ".?crane", ".?h", ".NEW", ".off", ".?", ".!"):
    assert il.COMMAND.match(taken), taken
for passed in (".gitignore", ".gitignore is broken", "fix .env", ". wordle", ".", ".!!", ".?cr4ne", "wordle"):
    assert not il.COMMAND.match(passed), passed

# command flow: the same commands in every game
state = {}
assert il.command(state, "?h").startswith("pick a game") and il.command(state, "?").startswith("pick a game")
assert il.command(state, "wordle").startswith("wordle on") and "6 left" in il.command(state, "wordle")
state["wordle"]["answer"] = "crane"
assert il.command(state, "?abc").startswith("guess five letters")
assert il.command(state, "?xqzvk").startswith("XQZVK is not in the word list") and state["wordle"]["guesses"] == []
assert {"games", "tries", "plays"} <= il.guessable() and set(il.words(5, 5)) <= il.guessable()  # plurals and every answer
assert il.command(state, "?slate") == "WORDLE\n" + il.wordle_row("slate", "crane") + "\n5 left · .?guess"
assert il.wordle_row("slate", "crane").startswith(il.tile(il.TILE["x"], "s") + " ")  # letters sit on their tiles
assert il.command(state, "!") == "in the word: A E\nnot in it: L S T\nuntried: " + " ".join("BCDFGHIJKMNOPQRUVWXYZ")
assert state["wordle"]["guesses"] == ["slate"]  # .! and .? change nothing
assert il.command(state, "?slate").startswith("already guessed SLATE") and len(state["wordle"]["guesses"]) == 1
for word in ("plumb", "fight", "dowry", "bucks", "lingo"):
    il.command(state, "?" + word)
assert il.command(state, "?crane").startswith(il.OVER) and "answer CRANE" in il.wordle_render(state["wordle"])
assert state["stats"]["wordle"] == {"played": 1, "won": 0, "streak": 0, "best": 0, "score": 0}  # counted once
assert "won 0 of 1 · streak 0" in il.wordle_tail(state["wordle"])
assert il.command(state, "new") == "new wordle\n" + il.wordle_inline(state["wordle"]) and state["wordle"]["guesses"] == []
assert il.command(state, "new").startswith("new wordle · the last one counted as a loss") and state["stats"]["wordle"]["played"] == 2
assert len(state["recent"]["wordle"]) == 3 and len(set(state["recent"]["wordle"])) == 3  # no answer twice in a row
il.command(state, "?crane")
for name, move in (("wordle", ".?crane"), ("hangman", ".?e"), ("blackjack", ".?h .?s .?d .?p .?r .?i")):
    il.command(state, name)
    listing = il.command(state, "?").splitlines()
    assert listing[0] == f"{name.upper()} commands" and listing[1].startswith(move)
    coach = [".coach"] if name == "blackjack" else []
    used = [] if name == "blackjack" else [".!"]  # blackjack has no .!
    assert [row.split()[0] for row in listing[2:]] == [*coach, *used, ".?", ".new", ".off", ".hide", ".mute", ".plain", ".wordle"]
assert il.command(state, "coach").startswith("COACH") and il.COMMAND.match(".coach")
assert il.command(state, "!") == "no .! in blackjack"
state["hangman"] = {"word": "planet", "tried": "az"}
il.command(state, "hangman")
assert il.command(state, "!").startswith("in the word: A\nnot in it: Z\nuntried: B C D")
il.command(state, "hangman")
assert state["active"] == "hangman" and len(state["wordle"]["guesses"]) == 1  # switching keeps the other game
assert il.command(state, "off") == "game hidden" and state["active"] is None

# hangman score and levels
pools = [il.hangman_pool(score) for score in (0, 15, 35)]
assert all(max(map(il.difficulty, a)) <= min(map(il.difficulty, b)) for a, b in zip(pools, pools[1:]))
assert "jinx" in pools[2] and il.level(14) == 1 and il.level(15) == 2 and il.level(99) == 3
s2 = {"active": "hangman", "hangman": {"word": "planet", "tried": "plane", "stats": {}},
      "stats": {"hangman": {"played": 3, "won": 3, "streak": 3, "best": 3, "score": 14}}}
assert il.command(s2, "?t").startswith("LEVEL 2 · harder words from here") and s2["stats"]["hangman"]["score"] == 21
assert "score 21 · level 2, 35 for the next" in il.hangman_tail(s2["hangman"])
il.command(s2, "new")
assert s2["hangman"]["word"] in pools[1] and s2["hangman"]["stats"]["score"] == 21
assert il.command(s2, "new").startswith("new hangman · the last one counted as a loss") and s2["stats"]["hangman"]["score"] == 18

# clearer blackjack commands
g = hand(["5♠", "6♦"], ["T♥", "7♣"], ["9♣"])
assert il.blackjack_move(g, "d") == "ok" and g["hands"][0]["bet"] == 20 and g["result"]  # d doubles mid-hand
assert il.blackjack_move(g, "deal") == "ok" and len(g["hands"][0]["cards"]) == 2  # and deals once it is over
g = hand(["T♠", "2♦"], ["T♥", "7♣"], ["9♣"])
assert il.blackjack_move(g, "hit") == "ok" and il.hand_value(g["hands"][0]["cards"]) == 21
assert ".?d  double" in il.coach(hand(["5♠", "6♦"], ["6♥", "7♣"])) and ".?d double" in il.blackjack_inline(hand(["5♠", "6♦"], ["6♥", "7♣"]))
s4 = {"active": "blackjack", "blackjack": hand(["T♠", "6♦"], ["T♥", "7♣"])}
assert il.command(s4, "new").startswith("the 10 bet is lost · .new again to confirm") and s4["blackjack"]["hands"][0]["cards"] == ["T♠", "6♦"]
assert il.animate({"active": "blackjack", "blackjack": hand(["T♠", "6♦"], ["T♥", "7♣"])}, s4, "new", "x")["frames"] == [["x", 0, None]]
assert il.command(s4, "new").startswith("new blackjack") and "confirm_new" not in s4["blackjack"]

# .plain: one line of text, no animation
s5 = {"active": "wordle", "wordle": {"answer": "crane", "guesses": []}}
assert il.command(s5, "plain").startswith("plain text on")
assert il.command(s5, "?slate").splitlines()[1] == "SLATE: S no, L no, A right, T no, E right"
assert il.animate({"active": "wordle", "wordle": {"answer": "crane", "guesses": []}}, s5, "?slate", "r")["frames"] == [["r", 0, None]]
assert il.COMMAND.match(".plain") and il.command(s5, "plain").startswith("plain text off")

# two windows at once: the lock keeps every write
import subprocess
home = tempfile.mkdtemp()
script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mod", "interlude.py")
procs = [subprocess.Popen([sys.executable, script, "kept", "1"], env={**os.environ, "HOME": home}, stdout=subprocess.DEVNULL) for _ in range(12)]
for proc in procs:
    proc.wait()
with open(os.path.join(home, ".claude", "interlude", "state.json")) as f:
    assert json.load(f)["kept"]["seconds"] == 12

# estimate
assert il.estimate(50) is None
with open(f"{il.DATA}/turns.jsonl", "w") as f:
    for chars, duration in ((50, 10), (60, 20), (70, 30), (300, 100)):
        f.write(json.dumps({"chars": chars, "duration": duration}) + "\n")
assert il.estimate(10) == 20 and il.estimate(400) == 100
assert il.estimate(900) == 25  # empty bucket falls back to all turns
assert (il.suggest(5), il.suggest(40), il.suggest(200)) == (".blackjack", ".hangman", ".wordle")

# hooks and statusline end to end
assert run(il.prompt_hook, {"session_id": "s1", "prompt": "fix the bug"}) == ""  # nothing leaks into context
assert il.read_json(il.pending_path("s1"))["estimate"] == 20
assert "try .hangman" in run(il.statusline, {"session_id": "s1"})
assert not os.path.exists(f"{il.DATA}/state.json")
reply = json.loads(run(il.prompt_hook, {"session_id": "s1", "prompt": ".blackjack"}))
assert reply["reason"].startswith(il.PLAIN + "(no game band here")  # said once, where the mod did not load
reply = json.loads(run(il.prompt_hook, {"session_id": "s1", "prompt": ".blackjack"}))
assert reply["decision"] == "block" and reply["reason"].startswith(il.PLAIN + "blackjack on")
assert f"\n{il.PLAIN}═══════ BLACKJACK" in reply["reason"]  # every line starts with a colour reset
assert il.wordle_inline({"answer": "crane", "guesses": ["eerie"]}).splitlines()[1].split(" ", 2)[:2] == ["\033[97;100m", "E"]
assert il.tile(il.TILE["y"], "r") in il.wordle_inline({"answer": "crane", "guesses": ["eerie"]})
assert json.loads(run(il.prompt_hook, {"session_id": "s1", "prompt": ".off"}))["reason"] == il.PLAIN + "game hidden"
run(il.prompt_hook, {"session_id": "s1", "prompt": ".blackjack"})
assert il.read_json(il.pending_path("s1"))["chars"] == 11  # a game command does not restart the clock
assert "BLACKJACK you" in run(il.statusline, {"session_id": "s1"})
run(il.prompt_hook, {"session_id": "../x", "prompt": "hello"})
assert os.listdir(f"{il.DATA}/pending") == ["s1.json"]  # unsafe session id is ignored
run(il.stop_hook, {"session_id": "s1"})
assert not os.path.exists(il.pending_path("s1"))
with open(f"{il.DATA}/turns.jsonl") as f:
    assert json.loads(f.readlines()[-1])["chars"] == 11
for name in il.GAMES:
    run(il.prompt_hook, {"session_id": "s1", "prompt": f".{name}"})
    assert name.upper() in run(il.statusline, {"session_id": "s1"})
run(il.prompt_hook, {"session_id": "s1", "prompt": ".?e"})
assert il.read_json(f"{il.DATA}/state.json")["flash"] is None  # a plain move has nothing extra to flash
run(il.prompt_hook, {"session_id": "s1", "prompt": ".!"})
assert "untried:" in run(il.statusline, {"session_id": "s1"})  # replies also flash under the board
saved = il.read_json(f"{il.DATA}/state.json")
saved["flash"]["at"] -= 60
il.write_json(f"{il.DATA}/state.json", saved)
assert run(il.statusline, {"session_id": "none"}).count("\n") == 1  # and the flash expires

# the mod entry point prints the reply and leaves nothing to flash
sys.argv = ["interlude.py", "mod", ".!"]
assert "untried:" in run(il.mod, {})
assert il.read_json(f"{il.DATA}/state.json")["flash"] is None
sys.argv = ["interlude.py", "mod", "fix the bug"]
assert run(il.mod, {}) == ""

# hangman animations: a hit glows in, a miss shakes, a win shimmers, a loss reveals the word
g = {"word": "banana", "tried": "zn"}
frames, sound = il.hangman_frames(g)
assert sound == "hit" and len(frames) == 2  # one frame per copy of N
assert frames[0][0].count(il.GLOW.format("N")) == 1 and frames[1][0].count(il.GLOW.format("N")) == 2
frames, sound = il.hangman_frames({"word": "banana", "tried": "nz"})
assert sound == "miss" and len(frames) == 7 and il.RED.format("O") in frames[0][0]  # the head draws in (one cell here)
assert frames[1][0].startswith(" ") and "O" not in frames[2][0]  # then blinks while the board shakes
frames, _ = il.hangman_frames({"word": "banana", "tried": "nzx"})
assert len(frames) == 7 and il.RED.format("|") in frames[0][0]  # the body draws in
frames, sound = il.hangman_frames({"word": "banana", "tried": "nab"})
assert sound == "win" and any("✦ solved ✦" in f[0] for f in frames)
frames, sound = il.hangman_frames({"word": "banana", "tried": "acdefgh"})
assert sound == "lose" and il.RED.format("N") in frames[-1][0]
assert il.RED.format("B") in il.hangman_inline({"word": "banana", "tried": "acdefgh"})  # stays red at rest

# the mod gets frames ending on the reply, and no sound once muted
il.write_json(f"{il.DATA}/state.json", {"active": "hangman", "hangman": {"word": "banana", "tried": ""}})
sys.argv = ["interlude.py", "mod", ".?n"]
out = json.loads(run(il.mod, {}))
assert out["frames"][0][2] == "hit" and len(out["frames"]) == 3 and il.visible(out["frames"][-1][0]).startswith("HANGMAN")
sys.argv = ["interlude.py", "mod", ".?n"]
assert len(json.loads(run(il.mod, {}))["frames"]) == 1  # already tried: nothing to animate
sys.argv = ["interlude.py", "mod", ".mute"]
assert "sound off" in run(il.mod, {})
sys.argv = ["interlude.py", "mod", ".?z"]
out = json.loads(run(il.mod, {}))
assert not any(f[2] for f in out["frames"]) and len(out["frames"]) == 8

# wordle: a guess is typed in, then the tiles turn one by one
w = {"answer": "crane", "guesses": ["slate"]}
frames = il.wordle_frames(w)
assert [f[2] for f in frames] == ["type"] * 5 + [None, "flip"] * 5
assert il.tile(il.BLANK, "s") in frames[0][0] and "SLATE" not in frames[0][0] and il.tile(il.BLANK) in frames[0][0]
assert il.tile(il.TILE["x"], "─") in frames[5][0]  # the first tile mid-turn
# a solved row hops tile by tile, shimmers, and SOLVED! is typed out
frames = il.wordle_frames({"answer": "crane", "guesses": ["slate", "crane"]})
hop = [f for f in frames if f[0].count("\n") == 4]  # the hopping row takes two lines
assert len(hop) == 5 and hop[0][2] == "win" and hop[0][0].splitlines()[2].startswith(il.tile(il.TILE["g"], "c") + "    ")
assert il.GOOD.format("SOLVED!") + "▌" in frames[-1][0] and frames[-1][2] is None
assert all(row in frames[-1][0] for row in il.big("SOLVED!", lambda i: "1;92"))  # the banner, big and green
assert il.big("SOLVED!", lambda i: "1;92")[0] in il.wordle_inline({"answer": "crane", "guesses": ["crane"]})  # stays at rest

# block letters: two rows, a space between letters
assert [il.re.sub(r"\033\[[\d;]*m", "", row) for row in il.big("BUST!")] == [" █▄▄ █ █ █▀ ▀█▀ █", " █▄█ █▄█ ▄█  █  ▄"]
assert all(c in il.BIG for word in ("BUST!", "LOSE", "WIN", "BLACKJACK", "SOLVED!") for c in word)
# a sixth miss greys the board, shakes it, types the answer in red and flashes it
frames = il.wordle_frames({"answer": "crane", "guesses": ["slate"] * 6})
sounds = [f[2] for f in frames if f[2]]
assert sounds[-7:] == ["miss", "type", "type", "type", "type", "type", "lose"]
assert il.tile(il.TILE["g"], "a") not in frames[-1][0] and il.typed("crane", il.HOT) in frames[-1][0]
assert il.typed("crane", il.HOT) in il.wordle_inline({"answer": "crane", "guesses": ["slate"] * 6})  # stays at rest
# a guess that is not five letters is typed, crossed out in red, and shaken off
il.write_json(f"{il.DATA}/state.json", {"active": "wordle", "wordle": {"answer": "crane", "guesses": []}})
sys.argv = ["interlude.py", "mod", ".?abc"]
frames = json.loads(run(il.mod, {}))["frames"]
assert [f[2] for f in frames[:4]] == ["type", "type", "type", "miss"] and il.tile(il.HOT, "✗") in frames[3][0]
assert frames[-1][0].startswith("guess five letters")
sys.argv = ["interlude.py", "mod", ".?xqzvk"]
frames = json.loads(run(il.mod, {}))["frames"]
assert [f[2] for f in frames[:6]] == ["type"] * 5 + ["miss"] and il.RED.format("✗ not in the word list") in frames[5][0]
assert il.read_json(f"{il.DATA}/state.json")["wordle"]["guesses"] == []  # a non-word costs no try

# blackjack: dealt card by card, a hit turns over, standing plays the dealer out and counts the chips
b = {"chips": 90, "player": ["9♠", "7♥"], "dealer": ["T♣", "6♦"], "deck": ["5♠", "K♥", "2♣"], "result": ""}
old = json.loads(json.dumps(b))
il.blackjack_move(b, "s")  # dealer draws 2 to 18, beats 16
frames = il.blackjack_frames(old, b, "?s")
assert [f[2] for f in frames if f[2]] == ["flip", "card", "type", "type", "type", "type", "lose"] and b["result"] == "lose"
assert any(il.RED.format("LO") + "▌" in f[0] for f in frames)  # the result is typed out
assert any(il.ALARM.format("LOSE") in f[0] for f in frames) and any("\033[91m═" in f[0] for f in frames)  # flashes red
assert any("DEALER 12" in f[0] for f in frames)  # the dealer's total counts up from 10 to 16
flip = next(i for i, f in enumerate(frames) if f[2] == "flip")
assert 900 <= sum(f[1] for f in frames[:flip + 1]) <= 2000  # the hole card takes 1-2 s to turn
b = {"chips": 90, "player": ["9♠", "7♥"], "dealer": ["T♣", "7♦"], "deck": ["4♠"], "result": ""}
old = json.loads(json.dumps(b))
il.blackjack_move(b, "h")  # 20 against the dealer's 17
frames = il.blackjack_frames(old, b, "?h")
assert any("░░░░░" in f[0] and "YOU 16" in f[0] for f in frames) and "YOU 20" in frames[-1][0]  # lands face down, turns
il.blackjack_move(b, "s")
frames = il.blackjack_frames({**old, "player": b["hands"][0]["cards"]}, b, "?s")
assert b["result"] == "win" and "chips 110" in frames[-1][0] and any(f[2] == "chips" for f in frames)
assert any("\033[92m═" in f[0] for f in frames)  # a win pulses green
assert il.blackjack_frames(b, b, "?h") == []
deal = il.blackjack_frames(None, hand(["9♠", "7♥"], ["T♣", "7♦"]), "blackjack")
slide = deal[-len(il.SLIDE):]
assert 2000 <= sum(f[1] for f in deal) <= 3000 and 1000 <= sum(f[1] for f in slide) <= 2000
assert all("10 + ?" in f[0] and "7" not in f[0].splitlines()[3] for f in slide)  # the hole card never shows its face
g = hand(["T♠", "9♦"], ["T♥", "7♣"], ["5♣"])
old = json.loads(json.dumps(g))
il.blackjack_move(g, "h")
frames = il.blackjack_frames(old, g, "?h")
assert [f[2] for f in frames].count("type") == 5 and any(il.ALARM.format("BUST!") in f[0] for f in frames)

# double, split, the dealer's peek
g = hand(["5♠", "6♦"], ["T♥", "7♣"], ["9♣"])
assert il.blackjack_move(g, "x") == "ok" and g["result"] == "win" and g["chips"] == 120  # 20 bet, 40 back
assert il.blackjack_move(hand(["5♠", "6♦", "2♣"], ["T♥", "7♣"]), "x").startswith("double only")
g = hand(["8♠", "8♦"], ["T♥", "7♣"], ["T♣", "3♠", "T♦"])  # cards are drawn from the end
assert il.blackjack_move(g, "p") == "ok" and g["chips"] == 80 and [h["cards"] for h in g["hands"]] == [["8♠", "T♦"], ["8♦", "3♠"]]
assert g["at"] == 0 and any("◂" in row and "hand 1" in row for row in il.blackjack_inline(g).splitlines())
old = json.loads(json.dumps(g))
il.blackjack_move(g, "s")
assert g["at"] == 1 and not g["result"] and il.blackjack_frames(old, g, "?s") == []
il.blackjack_move(g, "h")  # 8 3 T makes 21 and ends the second hand
assert g["result"] == "win / win" and g["chips"] == 120 and g["won"] == 40
assert [row for row in il.blackjack_inline(g).splitlines() if "hand 2" in row][0].endswith("· WIN")
assert il.blackjack_move(hand(["8♠", "9♦"], ["T♥", "7♣"]), "p").startswith("split only")
g = hand(["A♠", "A♦"], ["T♥", "7♣"], ["2♦", "9♣"])
old = json.loads(json.dumps(g))
il.blackjack_move(g, "p")  # split aces take one card each, then the hand settles
assert g["result"] == "win / lose" and g["chips"] == 100
assert il.blackjack_frames(old, g, "?p")[0][2] == "card"
g = {"chips": 50}
il.random.seed(3)
for _ in range(300):  # a dealer natural ends the hand before any move
    il.blackjack_deal(g)
    assert g["result"] or il.hand_value(g["dealer"]) != 21 or g.get("offer")  # under an ace: after insurance

# a table saved before splits still loads
saved = {"chips": 90, "player": ["T♠", "6♦"], "dealer": ["T♥", "7♣"], "deck": ["5♣"], "result": ""}
assert "YOU 16" in il.blackjack_inline(saved) and saved["hands"] == [{"cards": ["T♠", "6♦"], "bet": 10, "result": ""}]
done = {"chips": 110, "player": ["T♠", "9♦"], "dealer": ["T♥", "7♣"], "deck": [], "result": "win"}
assert "WIN · chips 110" in il.blackjack_inline(done)  # a finished hand too
assert "you T♠ 6♦" not in il.blackjack_render(saved) and "you 10♠ 6♦ =16" in il.blackjack_render(saved)


# the chart, spot-checked against the Wizard of Odds image, as this table's rules allow it
def best(cards, up, chips=90):
    return il.chart_play(hand(cards, [up, "2♣"], chips=chips))


assert best(["T♠", "6♦"], "K♥") == "r" and best(["T♠", "6♦"], "6♥") == "s" and best(["T♠", "2♦", "4♣"], "K♥") == "h"  # Rh
assert best(["T♠", "6♦", "A♣"], "6♥") == "s" and best(["5♠", "6♦"], "A♥") == "x" and best(["5♠", "6♦", "A♣"], "A♥") == "h"
assert best(["A♠", "7♦"], "3♥") == "x" and best(["A♠", "5♦", "2♣"], "3♥") == "s" and best(["A♠", "7♦"], "9♥") == "h"  # Ds
assert best(["4♠", "4♦"], "5♥") == "p" and best(["2♠", "2♦"], "2♥") == "p"  # Pd and Ph: doubling after a split is allowed
assert best(["9♠", "9♦"], "7♥") == "s" and best(["9♠", "9♦"], "8♥") == "p" and best(["7♠", "7♦"], "T♥") == "r"
assert best(["T♠", "K♦"], "6♥") == "s" and best(["8♠", "8♦"], "T♥", chips=0) == "r"  # tens and short chips read as totals
assert il.situation(hand(["8♠", "8♦"], ["T♥", "2♣"])) == "8s vs 10" and il.situation(hand(["A♠", "7♦"], ["3♥", "2♣"])) == "soft 18 vs 3"

# .coach grades each play this hand, or says what the chart wants next
g = hand(["T♠", "6♦"], ["T♥", "7♣"], ["5♣"])
il.blackjack_move(g, "s")
assert g["log"][0][:3] == ["hard 16 vs 10", "s", "r"] and g["result"] == "lose"
rows = il.coach(g).splitlines()
assert rows[0] == "COACH · 0 of 1 by the book · next: .?d"  # the score and the next step come first
assert rows[1] == il.RED.format("✗") + " hard 16 vs 10 · you stood · chart: surrender"
assert rows[2].startswith("  " + il.WHY.format("Your 16 against a 10 loses more often")[:-len(il.PLAIN)])  # 16 vs 10 is Rh
assert "only on your first two cards" in il.coach(hand(["T♠", "2♦", "4♣"], ["T♥", "7♣"]))  # too late to surrender
s3 = {"active": "blackjack", "blackjack": hand(["T♠", "9♦"], ["T♥", "7♣"], ["5♣"])}
il.command(s3, "coach")
il.command(s3, "?s")  # told, so not graded
assert il.coach(s3["blackjack"]).splitlines()[0] == "COACH · 0 of 0 by the book · 1 hinted, not counted · next: .?d"
assert il.coach(s3["blackjack"]).splitlines()[1].endswith("you stood · hinted") and "hinted" not in s3["blackjack"]
g = hand(["T♠", "7♦"], ["A♥", "6♣"])
g["offer"] = True
assert "no insurance" in il.coach(g) and ".?i insure" in il.blackjack_inline(g)
rows = il.coach(hand(["T♠", "2♦"], ["5♥", "7♣"])).splitlines()
assert rows[0] == "COACH " + il.GOOD.format("▶ .?s  stand") + " · hard 12 vs 5" and "weak dealer card" in rows[1]
assert "Only a 10-value card busts" in il.coach(hand(["T♠", "2♦"], ["2♥", "7♣"]))
assert "Two 8s make 16" in il.coach(hand(["8♠", "8♦"], ["T♥", "7♣"]))
assert "strong total" in il.coach(hand(["5♠", "6♦"], ["A♥", "7♣"])) and "No single card" in il.coach(hand(["5♠", "3♦"], ["A♥", "7♣"]))
old_log = hand(["T♠", "9♦"], ["T♥", "7♣"])
old_log.update(result="win", log=[["hard 19 vs 10", "h", "s"]])  # saved before reasons were kept
assert il.coach(old_log).splitlines()[1].endswith("chart: stand")

# every game scales to 33% of the terminal's height and fits its width
seen = {}
for cols, rows in ((40, 16), (80, 24), (120, 40), (200, 60), (360, 96)):
    il.set_size([cols, rows])
    seen[cols] = {game: il.scale(game) for game in il.SAMPLE}
    for game, k in seen[cols].items():
        for board in il.SAMPLE[game]():
            lines = board.splitlines()
            assert max(len(il.visible(line)) for line in lines[:-1]) <= cols - 2 or k == 0, (cols, game)
            assert len(lines) <= rows * il.BUDGET or k == 0, (cols, game, len(lines))
assert seen[40]["blackjack"] == 0 and seen[360]["blackjack"] >= 4 and seen[360]["wordle"] >= 2 and seen[360]["hangman"] >= 2
assert all(seen[a][g] <= seen[b][g] for a, b in ((40, 80), (80, 120), (120, 200), (200, 360)) for g in il.SAMPLE)
il.set_size([40, 16])
assert il.cards_art(["T♠", "A♥"], hidden={1}) == [" [10♠] [░░]"]  # one-line cards in a small window
assert il.visible(il.blackjack_inline(hand(["T♠", "6♦"], ["T♥", "7♣"])).splitlines()[1]) == " DEALER 10 + ?  [10♥] [░░]"
il.set_size([360, 96])
big_card = il.cards_art(["T♠"])
assert len(big_card) == 2 * il.scale("blackjack") + 3 and len(big_card[0]) == 4 * il.scale("blackjack") + 6
assert "10" not in "".join(big_card) and "█" not in "".join(big_card) and "╭" not in "".join(big_card)  # a dotted rank
assert all(len(set(map(len, il.dotted_rank(r, 5)))) == 1 for r in ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"))
assert any(0x2800 < ord(c) <= 0x28FF for c in "".join(big_card)) and "♠" not in "".join(big_card)  # the suit in braille dots
assert "\033[91m" in "".join(il.cards_art(["A♥"])) and "\033[91m" not in "".join(il.cards_art(["A♠"]))  # red suits draw red
assert all(len(set(map(len, il.dotted(s, 6, 5)))) == 1 and any(r.strip() for r in il.dotted(s, 6, 5)) for s in "♠♥♦♣")
assert all(len(set(map(len, il.strokes(ch, g)))) == 1 and len(il.strokes(ch, g)) == 2 * g + 1 for ch in il.RANK for g in (1, 3))
assert "█" not in il.tile(il.TILE["g"], "a") and "A" in il.tile(il.TILE["g"], "a")  # letters are text, not blocks
assert len(il.tile(il.TILE["g"], "a").split("\n")) == 2 * il.scale("wordle") - 1
assert "\n" not in il.hangman_cells({"word": "planet", "tried": "p"})  # the word is one line of text
assert il.result_banner("bust") == [] and il.result_banner("lose") == [] and len(il.result_banner("win")) > 2  # block letters only celebrate
assert len(il.big("BUST!")) > 2 and il.wordle_frames({"answer": "crane", "guesses": ["slate", "crane"]})  # banners grow; frames still draw
assert il.figure_size() == 2 and len(il.hangman_figure(6)) == 14 and "╭───╮" in il.visible(il.hangman_figure(6)[2])
assert il.figure_strokes(2) == [(5, 11), (6, 10), (7, 9)]  # the left arm draws out from the shoulder
assert il.BODY.format("│") in il.hangman_figure(2)[5] and il.WOOD.format("│") in il.hangman_figure(2)[5]  # body and post differ
for art, mask in il.FIGURES:  # each drawing and its part map line up cell for cell
    assert [len(a) for a in art] == [len(m) for m in mask]
    assert all((a == " ") == (m == " ") or m == "0" for line, mline in zip(art, mask) for a, m in zip(line, mline))
il.write_json(f"{il.DATA}/state.json", {"active": "blackjack", "blackjack": hand(["T♠", "6♦"], ["T♥", "7♣"])})
sys.argv = ["interlude.py", "redraw", "360", "96"]
tall = run(il.redraw, {})
assert len(tall.splitlines()) <= 96 * il.BUDGET and len(tall.splitlines()) > 20  # a resize redraws the board to fit
sys.argv = ["interlude.py", "mod", ".!", "80", "24"]
assert "no .! in blackjack" in run(il.mod, {})
il.SIZE = None  # back to the default size for the rest
il.SCALES.clear()

# real boards and every frame of their animations stay inside 33% and the width, small windows to large
def all_frames():
    bust = hand(["T♠", "6♦"], ["T♥", "7♣"], ["5♣"])
    before = json.loads(json.dumps(bust))
    il.blackjack_move(bust, "h")
    split = hand(["8♠", "8♦"], ["T♥", "7♣"], ["T♣", "3♠", "T♦"])
    unsplit = json.loads(json.dumps(split))
    il.blackjack_move(split, "p")
    yield from il.blackjack_frames(before, bust, "?h")
    yield from il.blackjack_frames(unsplit, split, "?p") + [[il.blackjack_inline(split), 0, None]]
    yield from il.blackjack_frames(None, hand(["9♠", "7♥"], ["T♣", "7♦"]), "blackjack")
    for guesses in (["slate"] * 5 + ["crane"], ["slate"] * 6):
        yield from il.wordle_frames({"answer": "crane", "guesses": guesses})
    yield from il.wordle_miss_frames({"answer": "crane", "guesses": ["slate"] * 5}, "xqzvk")
    for tried in ("qxwvuz", "pqxw", "planetaryq"):
        yield from il.hangman_frames({"word": "planetary", "tried": tried})[0]


for cols, rows in ((40, 16), (80, 24), (120, 40), (200, 60), (360, 96)):
    il.set_size([cols, rows])
    for frame in all_frames():
        lines = frame[0].splitlines()
        # scale 0 is the floor: its split hand is 6 rows, more than 33% of a 16-row window
        assert len(lines) <= max(rows * il.BUDGET, 6), (cols, rows, len(lines), il.visible(frame[0]))
        assert max(len(il.visible(line)) for line in lines[:-1]) <= cols, (cols, rows)
il.set_size([360, 96])
split = hand(["8♠", "8♦"], ["T♥", "7♣"], ["T♣", "3♠", "T♦"])
il.blackjack_move(split, "p")
assert any("hand 1" in row and "hand 2" in row for row in il.blackjack_inline(split).splitlines())  # side by side
il.set_size([40, 16])
assert il.big("BUST!") == [] and il.figure_size() == 3 and [il.visible(line) for line in il.hangman_figure(6)] == [" O", "/|\\", "/ \\"]
assert len(il.wordle_inline({"answer": "crane", "guesses": ["slate"] * 4}).splitlines()) == 4  # two guesses a line
il.SIZE = None
il.SCALES.clear()

# time kept in the session adds up through the day and starts over the next
s = {}
assert il.add_kept(s, 90, "2026-12-01") == 2
assert il.add_kept(s, 90, "2026-12-01") == 3 and s["kept"]["seconds"] == 180
assert il.add_kept(s, 30, "2026-12-02") == 0 and s["kept"] == {"date": "2026-12-02", "seconds": 30}
sys.argv = ["interlude.py", "kept", "120"]
assert run(il.kept_cmd, {}).strip() == "2"
assert il.read_json(f"{il.DATA}/state.json")["active"]  # saving the total keeps the games
sys.argv = ["interlude.py", "estimate", "11"]
assert run(il.estimate_cmd, {}).strip().isdigit()  # the stop hook above logged one turn

print("all tests passed")

# unhook takes out only interlude's own entries
fake = os.path.join(il.DATA, "settings.json")
il.write_json(fake, {"env": {"CLAUDE_CODE_PLUGIN_DIRS": "/x/interlude/mod", "KEEP": "1"}, "statusLine": {"command": "python3 /x/interlude.py statusline"},
                    "hooks": {"Stop": [{"hooks": [{"command": "python3 /x/interlude.py stop"}]}], "PreToolUse": [{"matcher": "Bash", "hooks": [{"command": "rtk hook claude"}]}]}})
with contextlib.redirect_stdout(io.StringIO()):
    il.unhook(fake)
assert il.read_json(fake) == {"env": {"KEEP": "1"}, "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"command": "rtk hook claude"}]}]}}

# .hide folds the band away (in the mod); without the mod it hides like .off
s6 = {"active": "wordle", "wordle": {"answer": "crane", "guesses": []}}
assert il.COMMAND.match(".hide") and il.command(s6, "hide") == "game hidden" and s6["active"] is None
