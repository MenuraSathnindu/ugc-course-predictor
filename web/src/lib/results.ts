// Results list for the UI: one prediction per eligible course (from the engine), grouped,
// sorted and filtered. No probability maths here: p, labels and ranges come from the engine.
import {
  cutoffDistance,
  pastCutoffs,
  predictCourse,
  type Course,
  type CoursePrediction,
  type Engine,
  type Label,
  type PastCutoff,
  type Student,
} from '@/engine'

export const HISTORY_YEARS = 5
export const LABELS: readonly Label[] = ['Safe', 'Likely', 'Borderline', 'Reach', 'Unlikely']

export interface ResultItem {
  course: Course
  prediction: CoursePrediction
  /** The last HISTORY_YEARS published years of the series used, oldest first. */
  history: PastCutoff[]
  /** The latest year before the target year (2025/26), or null without history. */
  lastCutoff: PastCutoff | null
  /** z minus the latest cut-off; null when that year had no published value. */
  distance: number | null
}

export interface Results {
  /** Safe to Reach, highest p first. */
  scored: ResultItem[]
  /** Unlikely, highest p first: shown in a collapsed section, never dropped. */
  unlikely: ResultItem[]
  /** Eligible courses without any estimate. */
  noHistory: ResultItem[]
  total: number
}

const byP = (a: ResultItem, b: ResultItem) =>
  (b.prediction.p ?? 0) - (a.prediction.p ?? 0) ||
  a.course.uni_code.localeCompare(b.course.uni_code)

export function buildResults(engine: Engine, student: Student): Results {
  const scored: ResultItem[] = []
  const unlikely: ResultItem[] = []
  const noHistory: ResultItem[] = []
  for (const course of engine.courses.values()) {
    const prediction = predictCourse(engine, course, student)
    if (prediction.status === 'not_eligible') continue
    const history = pastCutoffs(
      engine,
      {
        course_id: course.course_id,
        university_id: course.university_id,
        stream_quota: prediction.seriesUsed,
        district_id: student.district,
      },
      HISTORY_YEARS,
    )
    const lastCutoff = history.at(-1) ?? null
    const item: ResultItem = {
      course,
      prediction,
      history,
      lastCutoff,
      distance: lastCutoff ? cutoffDistance(student.z, lastCutoff) : null,
    }
    if (prediction.status !== 'scored' || prediction.p === null) noHistory.push(item)
    else if (prediction.label === 'Unlikely') unlikely.push(item)
    else scored.push(item)
  }
  scored.sort(byP)
  unlikely.sort(byP)
  noHistory.sort((a, b) => a.course.course.localeCompare(b.course.course))
  return { scored, unlikely, noHistory, total: scored.length + unlikely.length + noHistory.length }
}

export interface Filters {
  labels: Label[]
  university: string | null
  /** 3-digit course code */
  family: string | null
  query: string
}

export const NO_FILTERS: Filters = { labels: [], university: null, family: null, query: '' }

export function hasFilters(f: Filters): boolean {
  return f.labels.length > 0 || f.university !== null || f.family !== null || f.query.trim() !== ''
}

function matchesOthers(item: ResultItem, f: Filters): boolean {
  const c = item.course
  if (f.university !== null && c.university_id !== f.university) return false
  if (f.family !== null && c.course_code !== f.family) return false
  const q = f.query.trim().toLowerCase()
  if (q === '') return true
  return (
    c.course.toLowerCase().includes(q) ||
    c.university.toLowerCase().includes(q) ||
    c.uni_code.toLowerCase() === q
  )
}

function matchesLabel(item: ResultItem, f: Filters): boolean {
  return (
    f.labels.length === 0 ||
    (item.prediction.label !== null && f.labels.includes(item.prediction.label))
  )
}

/** Courses without a label (no history) only show when no label is selected. */
export function applyFilters(r: Results, f: Filters): Results {
  const keep = (x: ResultItem) => matchesOthers(x, f) && matchesLabel(x, f)
  return {
    scored: r.scored.filter(keep),
    unlikely: r.unlikely.filter(keep),
    noHistory: f.labels.length > 0 ? [] : r.noHistory.filter((x) => matchesOthers(x, f)),
    total: r.total,
  }
}

/** Courses per label among those matching the other filters. */
export function labelCounts(r: Results, f: Filters = NO_FILTERS): Record<Label, number> {
  const counts: Record<Label, number> = { Safe: 0, Likely: 0, Borderline: 0, Reach: 0, Unlikely: 0 }
  for (const x of [...r.scored, ...r.unlikely]) {
    if (x.prediction.label !== null && matchesOthers(x, f)) counts[x.prediction.label] += 1
  }
  return counts
}

export function shownCount(r: Results): number {
  return r.scored.length + r.unlikely.length + r.noHistory.length
}

export interface Option {
  value: string
  label: string
}

/** Universities and course families (3-digit code, named by its shortest course name). */
export function filterOptions(r: Results): { universities: Option[]; families: Option[] } {
  const universities = new Map<string, string>()
  const families = new Map<string, string>()
  for (const { course: c } of [...r.scored, ...r.unlikely, ...r.noHistory]) {
    universities.set(c.university_id, c.university)
    const name = families.get(c.course_code)
    if (name === undefined || c.course.length < name.length) families.set(c.course_code, c.course)
  }
  const sorted = (m: Map<string, string>) =>
    [...m]
      .map(([value, label]) => ({ value, label }))
      .sort((a, b) => a.label.localeCompare(b.label))
  return { universities: sorted(universities), families: sorted(families) }
}
