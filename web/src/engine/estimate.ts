// Cut-off estimate for one series: the estimator from params on the series' own history,
// else the fallback chain f1 -> f2 -> f3. A line-by-line port of backtest.Context.
import type {
  Confidence,
  EstimatorParams,
  Params,
  Prediction,
  SeriesData,
  SeriesKey,
  SeriesRow,
  ZCell,
} from './types'

type History = [year: string, z: number][]

interface SeriesInfo {
  key: SeriesKey
  aptitude: boolean
  allIslandMerit: boolean
  streamGroup: string
}

export interface EstimateContext {
  before: string
  own: Map<string, History>
  series: Map<string, SeriesInfo>
  /** First series (by key order) of each course + stream_quota: flags for new offerings. */
  firstSibling: Map<string, SeriesInfo>
  byCuq: Map<string, Map<string, number[]>>
  byCqd: Map<string, Map<string, Map<string, number>>>
  byCourse: Map<string, Map<string, number[]>>
  offsets: Map<string, number>
  /** Published years before `before`, and each series' cells in those years. */
  years: string[]
  cells: Map<string, ZCell[]>
}

const cmp = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0)
const byNumber = (a: number, b: number) => a - b

/** Python's SeriesKey.__str__: course|university|quota|district. */
export function keyString(k: SeriesKey): string {
  return `${k.course_id}|${k.university_id}|${k.stream_quota ?? ''}|${k.district_id}`
}

function median(sorted: readonly number[]): number {
  const n = sorted.length
  const mid = Math.floor(n / 2)
  return n % 2 === 1 ? sorted[mid]! : (sorted[mid - 1]! + sorted[mid]!) / 2
}

function sum(xs: readonly number[]): number {
  let total = 0
  for (const x of xs) total += x
  return total
}

function maxYear(years: Iterable<string>): string {
  let best = ''
  for (const y of years) if (y > best) best = y
  return best
}

function getOrSet<K, V>(map: Map<K, V>, key: K, make: () => V): V {
  let v = map.get(key)
  if (v === undefined) {
    v = make()
    map.set(key, v)
  }
  return v
}

/** Everything published before `before` (the target year); nothing later is kept. */
export function buildContext(data: SeriesData, before: string): EstimateContext {
  const ctx: EstimateContext = {
    before,
    own: new Map(),
    series: new Map(),
    firstSibling: new Map(),
    byCuq: new Map(),
    byCqd: new Map(),
    byCourse: new Map(),
    offsets: new Map(),
    years: data.years.filter((y) => y < before),
    cells: new Map(),
  }
  const rows = [...data.rows].sort((a, b) => cmp(rowSortKey(a), rowSortKey(b)))
  const groups = new Map<string, Map<string, number>>()
  for (const row of rows) {
    const [course, univ, quota, district, group, aptitude, star, zs] = row
    const kept = data.years
      .map((y, i) => [y, zs[i]] as const)
      .filter(([y, z]) => y < before && z !== '-')
    if (kept.length === 0) continue
    const key: SeriesKey = {
      course_id: course,
      university_id: univ,
      stream_quota: quota,
      district_id: district,
    }
    const k = keyString(key)
    const info = { key, aptitude, allIslandMerit: star, streamGroup: group }
    ctx.series.set(k, info)
    ctx.cells.set(k, zs.slice(0, ctx.years.length))
    if (!ctx.firstSibling.has(`${course}|${quota ?? ''}`)) {
      ctx.firstSibling.set(`${course}|${quota ?? ''}`, info)
    }
    const values: History = kept.filter(([, z]) => typeof z === 'number') as History
    ctx.own.set(k, values)
    if (values.length === 0) continue
    // Per-row lookups, hoisted out of the per-year loop (this loop dominates engine start-up).
    const q = quota ?? ''
    const cuq = getOrSet(ctx.byCuq, `${course}|${univ}|${q}`, () => new Map<string, number[]>())
    const cqd = getOrSet(
      getOrSet(
        ctx.byCqd,
        `${course}|${q}|${district}`,
        () => new Map<string, Map<string, number>>(),
      ),
      univ,
      () => new Map<string, number>(),
    )
    const byYear = getOrSet(ctx.byCourse, course, () => new Map<string, number[]>())
    const groupPrefix = `${course}|${q}|${district}|`
    for (const [year, z] of values) {
      getOrSet(cuq, year, () => []).push(z)
      cqd.set(year, z)
      getOrSet(byYear, year, () => []).push(z)
      getOrSet(groups, groupPrefix + year, () => new Map()).set(univ, z)
    }
  }
  const diffs = new Map<string, number[]>()
  for (const byUniv of groups.values()) {
    if (byUniv.size < 2) continue
    for (const [univ, z] of byUniv) {
      const others = [...byUniv]
        .filter(([u]) => u !== univ)
        .map(([, v]) => v)
        .sort(byNumber)
      getOrSet(diffs, univ, () => []).push(z - median(others))
    }
  }
  for (const [univ, d] of diffs) ctx.offsets.set(univ, median([...d].sort(byNumber)))
  return ctx
}

