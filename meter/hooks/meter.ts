import { atom, update } from 'claude-code'
import type { EngineInterface, Register, TurnUsage } from 'claude-code'

import type { MeterTotals } from '../types'

// US dollars per million tokens: [input, cache write 5m, cache write 1h, cache read, output].
// Same numbers as perfect-claude/plugin/data/prices.json (list prices, 2026-11-19).
type Price = [number, number, number, number, number]

const PRICES: Record<string, Price> = {
  'fable-5-2': [8, 10, 16, 0.2, 40],
  'opus-5-5': [4, 5, 8, 0.2, 20],
  'opus-5': [5, 6.25, 10, 0.5, 25],
  'opus-4-8': [5, 6.25, 10, 0.5, 25],
  'opus-4-7': [5, 6.25, 10, 0.5, 25],
  'opus-4-6': [5, 6.25, 10, 0.5, 25],
  'opus-4-5': [5, 6.25, 10, 0.5, 25],
  'sonnet-5-5': [2, 2.5, 4, 0.1, 10],
  'sonnet-5': [2, 2.5, 4, 0.2, 10],
  'sonnet-4-6': [3, 3.75, 6, 0.3, 15],
  'sonnet-4-5': [3, 3.75, 6, 0.3, 15],
  'haiku-5-5': [0.1, 0.125, 0.2, 0.01, 0.5],
  'haiku-4-5': [1, 1.25, 2, 0.1, 5],
}

export function priceOf(model: string): Price | undefined {
  const key = Object.keys(PRICES)
    .filter(k => model.includes(k))
    .sort((a, b) => b.length - a.length)[0]
  return key === undefined ? undefined : PRICES[key]
}

/** What the turn cost with the cache, and what it would cost without it: the same tokens at the full input price, output the same (USD). */
export function turnCost(usage: TurnUsage): { paid: number; full: number } | undefined {
  const p = priceOf(usage.model)
  if (p === undefined) return undefined
  const written = usage.cache_creation_input_tokens ?? 0
  const hour = usage.ephemeral_1h_input_tokens ?? 0
  const read = usage.cache_read_input_tokens ?? 0
  const fresh = usage.input_tokens ?? 0
  const output = (usage.output_tokens ?? 0) * p[4]
  return {
    paid: (fresh * p[0] + (written - hour) * p[1] + hour * p[2] + read * p[3] + output) / 1e6,
    full: ((fresh + written + read) * p[0] + output) / 1e6,
  }
}

export function line(tokens: number, model: string, savedShare: number | undefined): string | undefined {
  const price = priceOf(model)
  if (price === undefined || tokens <= 0) return undefined
  const parts = [`контекст ${Math.round(tokens / 1000)}k`, `запрос ≈ $${((tokens * price[3]) / 1e6).toFixed(2)}`]
  if (savedShare !== undefined) parts.unshift(`экономия ${Math.round(savedShare * 100)}% от общей суммы`)
  return parts.join(' · ')
}

const totals = atom({ plugin: 'perfect-claude-meter', key: 'totals' } as const, null)

async function show($: EngineInterface, t: MeterTotals | null | undefined): Promise<void> {
  if (!t) return
  const usage = await $.session.usage()
  $.ui.status(line(usage.context.tokens ?? 0, t.model, t.full > 0 ? 1 - t.paid / t.full : undefined))
}

export const register: Register = on => {
  // Runs at session start and again after /reload-plugins: redraw at once from the kept totals,
  // so an old version's line never stays up until the next answer.
  on('session.start', async ($, e, next) => {
    const result = await next(e)
    await show($, (await $.state.get(totals)).value)
    return result
  })

  on('turn.complete', async ($, e, next) => {
    const result = await next(e)
    if (e.agentId !== undefined || e.usage === undefined) return result
    const cost = turnCost(e.usage)
    const model = e.usage.model
    const t = await update($, totals, prev => ({
      paid: (prev?.paid ?? 0) + (cost?.paid ?? 0),
      full: (prev?.full ?? 0) + (cost?.full ?? 0),
      model,
    }))
    await show($, t)
    return result
  })
}
