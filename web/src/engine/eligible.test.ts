import { describe, expect, it } from 'vitest'

import { course, coursesData, districtsData, params, seriesData } from './__fixtures__/load'
import { eligibility } from './eligible'
import { createEngine, predictCourse } from './engine'
import { STREAMS, type Course, type Stream, type Student } from './types'

const engine = createEngine({
  params,
  series: seriesData,
  courses: coursesData,
  districts: districtsData,
})

function student(stream: Stream, z = 1.5, district = 'colombo'): Student {
  return { district, stream, z }
}

describe('eligibility by stream (course_stream + stream_quota_series)', () => {
  it('Management Studies (TV) shows for a Bio student via series B (any combination)', () => {
    const e = eligibility(course('022R'), 'BIO')
    expect(e.shown).toBe(true)
    expect(e.series.map((s) => s.stream_quota)).toEqual(['ANY'])
    const p = predictCourse(engine, course('022R'), student('BIO'))
    expect(p.status).toBe('scored')
    expect(p.seriesUsed).toBe('ANY')
  })

  it('a Commerce student competes in both TV series and gets the higher p', () => {
    const p = predictCourse(engine, course('022R'), student('COMMERCE', 1.25))
    expect(p.candidates.map((c) => c.stream_quota).sort()).toEqual(['ANY', 'COMMERCE'])
    const best = Math.max(...p.candidates.map((c) => c.p))
    expect(p.p).toBe(best)
    expect(p.candidates.find((c) => c.stream_quota === p.seriesUsed)!.p).toBe(best)
  })

  it("MIT's Bio series is not used for a Phys student", () => {
    const e = eligibility(course('027D'), 'PHYS')
    expect(e.series.map((s) => s.stream_quota)).toEqual(['OTHER'])
    const p = predictCourse(engine, course('027D'), student('PHYS'))
    expect(p.seriesUsed).toBe('OTHER')
    expect(p.candidates.map((c) => c.stream_quota)).toEqual(['OTHER'])
  })

  it('029 shows for every stream, with the subject-prerequisite note', () => {
    for (const s of STREAMS) {
      expect(eligibility(course('029W'), s).shown).toBe(true)
      const p = predictCourse(engine, course('029W'), student(s))
      expect(p.notes.map((n) => n.key)).toContain('subjectPrerequisite')
    }
  })

  it('students choose one of the six A/L streams or "other subject combination" (§2.2.8.2)', () => {
    expect([...STREAMS]).toEqual(['ARTS', 'COMMERCE', 'BIO', 'PHYS', 'ET', 'BST', 'OTHER'])
  })

  it('an Arts student never sees 107 (Food Business Management, §2.2.8.30)', () => {
    expect(eligibility(course('107L'), 'ARTS').shown).toBe(false)
    expect(predictCourse(engine, course('107L'), student('ARTS')).status).toBe('not_eligible')
  })

  it('a Commerce student sees 022 (Management Studies (TV))', () => {
    expect(eligibility(course('022R'), 'COMMERCE').shown).toBe(true)
    expect(predictCourse(engine, course('022R'), student('COMMERCE')).status).toBe('scored')
  })

  it('a 2.2.8 course that names streams is shown only to those streams', () => {
    // §2.2.8.15: "any three subjects in the Commerce Stream or Biological Science Stream or
    // Physical Science Stream"
    const shown = STREAMS.filter((s) => eligibility(course('066U'), s).shown)
    expect(shown).toEqual(['COMMERCE', 'BIO', 'PHYS', 'OTHER'])
    expect(predictCourse(engine, course('066U'), student('ARTS')).status).toBe('not_eligible')
    const gis = STREAMS.filter((s) => eligibility(course('142F'), s).shown)
    expect(gis).toEqual(['ARTS', 'BIO', 'PHYS', 'OTHER'])
  })

  it('an "other subject combination" student sees only courses that allow OTHER', () => {
    for (const code of ['026G', '025A', '066U', '029W', '027D']) {
      expect(eligibility(course(code), 'OTHER').shown).toBe(true)
    }
    for (const code of ['001A', '012T', '019A', '118D', '107L']) {
      expect(eligibility(course(code), 'OTHER').shown).toBe(false)
    }
    // MIT: "the remaining will be selected from other relevant subject combinations"
    expect(predictCourse(engine, course('027D'), student('OTHER')).seriesUsed).toBe('OTHER')
  })

  it('a 2.2.8 course that names no stream (any three subjects) shows to all, no subject note', () => {
    for (const s of STREAMS) {
      expect(eligibility(course('081E'), s).shown).toBe(true)
      const p = predictCourse(engine, course('081E'), student(s))
      expect(p.notes.map((n) => n.key)).not.toContain('subjectPrerequisite')
    }
  })

  it('Handbook 2.2.8 courses (e.g. IT, Law) show for every stream with the subject note', () => {
    for (const code of ['026G', '025A', '011G']) {
      for (const s of STREAMS) {
        expect(eligibility(course(code), s).shown).toBe(true)
        const p = predictCourse(engine, course(code), student(s))
        expect(p.notes.map((n) => n.key)).toContain('subjectPrerequisite')
      }
    }
  })

  it('118 shows for BIO and PHYS only', () => {
    const shown = STREAMS.filter((s) => eligibility(course('118D'), s).shown)
    expect(shown).toEqual(['BIO', 'PHYS'])
    expect(predictCourse(engine, course('118D'), student('ARTS')).status).toBe('not_eligible')
  })

  it('eligibility-uncertain courses are shown to every stream with a warning, never hidden', () => {
    const uncertain: Course = { ...course('118D'), eligibility_uncertain: true }
    for (const s of STREAMS) {
      const e = eligibility(uncertain, s)
      expect(e.shown).toBe(true)
      expect(e.uncertain).toBe(true)
      const p = predictCourse(engine, uncertain, student(s))
      expect(p.status).toBe('scored')
      expect(p.notes.map((n) => n.key)).toContain('eligibilityUncertain')
    }
  })

  it('a course without history or usable fallback is shown with status no_history', () => {
    const fresh: Course = {
      ...course('141D'),
      course_id: 'no-such-course',
      has_history: false,
    }
    const p = predictCourse(engine, fresh, student('PHYS'))
    expect(p.status).toBe('no_history')
    expect(p.p).toBeNull()
    expect(p.reason).toBeTruthy()
  })
})

describe('engine data', () => {
  it('refuses data from another data_version', () => {
    expect(() =>
      createEngine({
        params,
        series: { ...seriesData, data_version: 'sha256:other' },
        courses: coursesData,
        districts: districtsData,
      }),
    ).toThrow(/data_version/)
  })
  it('scores every 2025/26 course for an eligible student', () => {
    for (const c of coursesData.courses) {
      const p = predictCourse(engine, c, student(c.streams[0]!, 1.2, 'kandy'))
      expect({ uni: c.uni_code, status: p.status, inOpenUnit: p.p! > 0 && p.p! < 1 }).toEqual({
        uni: c.uni_code,
        status: 'scored',
        inOpenUnit: true,
      })
    }
  })
})