function rowSortKey(r: SeriesRow): string {
  // Python sorts keys as tuples (course, university, quota or "", district)
  return [r[0], r[1], r[2] ?? '', r[3]].join('\u0000')
}

export function universityOffsets(ctx: EstimateContext): Record<string, number> {
  return Object.fromEntries([...ctx.offsets].sort(([a], [b]) => cmp(a, b)))
}

function ewm(values: readonly number[], weights: readonly number[]): number {
  const newestFirst = [...values].reverse()
  const w = weights.slice(0, newestFirst.length)
  const total = sum(w)
  if (total === 0) return newestFirst[0]!
  return sum(w.map((wi, i) => wi * newestFirst[i]!)) / total
}

function slope(points: History): number {
  if (points.length < 2) return 0
  const xs = points.map(([y]) => Number.parseInt(y.slice(0, 4), 10))
  const ys = points.map(([, z]) => z)
  const mx = sum(xs) / xs.length
  const my = sum(ys) / ys.length
  const den = sum(xs.map((x) => (x - mx) ** 2))
  if (den === 0) return 0
  return sum(xs.map((x, i) => (x - mx) * (ys[i]! - my))) / den
}

/** Estimate from a series' own non-NQC values (chronological, all before the target). */
export function ownEstimate(history: History, est: EstimatorParams): number {
  if (history.length === 0) throw new Error('ownEstimate needs at least one value')
  const last = history.slice(-3)
  const values = last.map(([, z]) => z)
  switch (est.name) {
    case 'naive':
      return values[values.length - 1]!
    case 'median3':
      return median([...values].sort(byNumber))
    case 'ewm':
      return ewm(values, est.weights)
    case 'ewm_trend':
      return ewm(values, est.weights) + est.damping * slope(last)
    default:
      throw new Error(`unknown estimator ${String(est.name)}`)
  }
}

export function predict(ctx: EstimateContext, key: SeriesKey, params: Params): Prediction {
  const history = ctx.own.get(keyString(key)) ?? []
  if (history.length > 0) {
    const confidence: Confidence =
      history.length >= params.confidence.high_min_own_years ? 'high' : 'medium'
    return {
      estimate: ownEstimate(history, params.estimator),
      confidence,
      method: 'own',
      ownYears: history.length,
      inputs: {},
    }
  }
  return fallback(ctx, key)
}

function fallback(ctx: EstimateContext, key: SeriesKey): Prediction {
  const quota = key.stream_quota ?? ''
  const cuq = ctx.byCuq.get(`${key.course_id}|${key.university_id}|${quota}`)
  if (cuq) {
    const year = maxYear(cuq.keys())
    const values = [...cuq.get(year)!].sort(byNumber)
    return low(median(values), 'f1', { year, values })
  }
  const cqd = ctx.byCqd.get(`${key.course_id}|${quota}|${key.district_id}`)
  const others = [...(cqd ?? new Map<string, Map<string, number>>())].filter(
    ([u]) => u !== key.university_id,
  )
  if (others.length > 0) {
    const year = maxYear(others.flatMap(([, yz]) => [...yz.keys()]))
    const values = others
      .filter(([, yz]) => yz.has(year))
      .map(([, yz]) => yz.get(year)!)
      .sort(byNumber)
    const offset = ctx.offsets.get(key.university_id) ?? 0
    return low(median(values) + offset, 'f2', { year, values, universityOffset: offset })
  }
  const family = ctx.byCourse.get(key.course_id)
  if (family) {
    const year = maxYear(family.keys())
    const values = [...family.get(year)!].sort(byNumber)
    return low(median(values), 'f3', { year, values })
  }
  return {
    estimate: null,
    confidence: null,
    method: null,
    ownYears: 0,
    reason: 'no cut-off history for this course',
    inputs: {},
  }
}

function low(
  estimate: number,
  method: 'f1' | 'f2' | 'f3',
  inputs: Prediction['inputs'],
): Prediction {
  return { estimate, confidence: 'low', method, ownYears: 0, inputs }
}

/** Pool flags of a series; a new offering takes them from the first series of its course. */
export function seriesFlags(
  ctx: EstimateContext,
  key: SeriesKey,
): { aptitude: boolean; allIslandMerit: boolean; streamGroup: string } {
  const info =
    ctx.series.get(keyString(key)) ??
    ctx.firstSibling.get(`${key.course_id}|${key.stream_quota ?? ''}`)
  if (!info) return { aptitude: false, allIslandMerit: false, streamGroup: 'UNKNOWN' }
  return {
    aptitude: info.aptitude,
    allIslandMerit: info.allIslandMerit,
    streamGroup: info.streamGroup,
  }
}
