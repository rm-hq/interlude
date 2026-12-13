export type Board = string
// 0 stands for "not yet": a turn not started, no estimate, not done
export type Focus = { startedAt: number; now: number; estimate: number; doneAt: number; keptMinutes: number }

declare module 'claude-code' {
  interface PluginState {
    interlude: { board: Board; focus: Focus }
  }
}
