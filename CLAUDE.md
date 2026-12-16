# Interlude

Turn-based games (Wordle, Blackjack, Hangman) played inside Claude Code with dot-commands, so there is
something to do while Claude works. A Claude Code plugin: a TypeScript mod draws the games, stdlib Python
runs them. Needs Claude Code 2.1.300+ (the mod API) and `python3`. Tested on macOS in Apple Terminal and tmux.

## Files

| Path | What |
|---|---|
| `.claude-plugin/marketplace.json` | Marketplace listing; its one plugin is `./mod` |
| `mod/.claude-plugin/plugin.json` | Plugin manifest (bump `version` on every release) |
| `mod/hooks/register.tsx` | The mod: hooks, the band above the prompt, animation playback, sounds |
| `mod/types/index.d.ts` | State contract between the mod and Python |
| `mod/interlude.py` | All game logic. Subcommands: `mod <command> [columns rows]`, `redraw <columns> <rows>`, `estimate <chars>`, `kept <seconds>`, `prompt`/`stop`/`statusline` (settings-hook fallback), `unhook` |
| `mod/words.txt`, `mod/hard.txt` | 5-letter words feed Wordle; 6–10-letter and rare-letter words feed Hangman |
| `mod/guesses.txt` | Every 5-letter word of ENABLE (public domain): a Wordle guess must be in it or `words.txt` |
| `mod/sounds/*.wav` | Made by `mod/sounds/make_sounds.py` (stdlib only) |
| `interlude.py` | Stand-in that runs `mod/interlude.py`, for old hand-made installs whose hooks call this path |
| `test_interlude.py` | Plain asserts: `python3 test_interlude.py` → `all tests passed` |

Runtime state lives in `~/.claude/interlude/` (0700): `state.json` (active game, per-game state, stats, settings),
`turns.jsonl` (turn durations), `state.lock`.

## Commands (same in every game)

`.wordle` `.blackjack` `.hangman` pick a game · `.?<move>` plays (`.?crane`, `.?e`, `.?planet`; Blackjack `.?h` `.?s`
`.?d` double `.?p` split `.?r` surrender `.?i` insurance) · `.coach` (Blackjack) grades plays against the basic-strategy
chart · `.!` letters used · `.?` lists commands · `.new` restarts · `.off` hides · `.mute` · `.plain` (no animation,
one-line boards for screen readers). Only exact matches of `COMMAND` in `interlude.py` are taken; anything else goes to Claude.

## How it works

- **Band:** the mod runs `interlude.py mod <command> <columns> <rows>` (`$.process.run`, 5 s timeout) and draws the reply
  above the prompt (`ui.render` on `AbovePrompt`). The reply is JSON `{"frames": [[text, ms, sound|null], …]}`; the last
  frame is the board at rest. Frames play with `$.clock.after`; a new move cancels the rest.
- **Space sends a move:** a `prompt.edit` hook sees a box holding only a command plus a space, empties it and plays it.
  Nothing is submitted. Space plays moves, `.!`, `.coach` and game names; `.new .off .mute .plain` need Enter.
- **Enter:** a `prompt.submit` hook drops the command. Claude Code always prints "Prompt dropped by a hook: interlude";
  no mod API hides it, which is why Space exists. Dropped prompts never reach the model.
- **Focus bar:** the band's top row shows turn progress against `interlude.py estimate`; `turn.complete` folds the board away.
- **Scaling:** every board fits the terminal: the tallest everyday board takes at most `BUDGET` = 33% of the rows (Claude Code shows about 37% above the prompt and hides the rest).
  `scale(game)` tries sizes 0–8 and keeps the largest that fits; the tests check every animation frame at
  40x16, 80x24, 120x40, 200x60 and 360x96. Widths count each character as one cell.
- **Blackjack:** single deck, dealer stands on 17 and peeks, 3:2, double on first two cards, one split, late surrender,
  insurance. `.coach` reads the `HARD`/`SOFT`/`PAIRS` tables, copied from a published single-deck S17 chart; keep them
  as data, not computed.
- **Fallback:** without the mod (older Claude Code), the `prompt` settings hook still plays moves and the statusline
  shows the board. `unhook` removes those settings entries (it backs up `settings.json` first).
- `locked()` holds `state.lock` (fcntl, Unix only) around every read-change-write of `state.json`.

## Developing

- Load the plugin from this checkout: `claude --plugin-dir ./mod`; saving a file reloads the mod.
- Check it: `claude plugin validate --strict mod` and `python3 test_interlude.py`.
- Functions in `register.tsx` that take `$` must be top-level, or validate refuses them.
- Testing in tmux works (`tmux capture-pane -p -e`); back up and restore `~/.claude/interlude/state.json` around it.

## Rules

- Never feed game input back into Claude's context: hooks print nothing for normal prompts.
- Don't read `/dev/tty` from the statusline; don't use TIOCSTI.
- Never edit a user's `settings.json` without a backup and a stated rollback.
- Block letters only celebrate a win (BLACKJACK, WIN, SOLVED!); losses are typed in plain red.
