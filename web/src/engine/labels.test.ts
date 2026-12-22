import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'

import { params } from './__fixtures__/load'
import { formatP, labelFor } from './labels'

const t = params.label_thresholds

describe('labels', () => {
  it.each([
    [0.9, 'Safe'],
    [0.8999999, 'Likely'],
    [0.7, 'Likely'],
    [0.3, 'Borderline'],
    [0.2999999, 'Reach'],
    [0.1, 'Reach'],
    [0.0999999, 'Unlikely'],
    [0.005, 'Unlikely'],
    [0.995, 'Safe'],
  ] as const)('p = %s is %s (inclusive lower bounds)', (p, label) => {
    expect(labelFor(p, t)).toBe(label)
  })
})

describe('formatP', () => {
  it('shows <1% and >99% at the clamps', () => {
    expect(formatP(0.005, params.p_clamp)).toBe('<1%')
    expect(formatP(0.995, params.p_clamp)).toBe('>99%')
    expect(formatP(0, params.p_clamp)).toBe('<1%')
    expect(formatP(1, params.p_clamp)).toBe('>99%')
    expect(formatP(0.006, params.p_clamp)).toBe('1%')
    expect(formatP(0.5, params.p_clamp)).toBe('50%')
    expect(formatP(0.994, params.p_clamp)).toBe('99%')
  })
  it('never outputs 0% or 100%', () => {
    fc.assert(
      fc.property(fc.double({ min: 0, max: 1, noNaN: true }), (p) => {
        const s = formatP(p, params.p_clamp)
        expect(s).not.toBe('0%')
        expect(s).not.toBe('100%')
        expect(s).toMatch(/^(<1%|>99%|[1-9][0-9]?%)$/)
      }),
    )
  })
})
