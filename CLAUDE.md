# Interlude

Turn-based games (Wordle, Blackjack, Hangman) played inside Claude Code with dot-commands,
so the user has something to do while Claude works. Stdlib Python only, macOS, Apple Terminal,
Claude Code 2.1.308, python at `/opt/homebrew/bin/python3`.

## Files

| Path | What |
|---|---|
| `interlude.py` | All game logic. Subcommands: `prompt` (UserPromptSubmit hook), `stop` (Stop hook), `statusline`, and for the mod: `mod <command>`, `estimate <chars>` (median seconds, or nothing), `kept <seconds>` (adds to today's total, prints minutes) |
| `mod/` | The Claude Code mod: `hooks/register.tsx`, `types/index.d.ts` (state contract), `.claude-plugin/plugin.json` |
| `words.txt` | 5-letter words feed Wordle, 6–10-letter words feed Hangman |
| `guesses.txt` | Every 5-letter word of ENABLE (public domain word-game list, 8,636 words): a Wordle guess must be in it or `words.txt`; a non-word costs no try |
| `test_interlude.py` | Plain asserts, run `python3 test_interlude.py` → `all tests passed` |
| `~/.claude/interlude/` (0700) | `state.json` (active game, per-game state, `flash`, `kept: {date, seconds}`), `turns.jsonl` (turn durations), `pending/<session>.json` |

## Commands (same in every game)

`.wordle` `.blackjack` `.hangman` pick a game (each saved) · `.?<move>` plays (`.?crane`, `.?e`, `.?h` `.?s` `.?x` double `.?p` split `.?d`) ·
`.coach` (blackjack) grades this hand's plays against the chart, or says the chart's next move ·
`.!` letters used / cards left · `.?` lists commands · `.new` restarts · `.off` hides.
Only exact matches of `COMMAND` in `interlude.py` are taken; anything else goes to Claude.

## How it is wired now

`~/.claude/settings.json` has `statusLine` (`interlude.py statusline`, `refreshInterval: 1`),
`hooks.UserPromptSubmit` (`interlude.py prompt`) and `hooks.Stop` (`interlude.py stop`).
The existing `PreToolUse` → `rtk hook claude` entry must stay.
Rollback: `cp ~/.claude/interlude/settings.json.bak-20261113-142844 ~/.claude/settings.json`

The prompt hook answers a dot-command with `{"decision":"block","reason":<board>,
"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","suppressOriginalPrompt":true}}`.
Each line of the reason starts with `\033[0m` so the board is not yellow.

## The mod (built 2026-11-15, installed everywhere 2026-12-01)

Lives in `mod/` here. `~/.claude/settings.json` → `env.CLAUDE_CODE_PLUGIN_DIRS` names that folder, so every
session started after 2026-12-01 loads it, and saving a file reloads it. Edit it with the `plugin-authoring`
skill loaded; check with `claude plugin validate mod` (the README/LICENSE complaints are for the plugin
directory only). Functions that take `$` must be top-level, or validate refuses them.
Undo the install: `cp ~/.claude/interlude/settings.json.bak-20261201-211930 ~/.claude/settings.json`.
The old probe copy in `~/.claude/dev-mods/ab50e6a0-…/interlude/` was moved to `~/.Trash/interlude-devmod-stale-20261213/` on 2026-12-13.
Without the mod (any other session) a move still plays mid-turn via the settings hook, but only the
statusline shows it and the command text stays in the box: that was the "can't play while waiting" bug.

`~/.local/bin/claude` is an old 2.1.141 with no mod API; tmux's PATH finds it first, so test with
`/opt/homebrew/bin/claude` (2.1.308).

- **Focus bar:** the band's top row. `turn.start` (main loop only) records the start and asks
  `interlude.py estimate`; a 1 s `$.clock.every` redraws it, so it moves during tool calls:
  `Claude working ▓▓▓▓▓░░░░░ 14s / ~29s · 1 min kept in session today`, plus `play while you wait: …` when
  no game is open. `turn.complete` shows `✓ Claude replied, back to it` (green, only with a board) and,
  if a move was played that turn, adds the turn time to today's total via `interlude.py kept`.

- **Space sends a move:** a `prompt.edit` hook sees a box holding only `<command>` + space, empties
  the box and plays it. Nothing is submitted, so nothing is printed in the chat.
- **Enter still works:** a `prompt.submit` hook drops the command, but Claude Code prints
  "Prompt dropped by a hook:" in yellow (colour 220). No mod API hides it; that is why Space exists.
  A `prompt.change` hook then empties the box, which the engine refills after a drop.
- **Board:** the mod runs `interlude.py mod <command>` (`$.process.run`) and draws the printed reply
  in the band above the prompt (`ui.render` on `AbovePrompt`), red suits included. It redraws while
  Claude is streaming. Only one mod's band shows, so the ponytail row is hidden until `.off`.
- **Settings hook stays:** the mod sits above the `UserPromptSubmit` hook and takes dot-commands first.
  The hook is still the fallback in sessions without the mod and still starts the turn timer.

- **Animations (all games, 2026-12-02):** `interlude.py mod` prints JSON `{"frames": [[text, ms, sound|null], …]}`,
  the last frame being the board at rest; `animate` picks the game's frames and drops sounds when muted.
  `wordle_frames`: tiles turn one by one (`flip`), a win shimmers, a loss spells the answer in red; a guess
  that is not five letters shakes (`shake`). `blackjack_frames`: cards dealt one by one (`card`), a hit lands
  face down then turns, standing flips the hole card and the dealer draws card by card, then chips count up
  (`chips`; `win` for a natural) with the rails pulsing green, or the table shakes and flashes red (`lose`); `tint` colours them. `hangman_frames`: a hit glows green left to right, a miss
  blinks the new body part red and shakes the board, a win shimmers, a loss reveals the word in red. The mod
  shows each frame with `$.clock.after` (a new move cancels the rest) and draws the ANSI colours via `styled`.
  Sounds: `mod/sounds/*.wav`, made by `make_sounds.py` (stdlib), played by `$.audio.play`; `.mute` toggles
  `state["mute"]`. New sounds: `flip`, `card`, `chips`.

Checked 2026-12-01 in tmux: Space plays and the band redraws during a 30 s tool call; the bar ticks; the
nudge and kept total appear; a turn with no move adds nothing.
Not checked: `tsc` type-check (not installed), Apple Terminal looks, the first turn of a session (the band
was empty there while tmux's focus-events notice showed; likely that notice, not the mod).
Downsides told to the user: mod API is new and may break on updates, TypeScript plus Python,
the band takes up to 43% of the terminal's height (see Scaling).

- **Blackjack rework (2026-12-13):** a table is `{chips, hands: [{cards, bet, result}], at, dealer, deck, result, won, log}`;
  `blackjack_upgrade` converts saves with the old `player` key. Rules: single deck, dealer stands on 17, peeks for a natural
  at the deal, 3:2, double on a hand's first two cards, one split (split aces get one card). Since 2026-12-15 see Game gaps.
  `.coach` reads `HARD`/`SOFT`/`PAIRS`, copied cell by cell from Wizard of Odds' single-deck S17 chart image
  (`bj_1d_s17.gif`, copy in `~/.claude/interlude/backup-20261213/`); the user asked that it never be computed. `chart_play`
  maps the chart's codes onto these rules (Ph/Pd→split; Rh/Rs→surrender on the first two cards, else hit/stand). Animations: cards land edge→half→whole
  (`LAND`), the hole card slides in and teases a turn (`SLIDE`, 1.4 s), reveals turn over (`TURN`) and the dealer total counts up;
  DEALER is bold magenta, YOU bold cyan; a lost hand types BUST!/LOSE in red (`type` sound), flashes white on red (`ALARM`, BG 41
  in the mod) and shakes. A split table is 22 rows tall. Backup of the pre-rework files: `~/.claude/interlude/backup-20261213/`.

- **Game gaps (2026-12-15):** from a game-design review.
  - Wordle and Hangman keep `state["stats"][game]` = `{played, won, streak, best, score}`, counted once per game
    (`record`/`finish`, flag `counted`); `.new` mid-game counts as a loss. Each new game copies the stats in as `g["stats"]`
    for its tail line.
  - `state["recent"][game]` holds the last half-pool of answers, so none repeats soon (`new_game(name, state)`).
  - Wordle rejects a repeated guess without using a try. Hangman takes a whole-word guess (`.?planet`): right wins,
    wrong goes in `wrong_words` and costs a life (it has no animation of its own).
  - Hangman score: +1 + lives left per win, -3 per loss, never below 0. Levels start at 15 and 35 (`LEVELS`); each level
    draws from its third of `words.txt` (6-10 letters) plus `hard.txt` (rare-letter words), sorted by `difficulty`.
    The tail shows the score and the next threshold; crossing one adds "LEVEL n · harder words" to the reply.
  - Blackjack: the bet stays 10 (the user said no bet sizes). Going broke resets chips to 100 and counts `g["resets"]`
    (the user plans to compare resets to a global average in v2). `.!` is gone from Blackjack.
    `.?r` late surrender (half back), doubling after a split (not split aces), `.?i` insurance: under a dealer ace the
    peek waits for the first move (`g["offer"]`); insurance costs 5 and pays 15 on a dealer natural. `.coach` advises
    against insurance and grades taking it as a miss. A play made right after `.coach` is marked hinted (5th log item)
    and left out of the score.

- **Wordle rework (2026-12-13):** each letter sits on its tile (`tile`: green/yellow/grey background, `BLANK` light grey
  before it turns, `HOT` white on red; BG 47 added to the mod). A guess is typed into blank tiles (`type`), then each tile
  goes edge-on and turns (`flip`). Solved: the row hops tile by tile (drawn as two lines), shimmers, SOLVED! is typed in green.
  Lost after six: the board greys, shakes, the answer is typed into red tiles and flashes, and stays red at rest. A guess that
  is not five letters is typed, crossed out with red ✗ tiles and shaken off (`wordle_miss_frames`).

- **Scaling (2026-12-13):** every game is drawn to fit the terminal: its tallest everyday board (`SAMPLE`) takes at
  most `BUDGET` = 43% of the rows and fits the columns. `scale(game)` tries 0-8 and keeps the largest that fits:
  0 = one-line cards `[10♠]`, hand on its label's line, one-cell Wordle tiles; 1 = the classic look (also the default with
  no size: tests, the statusline, the settings-hook fallback); from 2 cards are 4k+1 wide with 2k+1 face rows, Wordle tiles
  4k-1 wide and 2k-1 tall with a blank line between rows, Hangman picks one of three drawn figures (`FIGURES`: 6, 10,
  14 rows, each with a part map so a body `│` is not coloured as wood), block letters grow (k+1)//2 times
  (`grow` doubles half-block pixels). The mod reads `e.viewport` (columns, rows) in `ui.render`, passes it as
  `interlude.py mod <command> <columns> <rows>`, and on a size change runs `interlude.py redraw <columns> <rows>` to
  redraw the board at rest. Engine note: a change of height alone does not re-render the band, so the size is as of the
  last width change. Split hands sit side by side (scale 1+), so a split is no taller than one hand. The smallest
  layout (scale 0, windows up to about 60x20) drops the block-letter banners, puts two Wordle guesses on a line with no hop,
  and draws Hangman as a 3-row figure without gallows, the word on the title line. `test_interlude.py` checks every frame
  of every game's animations against 43% and the width at 40x16, 80x24, 120x40, 200x60 and 360x96. Widths count every character
  as one cell; terminals that draw ♠♥♦♣ or block glyphs double-width (some CJK locales) will look wider.

- **Hangman figure (2026-12-13):** a miss draws the new part in stroke by stroke (`figure_strokes`: top down, outward
  from the body), in red, then it blinks while the board shakes; a loss flashes the whole figure red and leaves it red.

- **Block letters only celebrate (user's rule, 2026-12-15):** the half-block `big()` letters appear only for a win:
  BLACKJACK, WIN, SOLVED!. BUST!/LOSE are typed in plain red. The 3x5 pixel font (`FONT`, `spell`) is gone: Wordle tiles
  and Hangman's word and misses are plain text again.
- **Card faces (2026-12-15):** big cards draw the rank top left in braille dots (`dotted_rank`, glyph strokes in
  `GLYPH`, the user's style D from `mocks/ranks.py`; a card too small for it falls back to the thin `strokes` rank and
  the plain suit symbol) and the suit bottom right filled in braille dots, both the same height (`dotted`, from the shapes in
  `suit_shape`: heart curve; spade = pointed upside-down heart on a wide flat foot; club = three lobes on the same foot;
  diamond = straight sides to four sharp tips). The user chose this as style C2 from `mocks/suits.py` (run it to compare);
  they disliked suits built from many small suit symbols and pixel-block text. The suit grows with the space beside the
  rank (6x5 cells at least); narrower cards show the plain symbol. Blackjack is sized against a winning hand (`SAMPLE`),
  since only wins carry a banner.
- **Old entry point:** `interlude.py` at the repo root is a stand-in that runs `mod/interlude.py`, because hand-made
  installs' settings hooks still call that path (a missing file would exit 2 and block every prompt).

## Rules from the user

- Don't overwrite their statusline or hooks config without a backup; say how to roll back.
- Don't read `/dev/tty` from the statusline; don't use TIOCSTI.
- Don't feed game input back into Claude's context (hook prints nothing for normal prompts).
- Testing in a tmux window running `claude` works (`tmux capture-pane -p -e`); back up and restore
  `~/.claude/interlude/state.json` around it, and clear the input box between typed commands.
- Session cost ran to $125 in the first session; keep the next one lean.

## Plugin layout and usability (2026-12-15)
- Published as a plugin: `.claude-plugin/marketplace.json` lists `./mod`; `interlude.py` and the word lists now live in
  `mod/` (tests add `mod/` to `sys.path`). `register.tsx` runs `/usr/bin/env python3 ${$.plugin.root}/interlude.py`
  with a 5 s timeout and shows a one-line error. The hand-made install (settings hooks, statusline, CLAUDE_CODE_PLUGIN_DIRS)
  still points at the old root `interlude.py` path: after merging, run `python3 mod/interlude.py unhook` and install the
  plugin, or those hooks fail. `unhook` edits only interlude's entries and backs up first.
- `turn.complete` folds the board away (`tuckAway`: dims 300 ms, then 8 steps of 100 ms bottom-up); the top line says
  "game tucked away · any move brings it back" (`Focus.tucked`).
- Space plays only `SPACE` commands (moves, `.!`, `.coach`, game names); `.new .off .mute .plain` need Enter.
- Blackjack: `.?d` doubles mid-hand and deals after (`blackjack_key`, `ALIAS` words); `.?x` still works; `.new` mid-hand
  asks first (`confirm_new`).
- `.plain` (`state["plain"]`): the band shows `board_of` = the one-line `*_render` (Wordle spelled out by `wordle_plain`),
  no animation frames. Meant for screen readers and terminals that draw ♠/▀ at the wrong width.
- `locked()` holds `~/.claude/interlude/state.lock` (fcntl, Unix only) around every read-change-write.
- The settings `prompt` hook only runs where the mod did not load: its first reply says the band needs 2.1.300+ (`told_nomod`).

## Does playing affect Claude's work? (checked 2026-12-16)
- Dot-commands never reach the model: across 276 transcripts no `.?move` appears as a user message. A drop is stored
  as a `system`/`informational` row ("Prompt dropped by a hook: interlude", 144 of them); in 2.1.308's code a
  submission that yields only such rows sets `shouldQuery` false, so no request is made. The settings prompt hook prints
  nothing for a normal prompt, so it adds no context.
- Cost is time, not quality: the settings prompt hook takes ~150 ms per prompt and the stop hook ~130 ms (hand-made
  installs only; the plugin has neither). The mod's estimate (~100 ms) no longer delays `turn.start`: it is fetched
  after the turn begins.
- The drop reason is `interlude`: Claude Code always prints "Prompt dropped by a hook: <reason>" and offers no silent
  drop; patching its signed binary would not ship from GitHub. Space plays a move with no notice at all.
