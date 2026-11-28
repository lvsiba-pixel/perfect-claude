import { expect, test } from 'claude-code/testing'

import { line, priceOf, turnCost } from './meter'

test('longest model key wins', () => {
  expect(priceOf('claude-opus-5-5')).toEqual([4, 5, 8, 0.2, 20])
  expect(priceOf('claude-opus-5')).toEqual([5, 6.25, 10, 0.5, 25])
  expect(priceOf('gpt-x')).toBeUndefined()
})

test('saving counts the whole bill: output at $20 is paid either way', () => {
  const cost = turnCost({
    model: 'claude-opus-5-5', input_tokens: 0, output_tokens: 500,
    cache_creation_input_tokens: 1000, cache_read_input_tokens: 100_000,
    ephemeral_5m_input_tokens: 0, ephemeral_1h_input_tokens: 1000,
  })
  // 100k read at $0.2 + 1k written for an hour at $8 + 500 out at $20; without the cache 101k at $4 + the same output
  expect(cost?.paid.toFixed(3)).toBe('0.038')
  expect(cost?.full.toFixed(3)).toBe('0.414')
})

test('line leads with the saving, then context and the next request price', () => {
  expect(line(258_000, 'claude-opus-5-5', 0.934)).toBe('экономия 93% от общей суммы · контекст 258k · запрос ≈ $0.05')
  expect(line(258_000, 'claude-opus-5-5', undefined)).toBe('контекст 258k · запрос ≈ $0.05')
  expect(line(0, 'claude-opus-5-5', 0.5)).toBeUndefined()
})
