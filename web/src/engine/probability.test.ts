import * as fc from 'fast-check'
import { describe, expect, it } from 'vitest'

import { params } from './__fixtures__/load'
import {
  cdfRaw,
  interval,
  mixtureCdf,
  mixtureQuantile,
  pAdmit,
  quadratureOf,
  resolvePool,
  sigmaFor,
} from './probability'
import type { Params } from './types'

const quad = quadratureOf(params)
const [P_MIN, P_MAX] = params.p_clamp

// sorted 99 quantiles with 4 decimals, ties allowed (as stored in params.json)
const quantilesArb = fc
  .array(fc.integer({ min: -15000, max: 15000 }), { minLength: 99, maxLength: 99 })
  .map((xs) => [...xs].sort((a, b) => a - b).map((v) => v / 10000))
const sigmaArb = fc.double({ min: 0, max: 0.5, noNaN: true })
const xArb = fc.double({ min: -5, max: 5, noNaN: true })

describe('quadrature', () => {
  it('is the 9-node standard normal rule from params', () => {
    expect(quad.nodes).toHaveLength(9)
    const sum = quad.weights.reduce((a, b) => a + b, 0)
    expect(Math.abs(sum - 1)).toBeLessThan(1e-14)
    const variance = quad.nodes.reduce((a, n, i) => a + quad.weights[i]! * n * n, 0)
    expect(Math.abs(variance - 1)).toBeLessThan(1e-12)
  })
  it('is a single node at 0 when the stream shift is disabled', () => {
    const off = { ...params, stream_shift: { ...params.stream_shift, enabled: false } } as Params
    expect(quadratureOf(off)).toEqual({ nodes: [0], weights: [1] })
    expect(sigmaFor('ET', off)).toBe(0)
  })
  it('uses sigma_all for a group without its own sigma', () => {
    expect(sigmaFor('NO-SUCH-GROUP', params)).toBe(params.stream_shift.sigma_all)
    expect(sigmaFor('ET', params)).toBe(params.stream_shift.sigma.ET)
  })
})

describe('residual CDF through q1..q99', () => {
  const q = Array.from({ length: 99 }, (_, i) => (i + 1) / 100 - 0.5)
  it('is 0 below q1, 1 above q99 and 0.99 at q99', () => {
    expect(cdfRaw(-0.6, q)).toBe(0)
    expect(cdfRaw(0.6, q)).toBe(1)
    expect(cdfRaw(q[98]!, q)).toBe(0.99)
  })
  it('interpolates linearly between quantiles', () => {
    expect(cdfRaw(q[9]!, q)).toBeCloseTo(0.1, 12)
    expect(cdfRaw((q[9]! + q[10]!) / 2, q)).toBeCloseTo(0.105, 12)
  })
  it('jumps over tied quantiles (bisect right)', () => {
    const tied = [...q]
    tied[10] = tied[9]!
    expect(cdfRaw(tied[9]!, tied)).toBeCloseTo(0.11, 12)
  })
})

describe('P(admit) properties', () => {
  it('is monotonic in z', () => {
    fc.assert(
      fc.property(quantilesArb, sigmaArb, xArb, xArb, (q, sigma, a, b) => {
        const [lo, hi] = a <= b ? [a, b] : [b, a]
        expect(pAdmit(lo, q, sigma, params)).toBeLessThanOrEqual(pAdmit(hi, q, sigma, params))
      }),
    )
  })
  it('is never exactly 0 or 1, even far outside the quantiles', () => {
    fc.assert(
      fc.property(
        quantilesArb,
        sigmaArb,
        fc.double({ noNaN: true, noDefaultInfinity: true }),
        (q, sigma, x) => {
          const p = pAdmit(x, q, sigma, params)
          expect(p).toBeGreaterThanOrEqual(P_MIN)
          expect(p).toBeLessThanOrEqual(P_MAX)
          expect(p).not.toBe(0)
          expect(p).not.toBe(1)
        },
      ),
    )
    const q = Array.from({ length: 99 }, (_, i) => i / 100)
    for (const x of [-1e9, 1e9, -Infinity, Infinity]) {
      const p = pAdmit(x, q, 0.06, params)
      expect(p === P_MIN || p === P_MAX).toBe(true)
    }
  })
  it('sigma = 0 reduces to the plain residual CDF', () => {
    fc.assert(
      fc.property(quantilesArb, xArb, (q, x) => {
        expect(mixtureCdf(x, q, 0, quad)).toBe(cdfRaw(x, q))
        expect(pAdmit(x, q, 0, params)).toBe(Math.min(Math.max(cdfRaw(x, q), P_MIN), P_MAX))
      }),
    )
  })
  it('is deterministic', () => {
    fc.assert(
      fc.property(quantilesArb, sigmaArb, xArb, (q, sigma, x) => {
        expect(pAdmit(x, q, sigma, params)).toBe(pAdmit(x, q, sigma, params))
      }),
    )
  })
})

describe('intervals from the same mixture', () => {
  const q = Array.from({ length: 99 }, (_, i) => (i + 1) / 100 - 0.5)
  it('are the stored quantiles when sigma = 0', () => {
    expect(mixtureQuantile(0.1, q, 0, quad)).toBe(q[9])
    expect(mixtureQuantile(0.9, q, 0, quad)).toBe(q[89])
    expect(interval(1.5, q, 0, quad, 0.25, 0.75)).toEqual([1.5 + q[24]!, 1.5 + q[74]!])
    expect(() => mixtureQuantile(0.105, q, 0, quad)).toThrow(/not one of the stored quantiles/)
  })
  it('invert the mixture CDF and widen with sigma', () => {
    for (const level of [0.1, 0.25, 0.75, 0.9]) {
      const x = mixtureQuantile(level, q, 0.2, quad)
      expect(Math.abs(mixtureCdf(x, q, 0.2, quad) - level)).toBeLessThan(1e-9)
    }
    expect(mixtureQuantile(0.1, q, 0.2, quad)).toBeLessThan(q[9]!)
    expect(mixtureQuantile(0.9, q, 0.2, quad)).toBeGreaterThan(q[89]!)
  })
})

describe('pool resolution', () => {
  it('walks group -> any group -> any aptitude -> root', () => {
    expect(resolvePool(params, 'BIO', false, 'high').level).toBe('BIO|noapt|high')
    expect(resolvePool(params, 'NO-SUCH-GROUP', false, 'high').level).toBe('*|noapt|high')
    expect(resolvePool(params, 'NO-SUCH-GROUP', true, 'low').level).toMatch(/^\*\|/)
    const root = { ...params, pools: { '*|*|*': params.pools['*|*|*']! } } as Params
    expect(resolvePool(root, 'BIO', true, 'low').level).toBe('*|*|*')
    expect(() => resolvePool({ ...params, pools: {} } as Params, 'BIO', true, 'low')).toThrow(
      /no residual pool/,
    )
  })
})
