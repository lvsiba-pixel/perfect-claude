/** This session's bill so far: what was paid with the prompt cache, and the same requests with no cache (input at the full price, output the same), USD. */
export type MeterTotals = { paid: number; full: number; model: string }

declare module 'claude-code' {
  interface PluginState {
    'perfect-claude-meter': { totals: MeterTotals | null }
  }
}
