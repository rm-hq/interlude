export type Board = string
// 0 stands for "not yet": a turn not started, no estimate, not done
// tucked: the board faded away when Claude replied; any move brings it back
export type Focus = { startedAt: number; now: number; estimate: number; doneAt: number; keptMinutes: number; tucked?: boolean }

declare module 'claude-code' {
  interface PluginState {
    interlude: { board: Board; focus: Focus }
  }
}
