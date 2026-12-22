import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'

import { coursesData, districtsData, near, params, seriesData, walks } from './__fixtures__/load'
import { createEngine } from './engine'
import { formatP } from './labels'
import { preferenceWalk, walkPreferences, type WalkItem } from './preferenceWalk'
import { mixtureCdf, quadratureOf } from './probability'
import type { Student } from './types'

const quad = quadratureOf(params)
const engine = createEngine({
  params,
  series: seriesData,
  courses: coursesData,
  districts: districtsData,
})
const TOL = 1e-6

const quantilesArb = fc
  .array(fc.integer({ min: -15000, max: 15000 }), { minLength: 99, maxLength: 99 })
  .map((xs) => [...xs].sort((a, b) => a - b).map((v) => v / 10000))
const itemArb: fc.Arbitrary<WalkItem | null> = fc.option(
  fc.record({
    x: fc.double({ min: -3, max: 3, noNaN: true }),
    quantiles: quantilesArb,
    sigma: fc.double({ min: 0, max: 0.3, noNaN: true }),
  }),
  { freq: 5 },
)

describe('preference walk with the shared stream shock', () => {
  it('slot probabilities plus P(none) sum to 1 within 1e-9', () => {
    fc.assert(
      fc.property(fc.array(itemArb, { minLength: 0, maxLength: 12 }), (items) => {
        const r = preferenceWalk(items, quad)
        const total = r.slots.reduce<number>((a, s) => a + (s ?? 0), 0) + r.none
        expect(Math.abs(total - 1)).toBeLessThanOrEqual(1e-9)
        expect(r.approximate).toBe(true)
        items.forEach((item, i) => expect(r.slots[i] === null).toBe(item === null))
      }),
    )
  })

  it('a one-course list gives that course its unclamped mixture p', () => {
    fc.assert(
      fc.property(
        quantilesArb,
        fc.double({ min: 0, max: 0.3, noNaN: true }),
        fc.double({ min: -3, max: 3, noNaN: true }),
        (q, sigma, x) => {
          const r = preferenceWalk([{ x, quantiles: q, sigma }], quad)
          expect(Math.abs(r.slots[0]! - mixtureCdf(x, q, sigma, quad))).toBeLessThanOrEqual(1e-9)
        },
      ),
    )
    const q = Array.from({ length: 99 }, (_, i) => i / 100)
    expect(preferenceWalk([{ x: -10, quantiles: q, sigma: 0.05 }], quad).slots[0]).toBe(0)
  })

  it('a certain first choice leaves nothing for later preferences', () => {
    const q = Array.from({ length: 99 }, (_, i) => i / 100)
    const r = preferenceWalk(
      [
        { x: 10, quantiles: q, sigma: 0 },
        { x: 10, quantiles: q, sigma: 0.1 },
      ],
      quad,
    )
    expect(r.slots[0]).toBeCloseTo(1, 12)
    expect(r.slots[1]).toBeCloseTo(0, 12)
    expect(r.none).toBeCloseTo(0, 12)
  })

  it('formatP never shows 0% or 100% for walk values', () => {
    fc.assert(
      fc.property(fc.array(itemArb, { minLength: 1, maxLength: 8 }), (items) => {
        const r = preferenceWalk(items, quad)
        for (const v of [...r.slots, r.none]) {
          if (v === null) continue
          const s = formatP(v, params.p_clamp)
          expect(s).not.toBe('0%')
          expect(s).not.toBe('100%')
        }
      }),
    )
  })
})

describe('three full walks match Python (walks.json)', () => {
  it.each(walks.walks.map((w) => [w.id, w] as const))('%s', (_id, w) => {
    const student = w.student as Student
    const r = walkPreferences(engine, student, w.preferences)
    expect(r.approximate).toBe(true)
    expect(near(r.none, w.none)).toBe(true)
    r.slots.forEach((s, i) => {
      const want = w.slots[i]!
      expect(s.uni_code).toBe(want.uni_code)
      expect(near(s.p, want.p)).toBe(true)
    })
    r.predictions.forEach((pred, i) => {
      const want = w.courses[i]!
      expect(pred.uniCode).toBe(want.uni_code)
      expect(pred.status).toBe(want.status)
      if (want.status !== 'scored') return
      expect(pred.seriesUsed).toBe(want.series_used)
      expect(Math.abs(pred.estimate! - want.estimate!)).toBeLessThanOrEqual(TOL)
      expect(pred.confidence).toBe(want.confidence)
      expect(pred.method).toBe(want.method)
      expect(pred.streamGroup).toBe(want.stream_group)
      expect(pred.pool).toBe(want.pool)
      expect(pred.sigma).toBe(want.sigma)
      expect(Math.abs(pred.p! - want.p!)).toBeLessThanOrEqual(TOL)
      expect(pred.label).toBe(want.label)
      expect(Math.abs(pred.interval80![0] - want.interval80![0])).toBeLessThanOrEqual(TOL)
      expect(Math.abs(pred.interval80![1] - want.interval80![1])).toBeLessThanOrEqual(TOL)
      expect(pred.candidates.map((c) => c.stream_quota)).toEqual(
        want.candidates!.map((c) => c.stream_quota),
      )
      pred.candidates.forEach((c, j) =>
        expect(Math.abs(c.p - want.candidates![j]!.p)).toBeLessThanOrEqual(TOL),
      )
    })
  })
})
