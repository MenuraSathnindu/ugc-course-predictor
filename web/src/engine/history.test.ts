import { describe, expect, it } from 'vitest'

import { coursesData, districtsData, params, seriesData } from './__fixtures__/load'
import { createEngine } from './engine'
import { cutoffDistance, pastCutoffs, shortYear } from './history'
import type { SeriesData } from './types'

const engine = createEngine({
  params,
  series: seriesData,
  courses: coursesData,
  districts: districtsData,
})

describe('past cut-offs for a course card', () => {
  it('returns the last five years with value, NQC or not offered', () => {
    const cells = pastCutoffs(
      engine,
      {
        course_id: 'biological-science',
        university_id: 'eastern-university-sri-lanka',
        stream_quota: null,
        district_id: 'kegalle',
      },
      5,
    )
    expect(cells).toEqual([
      { year: '2021/2022', status: 'value', z: 1.1049 },
      { year: '2022/2023', status: 'nqc', z: null },
      { year: '2023/2024', status: 'value', z: 1.1372 },
      { year: '2024/2025', status: 'value', z: 1.1361 },
      { year: '2025/2026', status: 'value', z: 1.245 },
    ])
  })

  it('marks years the series was not published as not offered', () => {
    const data: SeriesData = {
      schema: 1,
      data_version: params.data_version,
      years: ['2023/2024', '2024/2025', '2025/2026'],
      columns: [],
      rows: [['c', 'u', null, 'd', 'BIO', false, false, ['-', null, 1.5]]],
    }
    const small = createEngine({
      params,
      series: data,
      courses: { ...coursesData, courses: [] },
      districts: districtsData,
    })
    const key = { course_id: 'c', university_id: 'u', stream_quota: null, district_id: 'd' }
    expect(pastCutoffs(small, key, 5)).toEqual([
      { year: '2023/2024', status: 'not_offered', z: null },
      { year: '2024/2025', status: 'nqc', z: null },
      { year: '2025/2026', status: 'value', z: 1.5 },
    ])
    const unknown = { ...key, course_id: 'x' }
    expect(pastCutoffs(small, unknown, 2).map((c) => c.status)).toEqual([
      'not_offered',
      'not_offered',
    ])
  })

  it('never includes the target year or later', () => {
    const years = pastCutoffs(
      engine,
      {
        course_id: 'medicine',
        university_id: 'university-of-colombo',
        stream_quota: null,
        district_id: 'colombo',
      },
      20,
    ).map((c) => c.year)
    expect(years.every((y) => y < params.target_year)).toBe(true)
    expect(years.at(-1)).toBe('2025/2026')
  })
})

describe('distance to the last published cut-off', () => {
  it('is z minus the cut-off, signed, for a published value', () => {
    expect(cutoffDistance(1.3, { year: '2025/2026', status: 'value', z: 1.18 })).toBeCloseTo(
      0.12,
      12,
    )
    expect(cutoffDistance(1.1, { year: '2025/2026', status: 'value', z: 1.18 })).toBeCloseTo(
      -0.08,
      12,
    )
  })
  it('is null for NQC or not offered (never a 0 stand-in)', () => {
    expect(cutoffDistance(1.3, { year: '2025/2026', status: 'nqc', z: null })).toBeNull()
    expect(cutoffDistance(1.3, { year: '2025/2026', status: 'not_offered', z: null })).toBeNull()
  })
  it('formats academic years as 2025/26', () => {
    expect(shortYear('2025/2026')).toBe('2025/26')
    expect(shortYear('2026/2027')).toBe('2026/27')
  })
})
