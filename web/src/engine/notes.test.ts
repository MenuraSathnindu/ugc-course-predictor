import { describe, expect, it } from 'vitest'

import en from '../i18n/locales/en/common.json'
import { course } from './__fixtures__/load'
import { NOTE_KEYS, notesFor } from './notes'
import type { Course, Student } from './types'

const bio: Student = { district: 'colombo', stream: 'BIO', z: 1.5 }
const scored = { confidence: 'high', streamGroup: 'BIO' } as const
// a real course with every flag off; each test switches one on
const plain: Course = {
  ...course('006A'),
  has_subject_prerequisite: false,
  aptitude_test: false,
  all_island_merit: false,
  eligibility_uncertain: false,
  open_to_all_streams: false,
  media: [],
}

function keys(c: Course, s: Student, p: { confidence: string | null; streamGroup: string | null }) {
  return notesFor(c, s, p).map((n) => n.key)
}

describe('notes', () => {
  it('every note has an i18n string', () => {
    for (const key of NOTE_KEYS) {
      expect((en.notes as Record<string, string>)[key]).toBeTruthy()
    }
    expect(notesFor(course('020S'), bio, scored)[0]!.i18nKey).toBe('notes.aptitudeTest')
  })
  it('a course with no flags has no notes', () => {
    expect(keys(plain, bio, scored)).toEqual([])
  })
  it('flags aptitude tests, subject prerequisites and all-island merit', () => {
    expect(keys({ ...plain, aptitude_test: true }, bio, scored)).toEqual(['aptitudeTest'])
    expect(keys({ ...plain, has_subject_prerequisite: true }, bio, scored)).toEqual([
      'subjectPrerequisite',
    ])
    expect(keys({ ...plain, all_island_merit: true }, bio, scored)).toEqual(['allIslandMerit'])
    // a Handbook 2.2.8 course: open to every stream, eligibility decided by subjects
    expect(keys({ ...plain, open_to_all_streams: true }, bio, scored)).toEqual([
      'subjectPrerequisite',
    ])
    expect(keys(course('020S'), bio, scored)).toEqual([
      'aptitudeTest',
      'subjectPrerequisite',
      'allIslandMerit',
    ])
  })
  it('flags low confidence and uncertain eligibility', () => {
    expect(keys(plain, bio, { confidence: 'low', streamGroup: 'BIO' })).toEqual(['lowConfidence'])
    expect(keys({ ...plain, eligibility_uncertain: true }, bio, scored)).toEqual([
      'eligibilityUncertain',
    ])
  })
  it('cautions about the ET upward trend for ET-group estimates', () => {
    expect(keys(plain, bio, { confidence: 'high', streamGroup: 'ET' })).toEqual(['etTrend'])
    expect(keys(plain, bio, { confidence: null, streamGroup: null })).toEqual([])
  })
  it('adds a medium note only when the medium is known and differs, never hiding the course', () => {
    const english: Course = { ...plain, media: ['English'] }
    const tamil: Student = { ...bio, medium: 'Tamil' }
    const n = notesFor(english, tamil, scored)
    expect(n).toEqual([{ key: 'medium', i18nKey: 'notes.medium', values: { medium: 'English' } }])
    expect(keys(english, { ...bio, medium: 'English' }, scored)).toEqual([])
    expect(keys(english, bio, scored)).toEqual([])
    expect(keys(plain, tamil, scored)).toEqual([])
    const both: Course = { ...plain, media: ['Sinhala', 'English'] }
    expect(notesFor(both, tamil, scored)[0]!.values).toEqual({ medium: 'Sinhala, English' })
  })
})
