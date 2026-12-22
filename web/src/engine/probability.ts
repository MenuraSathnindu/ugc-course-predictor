// P(admit) = E_S[F_e(z - estimate - S)], S ~ Normal(0, sigma_g^2), by the 9-node
// Gauss-Hermite rule in params.stream_shift; F_e = the residual pool's q1..q99, linear
// in between. Clamped to params.p_clamp. Port of backtest.cdf_raw / mixture_cdf /
// p_admit_shift / mixture_quantile.
import type { Confidence, Params, Quadrature } from './types'

const POINT_RULE: Quadrature = { nodes: [0], weights: [1] }
const BISECTION_STEPS = 100

export function quadratureOf(params: Params): Quadrature {
  return params.stream_shift.enabled ? params.stream_shift.quadrature : POINT_RULE
}

/** sigma_g of a stream group (sigma_all if the group has none; 0 when disabled). */
export function sigmaFor(group: string, params: Params): number {
  const s = params.stream_shift
  if (!s.enabled) return 0
  return s.sigma[group] ?? s.sigma_all
}

/** Number of quantiles <= x (Python bisect.bisect_right). */
function bisectRight(q: readonly number[], x: number): number {
  let lo = 0
  let hi = q.length
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (x < q[mid]!) hi = mid
    else lo = mid + 1
  }
  return lo
}

/** Residual CDF through q1..q99: 0 below q1, 1 above q99, linear in between. */
export function cdfRaw(x: number, q: readonly number[]): number {
  if (x < q[0]!) return 0
  if (x > q[q.length - 1]!) return 1
  const i = bisectRight(q, x)
  if (i >= q.length) return q.length / 100
  const lo = q[i - 1]!
  const hi = q[i]!
  // (i + frac) / 100 rather than Python's i/100 + frac/100: equal to ~1e-17, and
  // monotonic in x in floating point too (frac rounding to 1 cannot overshoot q_i).
  return (i + (x - lo) / (hi - lo)) / 100
}

export function mixtureCdf(
  x: number,
  q: readonly number[],
  sigma: number,
  quad: Quadrature,
): number {
  if (sigma === 0) return cdfRaw(x, q)
  let total = 0
  for (let k = 0; k < quad.nodes.length; k++) {
    total += quad.weights[k]! * cdfRaw(x - sigma * quad.nodes[k]!, q)
  }
  return total
}

/** P(admit) for x = z - estimate, never exactly 0 or 1. */
export function pAdmit(x: number, q: readonly number[], sigma: number, params: Params): number {
  const [pMin, pMax] = params.p_clamp
  return Math.min(Math.max(mixtureCdf(x, q, sigma, quadratureOf(params)), pMin), pMax)
}

/** Smallest x with mixtureCdf(x) >= level (100 bisection steps, as in Python). */
export function mixtureQuantile(
  level: number,
  q: readonly number[],
  sigma: number,
  quad: Quadrature,
): number {
  if (sigma === 0) {
    const k = Math.round(level * 100)
    if (Math.abs(level * 100 - k) > 1e-9 || k < 1 || k > q.length) {
      throw new Error(`level ${level} is not one of the stored quantiles`)
    }
    return q[k - 1]!
  }
  const first = quad.nodes[0]!
  const last = quad.nodes[quad.nodes.length - 1]!
  let lo = q[0]! + sigma * first - 1
  let hi = q[q.length - 1]! + sigma * last + 1
  for (let step = 0; step < BISECTION_STEPS; step++) {
    const mid = (lo + hi) / 2
    if (mixtureCdf(mid, q, sigma, quad) >= level) hi = mid
    else lo = mid
  }
  return hi
}

/** Cut-off range: estimate + the lo/hi points of the residual mixture. */
export function interval(
  estimate: number,
  q: readonly number[],
  sigma: number,
  quad: Quadrature,
  lo: number,
  hi: number,
): [number, number] {
  return [
    estimate + mixtureQuantile(lo, q, sigma, quad),
    estimate + mixtureQuantile(hi, q, sigma, quad),
  ]
}

/** First pool present among group|apt|conf, *|apt|conf, *|*|conf, *|*|*. */
export function resolvePool(
  params: Params,
  group: string,
  aptitude: boolean,
  confidence: Confidence,
): { level: string; quantiles: number[] } {
  const apt = aptitude ? 'apt' : 'noapt'
  for (const level of [
    `${group}|${apt}|${confidence}`,
    `*|${apt}|${confidence}`,
    `*|*|${confidence}`,
    '*|*|*',
  ]) {
    const pool = params.pools[level]
    if (pool) return { level, quantiles: pool.quantiles }
  }
  throw new Error(`no residual pool for ${group}|${apt}|${confidence}`)
}
