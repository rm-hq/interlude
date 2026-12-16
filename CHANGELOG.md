# Changelog

## 0.2.0 (2026-12-17)

First public release.

- Wordle, Hangman and Blackjack in a band above the Claude Code prompt, played with dot-commands that never reach Claude.
- Space plays a move at once; Enter works too.
- Focus bar: how long Claude has been working against its usual time, and minutes kept today.
- Animations and sounds for every game; `.mute`, `.plain` (text only), `.off`, `.hide`.
- Blackjack: single deck, dealer stands on 17, double, split, surrender, insurance, and `.coach` for basic strategy.
- Hangman score and levels; Wordle wins and streak.
- Boards scale to fit the terminal (at most 33% of its height, so Claude Code never cuts them off).
- Packaged as a Claude Code plugin with the `rm-hq` marketplace.
