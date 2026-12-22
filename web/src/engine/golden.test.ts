import { describe, expect, it } from 'vitest'

import { estimates, golden, near, params, seriesData } from './__fixtures__/load'
import { buildContext, predict, seriesFlags, universityOffsets } from './estimate'
import { labelFor } from './labels'
import { interval, pAdmit, quadratureOf, resolvePool, sigmaFor } from './probability'

const TOL = 1e-6
const ctx = buildContext(seriesData, params.target_year)
const quad = quadratureOf(params)

describe('golden cases match the Python back-test', () => {
  it('has 20 cases', () => {
    expect(golden.cases).toHaveLength(20)
  })

  it.each(golden.cases.map((c) => [c.id, c] as const))('%s', (_id, c) => {
    const pred = predict(ctx, c.key, params)
    expect(pred.estimate).not.toBeNull()
    const estimate = pred.estimate as number
    expect(Math.abs(estimate - c.prediction.estimate)).toBeLessThanOrEqual(TOL)
    expect(pred.confidence).toBe(c.prediction.confidence)
    expect(pred.method).toBe(c.prediction.method)
    expect(pred.ownYears).toBe(c.prediction.own_years)
    expect(pred.inputs.year).toBe(c.prediction.inputs.year)
    expect(near(pred.inputs.universityOffset, c.prediction.inputs.university_offset)).toBe(true)

    const flags = seriesFlags(ctx, c.key)
    expect(flags.aptitude).toBe(c.flags.aptitude)
    expect(flags.allIslandMerit).toBe(c.flags.all_island_merit)
    expect(flags.streamGroup).toBe(c.flags.stream_group)

    const pool = resolvePool(params, flags.streamGroup, flags.aptitude, pred.confidence!)
    expect(pool.level).toBe(c.pool)
    expect(pool.quantiles).toEqual(c.quantiles)
    const sigma = sigmaFor(flags.streamGroup, params)
    expect(sigma).toBe(c.sigma)

    for (const probe of c.probes) {
      const p = pAdmit(probe.z - estimate, pool.quantiles, sigma, params)
      expect(Math.abs(p - probe.p)).toBeLessThanOrEqual(TOL)
      expect(labelFor(p, params.label_thresholds)).toBe(probe.label)
    }

    const i80 = interval(estimate, pool.quantiles, sigma, quad, 0.1, 0.9)
    const i50 = interval(estimate, pool.quantiles, sigma, quad, 0.25, 0.75)
    expect(Math.abs(i80[0] - c.interval80[0])).toBeLessThanOrEqual(TOL)
    expect(Math.abs(i80[1] - c.interval80[1])).toBeLessThanOrEqual(TOL)
    expect(Math.abs(i50[0] - c.interval50[0])).toBeLessThanOrEqual(TOL)
    expect(Math.abs(i50[1] - c.interval50[1])).toBeLessThanOrEqual(TOL)
  })
})

describe('estimates fixture: own history and every fallback (f1, f2, f3, none)', () => {
  it('covers every method', () => {
    const methods = new Set(estimates.estimates.map((r) => r.method))
    expect([...methods].sort()).toEqual(['f1', 'f2', 'f3', 'own', null].sort())
  })

  it('returns null with a reason where Python has no estimate', () => {
    const rows = estimates.estimates.filter((r) => r.estimate === null)
    expect(rows.length).toBeGreaterThan(0)
    for (const row of rows) {
      const pred = predict(ctx, row.key, params)
      expect({ key: row.key, estimate: pred.estimate, hasReason: Boolean(pred.reason) }).toEqual({
        key: row.key,
        estimate: null,
        hasReason: true,
      })
    }
  })

  it('matches Python for every estimated row', () => {
    const rows = estimates.estimates.filter((r) => r.estimate !== null)
    for (const row of rows) {
      const pred = predict(ctx, row.key, params)
      const flags = seriesFlags(ctx, row.key)
      const got = {
        key: row.key,
        estimateWithin1e6: near(pred.estimate, row.estimate),
        confidence: pred.confidence,
        method: pred.method,
        ownYears: pred.ownYears,
        pool: resolvePool(params, flags.streamGroup, flags.aptitude, pred.confidence!).level,
        sigma: sigmaFor(flags.streamGroup, params),
      }
      expect(got).toEqual({
        key: row.key,
        estimateWithin1e6: true,
        confidence: row.confidence,
        method: row.method,
        ownYears: row.own_years,
        pool: row.pool,
        sigma: row.sigma,
      })
    }
  })

  it('computes the university offsets Python computed (and params stores)', () => {
    const offsets = universityOffsets(ctx)
    expect(Object.keys(offsets).sort()).toEqual(Object.keys(estimates.university_offsets).sort())
    for (const [u, o] of Object.entries(estimates.university_offsets)) {
      expect(Math.abs(offsets[u]! - o)).toBeLessThanOrEqual(TOL)
      expect(Math.abs(offsets[u]! - params.university_offsets[u]!)).toBeLessThanOrEqual(TOL)
    }
  })
})
