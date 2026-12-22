import { beforeAll, describe, expect, it } from 'vitest'

import { predictCourse, type Engine, type Student } from '@/engine'
import { coursesData } from '@/engine/__fixtures__/load'
import { loadTestData } from '@/test/appData'

import { applyFilters, buildResults, labelCounts, NO_FILTERS } from './results'

let engine: Engine
const phys: Student = { district: 'colombo', stream: 'PHYS', z: 1.6 }

beforeAll(() => {
  engine = loadTestData()
})

describe('buildResults', () => {
  it('splits eligible courses into Safe-Reach, Unlikely and no history, never hiding any', () => {
    const r = buildResults(engine, phys)
    const shown = coursesData.courses.filter(
      (c) => predictCourse(engine, c, phys).status !== 'not_eligible',
    )
    expect(r.scored.length + r.unlikely.length + r.noHistory.length).toBe(shown.length)
    expect(r.total).toBe(shown.length)
    expect(r.scored.every((x) => x.prediction.label !== 'Unlikely')).toBe(true)
    expect(r.unlikely.every((x) => x.prediction.label === 'Unlikely')).toBe(true)
  })

  it('sorts by probability, highest first', () => {
    const r = buildResults(engine, phys)
    const ps = r.scored.map((x) => x.prediction.p!)
    expect(ps).toEqual([...ps].sort((a, b) => b - a))
  })

  it('carries the 2025/26 cut-off for the series used and the signed distance', () => {
    const r = buildResults(engine, phys)
    const withValue = r.scored.find((x) => x.lastCutoff?.status === 'value')!
    expect(withValue.lastCutoff!.year).toBe('2025/2026')
    expect(withValue.distance).toBeCloseTo(1.6 - withValue.lastCutoff!.z!, 12)
    expect(withValue.history).toHaveLength(5)
  })

  it('puts a course without any estimate in the no-history section', () => {
    const fake = { ...coursesData.courses[0]!, uni_code: '999Z', course_id: 'no-such-course' }
    const e = loadTestData({ ...coursesData, courses: [...coursesData.courses, fake] })
    const r = buildResults(e, { district: 'colombo', stream: 'BIO', z: 1.6 })
    expect(r.noHistory.map((x) => x.course.uni_code)).toEqual(['999Z'])
    engine = loadTestData()
  })
})

describe('filters', () => {
  it('filters by label, university, course family and search, with counts', () => {
    const r = buildResults(engine, phys)
    const counts = labelCounts(r)
    const all = r.scored.length + r.unlikely.length
    expect(Object.values(counts).reduce((a, b) => a + b, 0)).toBe(all)

    const likely = applyFilters(r, { ...NO_FILTERS, labels: ['Likely'] })
    expect(likely.scored.every((x) => x.prediction.label === 'Likely')).toBe(true)
    expect(likely.unlikely).toEqual([])

    const moratuwa = applyFilters(r, { ...NO_FILTERS, university: 'university-of-moratuwa' })
    const rows = [...moratuwa.scored, ...moratuwa.unlikely, ...moratuwa.noHistory]
    expect(rows.length).toBeGreaterThan(0)
    expect(rows.every((x) => x.course.university_id === 'university-of-moratuwa')).toBe(true)

    const eng = applyFilters(r, { ...NO_FILTERS, family: '008' })
    expect([...eng.scored, ...eng.unlikely].every((x) => x.course.course_code === '008')).toBe(true)

    const search = applyFilters(r, { ...NO_FILTERS, query: 'computer sci' })
    const found = [...search.scored, ...search.unlikely]
    expect(found.length).toBeGreaterThan(0)
    expect(found.every((x) => /computer sci/i.test(x.course.course))).toBe(true)
    expect(
      applyFilters(r, { ...NO_FILTERS, query: '012T' }).scored.length +
        applyFilters(r, { ...NO_FILTERS, query: '012T' }).unlikely.length,
    ).toBe(1)
  })
})
