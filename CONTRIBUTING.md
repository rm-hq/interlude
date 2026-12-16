# Contributing

Bug reports and small pull requests are welcome.

## Set up

```
git clone https://github.com/rm-hq/interlude
cd interlude
claude --plugin-dir ./mod
```

Saving a file in `mod/` reloads the mod. Needs Claude Code 2.1.300 or later and `python3`.

## Before you open a pull request

```
python3 test_interlude.py
claude plugin validate --strict mod
```

Both must pass. `CLAUDE.md` explains how the pieces fit together.

## Rules

- Standard library Python only; no new dependencies.
- Game input must never reach Claude's context.
- Boards must fit the terminal: the tests check every animation frame at several sizes.
- Keep pull requests to one change, with a test when it changes game logic.
