# interlude

Small games to play in Claude Code while Claude works: **Wordle**, **Hangman** and **Blackjack**, drawn in a band
above the prompt. You type dot-commands in the prompt box. They never reach Claude, and when Claude's reply lands the
game folds itself away.

![While Claude builds a weather CLI, Wordle is solved in two guesses, Hangman in one miss, and Blackjack deals a natural; when Claude replies, the game folds away](docs/demo.gif)

## Install

```
/plugin marketplace add rm-hq/interlude
/plugin install interlude@rm-hq
```

Needs Claude Code 2.1.300 or later (the mod API) and `python3` on your PATH. Tested on macOS in Apple Terminal and
tmux; Linux should work but is untested; Windows is not supported.
Remove it with `/plugin uninstall interlude`.

Interlude runs `python3` locally on your dot-commands and at the start and end of each turn. It makes no network
requests and writes only to `~/.claude/interlude/`. See [SECURITY.md](SECURITY.md).

## Play

| Command | What it does |
|---|---|
| `.wordle` `.hangman` `.blackjack` | open a game (each one is saved) |
| `.?crane` | Wordle: guess a word |
| `.?e` or `.?planet` | Hangman: guess a letter, or the whole word (a wrong word costs a life) |
| `.?h` `.?s` `.?d` `.?p` `.?r` `.?i` | Blackjack: hit, stand, double (deal once the hand is over), split, surrender, insurance; `.?hit` and the other words work too |
| `.coach` | Blackjack: the basic-strategy move and why, or your plays graded |
| `.?` | the commands for the open game |
| `.new` | a new word or hand (a Wordle or Hangman game left unfinished counts as a loss) |
| `.plain` | text only, no animation: for screen readers, or terminals that draw ♠ or ▀ at the wrong width |
| `.mute` `.off` `.hide` | sound off and on; hide the game; fold it away with the same animation as when Claude replies (any move brings it back) |

A move followed by Space plays at once. `.new`, `.off`, `.hide`, `.mute` and `.plain` need Enter, since a real prompt can
start with those words.

Hangman keeps a score (+1 plus your lives left for a win, -3 for a loss). At 15 and 35 the words get harder.
Wordle keeps your wins and streak.

## Where things live

- `mod/`: the plugin. `hooks/register.tsx` draws the band, and `interlude.py` holds the rules, the saved games and the animation frames.
- Saved games: `~/.claude/interlude/state.json`.
- Tests: `python3 test_interlude.py`.

Installed it by hand before it was a plugin? After installing the plugin, run `python3 mod/interlude.py unhook`.
It removes the old settings entries and backs up `settings.json` first.

## License

MIT. `mod/guesses.txt` is from the ENABLE word list (public domain).
