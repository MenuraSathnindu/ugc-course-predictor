import type { Course, Student } from './types'

export const NOTE_KEYS = [
  'aptitudeTest',
  'subjectPrerequisite',
  'allIslandMerit',
  'lowConfidence',
  'eligibilityUncertain',
  'etTrend',
  'medium',
] as const
export type NoteKey = (typeof NOTE_KEYS)[number]

export interface Note {
  key: NoteKey
  /** i18n key in locales/<lang>/common.json */
  i18nKey: `notes.${NoteKey}`
  values?: { medium: string }
}

/**
 * Stream groups whose cut-offs are trending: Engineering Technology rose ~0.15 in each of
 * 2024/25 and 2025/26 (data/reports/backtest.md), so last year's value may be low.
 */
export const TREND_CAUTION_GROUPS: readonly string[] = ['ET']

function note(key: NoteKey, values?: { medium: string }): Note {
  return values ? { key, i18nKey: `notes.${key}`, values } : { key, i18nKey: `notes.${key}` }
}

/** Per-prediction flags, in display order. */
export function notesFor(
  course: Course,
  student: Student,
  prediction: { confidence: string | null; streamGroup: string | null },
): Note[] {
  const out: Note[] = []
  if (course.aptitude_test) out.push(note('aptitudeTest'))
  if (course.has_subject_prerequisite || course.open_to_all_streams) {
    out.push(note('subjectPrerequisite'))
  }
  if (course.all_island_merit) out.push(note('allIslandMerit'))
  if (prediction.confidence === 'low') out.push(note('lowConfidence'))
  if (course.eligibility_uncertain) out.push(note('eligibilityUncertain'))
  if (prediction.streamGroup !== null && TREND_CAUTION_GROUPS.includes(prediction.streamGroup)) {
    out.push(note('etTrend'))
  }
  if (student.medium && course.media.length > 0 && !course.media.includes(student.medium)) {
    out.push(note('medium', { medium: course.media.join(', ') }))
  }
  return out
}
