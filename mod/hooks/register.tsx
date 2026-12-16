import { atom, read, update } from 'claude-code'
import type { Hook, Register, Timer } from 'claude-code'

import type { Focus } from '../types'

// Same pattern as COMMAND in interlude.py
const COMMAND = /^\.(\?[a-z]*|!|wordle|blackjack|hangman|new|off|mute|coach|plain|hide)$/i
// The commands Space plays at once
const SPACE = /^\.(\?[a-z]*|!|wordle|blackjack|hangman|coach)$/i
// The colour codes interlude.py paints with; 0 resets
const SGR = /\x1b\[([\d;]*)m/
const FG: Record<string, string> = {
  '30': '#000000', '33': '#d7af5f', '91': '#ff5f5f', '92': '#5fd75f', '93': '#ffd75f', '94': '#5f87ff', '95': '#d75fd7', '96': '#5fd7d7', '97': '#ffffff',
}
const BG: Record<string, string> = { '41': '#d70000', '42': '#5fd75f', '43': '#ffd75f', '47': '#d0d0d0', '100': '#808080' }
const BAR = 10

const board = atom({ plugin: 'interlude', key: 'board' } as const, '')
const focus = atom({ plugin: 'interlude', key: 'focus' } as const, {
  startedAt: 0, now: 0, estimate: 0, doneAt: 0, keptMinutes: 0,
} as Focus)

type Engine = Parameters<Hook<'prompt.submit'>>[0]

// interlude.py ships beside this folder's plugin.json; python3 is whichever the PATH finds
const python = async ($: Engine, args: string[]) => {
  try {
    const { exitCode, stdout, stderr } = await $.process.run(
      ['/usr/bin/env', 'python3', `${$.plugin.root}/interlude.py`, ...args], { timeoutMs: 5000 })
    const last = stderr.trim().split('\n').pop() ?? ''
    return exitCode ? { failed: `interlude: python3 failed (${last})`, out: '' } : { failed: '', out: stdout.trimEnd() }
  } catch {
    return { failed: 'interlude: python3 did not start or took over 5 s', out: '' }
  }
}

const kept = (f: Focus) => (f.keptMinutes ? ` · ${f.keptMinutes} min kept in session today` : '')

// The line above the board: Claude's progress while it works, a nudge back once it has replied
const focusLine = (f: Focus, hasBoard: boolean) => {
  if (!f.startedAt) {
    return f.tucked ? 'game tucked away · any move brings it back' : ''
  }
  if (f.doneAt) {
    return f.tucked ? `✓ Claude replied · game tucked away · any move brings it back${kept(f)}` : ''
  }
  const seconds = Math.round((f.now - f.startedAt) / 1000)
  const invite = hasBoard ? '' : ' · play while you wait: .wordle .hangman .blackjack'
  if (!f.estimate) {
    return `Claude working · ${seconds}s${kept(f)}${invite}`
  }
  const filled = Math.min(BAR, Math.round((seconds / f.estimate) * BAR))
  const late = seconds > f.estimate ? ' running long' : ''
  return `Claude working ${'▓'.repeat(filled)}${'░'.repeat(BAR - filled)} ${seconds}s / ~${f.estimate}s${late}${kept(f)}${invite}`
}

// set when a move is played during a turn; only those turns count as time kept
let played = false
// the frames still to show of the last move's animation; a new move cuts them short
let frameTimers: Timer[] = []

// the terminal's size as the band last saw it; interlude.py draws each game to fit it
let view = { columns: 0, rows: 0 }

// interlude.py owns the rules, the saved games and the animation frames; the band shows them in turn
const play = async ($: Engine, cmd: string) => {
  if (/^\.hide$/i.test(cmd)) {
    // the same fold as when Claude replies, on demand; the game stays open
    await tuckAway($)
    return
  }
  const { failed, out } = await python($, ['mod', cmd, String(view.columns), String(view.rows)])
  const f = await read($, focus)
  played ||= Boolean(f.startedAt && !f.doneAt)
  frameTimers.forEach(t => t.cancel())
  frameTimers = []
  if (f.tucked) {
    await update($, focus, g => ({ ...g, tucked: false }))
  }

  if (failed || !out) {
    await update($, board, () => failed)
    return
  }

  const { frames } = JSON.parse(out) as { frames: [string, number, string | null][] }

  let at = 0
  for (const [text, ms, sound] of frames) {
    const shown = /^\.off$/i.test(cmd) ? '' : text
    const show = () => {
      if (sound) {
        $.audio.play({ asset: `sounds/${sound}.wav` }).catch(() => undefined)
      }
      return update($, board, () => shown)
    }
    if (at === 0) {
      await show()
    } else {
      frameTimers.push($.clock.after(at, () => void show()))
    }
    at += ms
  }
}

// Claude replied: the board dims, then folds away from the bottom up, so the answer has the screen; ~1.1 s
const tuckAway = async ($: Engine) => {
  const text = await read($, board)
  if (!text) {
    return
  }
  frameTimers.forEach(t => t.cancel())
  frameTimers = []
  const rows = text.split('\n').map(row => `\x1b[2m${row.replace(/\x1b\[0m/g, '\x1b[0;2m')}\x1b[0m`)
  await update($, focus, f => ({ ...f, tucked: true }))
  await update($, board, () => rows.join('\n'))
  const STEPS = 8
  for (let s = 1; s <= STEPS; s++) {
    const keep = Math.round((rows.length * (STEPS - s)) / STEPS)
    frameTimers.push($.clock.after(300 + s * 100, () => void update($, board, () => rows.slice(0, keep).join('\n'))))
  }
}

// After a resize the open game is drawn again at the new size
const redraw = async ($: Engine) => {
  const { out } = await python($, ['redraw', String(view.columns), String(view.rows)])
  if (out) {
    frameTimers.forEach(t => t.cancel())
    frameTimers = []
    await update($, board, () => out)
  }
}

// One row of the board as Text runs, following its colour codes
type Look = { color?: string; backgroundColor?: string; bold?: boolean; italic?: boolean; underline?: boolean; dimColor?: boolean }
// SGR codes for text styles: 1 bold, 2 dim, 3 italic, 4 underline; 22-24 turn them off
const STYLE: Record<string, Partial<Look>> = {
  '1': { bold: true }, '2': { dimColor: true }, '3': { italic: true }, '4': { underline: true },
  '22': { bold: false, dimColor: false }, '23': { italic: false }, '24': { underline: false },
}

const styled = (Text: (props: Look & { children?: unknown }) => unknown, row: string) => {
  const runs: unknown[] = []
  let color: string | undefined
  let bg: string | undefined
  let look: Partial<Look> = {}
  row.split(SGR).forEach((part, i) => {
    if (i % 2) {
      for (const code of (part || '0').split(';')) {
        if (code === '0') {
          color = bg = undefined
          look = {}
        }
        look = { ...look, ...STYLE[code] }
        color = FG[code] ?? color
        bg = BG[code] ?? bg
      }
    } else if (part) {
      runs.push(color || bg || Object.values(look).some(Boolean) ? <Text color={color} backgroundColor={bg} {...look}>{part}</Text> : part)
    }
  })
  return <Text>{runs}</Text>
}

export const register: Register = on => {
  let clearBox = false
  let tick: Timer | undefined

  on('session.start', async ($, e, next) => {
    const { out } = await python($, ['kept', '0'])
    await update($, focus, f => ({ ...f, keptMinutes: Number(out) || 0 }))

    return next(e)
  })

  on('turn.start', async ($, e, next) => {
    if (e.agentId !== undefined) {
      return next(e)
    }

    const now = await $.clock.now()
    played = false
    await update($, focus, f => ({ ...f, startedAt: now, now, estimate: 0, doneAt: 0 }))
    // The estimate only fills the progress bar, so Claude's turn never waits on python for it
    void python($, ['estimate', String(e.text.length)]).then(({ out }) =>
      update($, focus, f => (f.startedAt === now ? { ...f, estimate: Number(out) || 0 } : f)))
    tick?.cancel()
    // Each tick redraws the band, so the bar moves during long tool calls too
    tick = $.clock.every(1000, async () => {
      const at = await $.clock.now()
      await update($, focus, f => ({ ...f, now: at }))
    })

    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    if (e.agentId !== undefined) {
      return next(e)
    }

    tick?.cancel()
    tick = undefined
    const now = await $.clock.now()
    const f = await read($, focus)
    const { out } = played && f.startedAt ? await python($, ['kept', String((now - f.startedAt) / 1000)]) : { out: '' }
    await update($, focus, g => ({ ...g, now, doneAt: now, keptMinutes: out ? Number(out) || g.keptMinutes : g.keptMinutes }))
    await tuckAway($)

    return next(e)
  })

  // Space: a move followed by a space is played and never becomes a prompt; .new .off .mute .plain need Enter,
  // since a real prompt can start with those words
  on('prompt.edit', async ($, e, next) => {
    const draft = e.text.slice(0, e.start) + e.inputText + e.text.slice(e.end)
    const cmd = draft.slice(0, -1)

    if (!draft.endsWith(' ') || !SPACE.test(cmd)) {
      return next(e)
    }

    const emptied = await next({ ...e, text: '', cursor: 0, start: 0, end: 0, inputText: '' })
    await play($, cmd)

    return emptied
  })

  // Enter: the prompt is dropped, which Claude Code announces in yellow
  on('prompt.submit', async ($, e, next) => {
    const cmd = e.text.trim()

    if (!COMMAND.test(cmd)) {
      return next(e)
    }

    clearBox = true
    await play($, cmd)

    // Claude Code always prints "Prompt dropped by a hook: <reason>"; the shortest reason that says what it was
    return { drop: 'interlude' }
  })

  // The engine puts a dropped prompt back in the box; empty it again
  on('prompt.change', async ($, e, next) => {
    if (clearBox && COMMAND.test(e.text.trim())) {
      clearBox = false
      await $.prompt.fill({ text: '' })
    }

    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const text = await read($, board)
    const line = focusLine(await read($, focus), Boolean(text))
    const vp = e.viewport

    if (vp && (vp.columns !== view.columns || vp.rows !== view.rows)) {
      view = { columns: vp.columns, rows: vp.rows }
      if (text) {
        void redraw($ as unknown as Engine)
      }
    }

    if (e.props.hasSurvey || (!text && !line)) {
      return next(e)
    }

    const { Box, Text } = $.ui.resolve(e)
    const done = line.startsWith('✓')

    return (
      <Box flexDirection="column">
        {line ? <Text color={done ? 'green' : undefined} bold={done} dimColor={!done}>{line}</Text> : null}
        {text.split('\n').filter(Boolean).map(row => styled(Text, row))}
      </Box>
    )
  })
}
