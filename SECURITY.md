# Security

## What Interlude runs on your machine

- The mod (`mod/hooks/register.tsx`) runs `python3 mod/interlude.py` when you type a dot-command and at the start and
  end of each Claude turn. Each run has a 5 second timeout.
- `interlude.py` uses only the Python standard library. It makes no network requests and starts no other programs.
- It reads and writes only `~/.claude/interlude/` (created with permissions 0700): your saved games, turn durations and
  a lock file.
- Dot-commands are dropped before they reach Claude, so nothing you play is sent to the model.
- `python3 mod/interlude.py unhook` edits `~/.claude/settings.json`, only to remove Interlude's own entries from older
  hand-made installs, and backs the file up first.

## Reporting a problem

Please report security issues privately through
[GitHub's private vulnerability reporting](https://github.com/rm-hq/interlude/security/advisories/new)
rather than a public issue. Include the Claude Code version, your OS and steps to reproduce.
