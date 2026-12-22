// Past published cut-offs of one series, for the course card's sparkline and table.
import type { Engine } from './engine'
import { keyString } from './estimate'
import type { SeriesKey, ZCell } from './types'

export type PastStatus = 'value' | 'nqc' | 'not_offered'

export interface PastCutoff {
  year: string
  status: PastStatus
  /** Published cut-off; null for NQC (never 0) and for years the course was not offered. */
  z: number | null
}

/** The last `count` published years before the target year, oldest first. */
export function pastCutoffs(engine: Engine, key: SeriesKey, count: number): PastCutoff[] {
  const { years, cells } = engine.ctx
  const row = cells.get(keyString(key))
  const start = Math.max(0, years.length - count)
  return years.slice(start).map((year, i) => {
    const raw = row?.[start + i]
    const cell: ZCell = raw === undefined ? '-' : raw // null is NQC, kept
    if (cell === '-') return { year, status: 'not_offered', z: null }
    if (cell === null) return { year, status: 'nqc', z: null }
    return { year, status: 'value', z: cell }
  })
}

/** z minus a published cut-off (positive = above); null when there was no cut-off. */
export function cutoffDistance(z: number, cutoff: PastCutoff): number | null {
  return cutoff.status === 'value' && cutoff.z !== null ? z - cutoff.z : null
}

/** "2025/2026" -> "2025/26" */
export function shortYear(year: string): string {
  const [a, b] = year.split('/')
  return b ? `${a}/${b.slice(-2)}` : year
}
