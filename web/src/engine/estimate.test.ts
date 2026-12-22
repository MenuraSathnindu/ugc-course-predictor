import { describe, expect, it } from 'vitest'

import { buildContext, keyString, ownEstimate, predict } from './estimate'
import { params } from './__fixtures__/load'
import type { EstimatorParams, SeriesData } from './types'

const naive: EstimatorParams = {
  key: 'naive',
  name: 'naive',
  weights: [0.5, 0.3, 0.2],
  damping: 0.5,
}

function data(rows: SeriesData['rows'], years: string[]): SeriesData {
  return { schema: 1, data_version: 'test', years, columns: [], rows }
}

const YEARS = ['2022/2023', '2023/2024', '2024/2025', '2025/2026']

describe('own estimators (same as backtest.own_estimate)', () => {
  const h: [string, number][] = [
    ['2022/2023', 1.0],
    ['2023/2024', 1.2],
    ['2024/2025', 1.1],
    ['2025/2026', 1.4],
  ]
  it('naive is the last value', () => {
    expect(ownEstimate(h, naive)).toBe(1.4)
  })
  it('median3 is the median of the last three', () => {
    expect(ownEstimate(h, { ...naive, name: 'median3' })).toBe(1.2)
    expect(ownEstimate(h.slice(0, 2), { ...naive, name: 'median3' })).toBeCloseTo(1.1, 12)
  })
  it('ewm weights the newest first and renormalises when shorter', () => {
    expect(ownEstimate(h, { ...naive, name: 'ewm' })).toBeCloseTo(
      0.5 * 1.4 + 0.3 * 1.1 + 0.2 * 1.2,
      12,
    )
    expect(ownEstimate(h.slice(0, 2), { ...naive, name: 'ewm' })).toBeCloseTo(
      (0.5 * 1.2 + 0.3 * 1.0) / 0.8,
      12,
    )
    expect(ownEstimate(h.slice(0, 1), { ...naive, name: 'ewm', weights: [0, 0, 0] })).toBe(1.0)
  })
  it('ewm_trend adds damping times the slope against the exam start year', () => {
    const e = ownEstimate(h, { ...naive, name: 'ewm_trend', damping: 0.5 })
    expect(e).toBeCloseTo(0.5 * 1.4 + 0.3 * 1.1 + 0.2 * 1.2 + 0.5 * 0.1, 12)
    expect(ownEstimate(h.slice(0, 1), { ...naive, name: 'ewm_trend' })).toBe(1.0)
  })
  it('rejects an empty history and an unknown estimator', () => {
    expect(() => ownEstimate([], naive)).toThrow(/at least one value/)
    expect(() => ownEstimate(h, { ...naive, name: 'magic' as 'naive' })).toThrow(
      /unknown estimator/,
    )
  })
})

describe('predict: history, NQC and fallbacks', () => {
  const rows: SeriesData['rows'] = [
    ['c', 'u1', null, 'd1', 'BIO', false, false, [1.0, null, 1.2, 1.3]],
    ['c', 'u1', null, 'd2', 'BIO', false, false, [null, null, null, null]],
    ['c', 'u2', null, 'd2', 'BIO', false, false, ['-', 0.9, 1.0, 1.1]],
    ['c', 'u2', null, 'd1', 'BIO', false, false, ['-', '-', 1.0, null]],
    ['c', 'u3', null, 'd3', 'BIO', true, false, ['-', '-', '-', null]],
  ]
  const ctx = buildContext(data(rows, YEARS), '2026/2027')

  it('NQC is never a value; confidence high from 3 own values', () => {
    const p = predict(
      ctx,
      { course_id: 'c', university_id: 'u1', stream_quota: null, district_id: 'd1' },
      params,
    )
    expect(p).toMatchObject({ estimate: 1.3, confidence: 'high', method: 'own', ownYears: 3 })
  })
  it('medium with 1-2 own values', () => {
    const p = predict(
      ctx,
      { course_id: 'c', university_id: 'u2', stream_quota: null, district_id: 'd1' },
      params,
    )
    expect(p).toMatchObject({ estimate: 1.0, confidence: 'medium', ownYears: 1 })
  })
  it('f1: an NQC-only series uses the median over the districts of its latest year', () => {
    const p = predict(
      ctx,
      { course_id: 'c', university_id: 'u1', stream_quota: null, district_id: 'd2' },
      params,
    )
    expect(p).toMatchObject({ estimate: 1.3, confidence: 'low', method: 'f1', ownYears: 0 })
    expect(p.inputs.year).toBe('2025/2026')
  })
  it('f2: other universities in the district plus the university offset', () => {
    const p = predict(
      ctx,
      { course_id: 'c', university_id: 'u3', stream_quota: null, district_id: 'd2' },
      params,
    )
    expect(p.method).toBe('f2')
    expect(p.estimate).toBeCloseTo(1.1 + (p.inputs.universityOffset ?? 0), 12)
  })
  it('f3: the course family median when nothing closer exists', () => {
    const p = predict(
      ctx,
      { course_id: 'c', university_id: 'u3', stream_quota: null, district_id: 'd3' },
      params,
    )
    expect(p.method).toBe('f3')
    expect(p.estimate).toBeCloseTo((1.1 + 1.3) / 2, 12)
  })
  it('no history at all returns null with a reason, never 0', () => {
    const p = predict(
      ctx,
      { course_id: 'x', university_id: 'u1', stream_quota: null, district_id: 'd1' },
      params,
    )
    expect(p.estimate).toBeNull()
    expect(p.reason).toMatch(/history/)
  })
  it('keeps nothing from the target year or later', () => {
    const early = buildContext(data(rows, YEARS), '2025/2026')
    const p = predict(
      early,
      { course_id: 'c', university_id: 'u1', stream_quota: null, district_id: 'd1' },
      params,
    )
    expect(p.estimate).toBe(1.2)
  })
  it('keys print like Python SeriesKey', () => {
    expect(
      keyString({ course_id: 'c', university_id: 'u', stream_quota: null, district_id: 'd' }),
    ).toBe('c|u||d')
  })
})
