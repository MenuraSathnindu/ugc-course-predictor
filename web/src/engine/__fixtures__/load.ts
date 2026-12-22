// Test-only loader: the committed web data and the Python fixtures, typed for the engine.
import coursesJson from '../../../public/data/courses.json'
import districtsJson from '../../../public/data/districts.json'
import paramsJson from '../../../public/data/params.json'
import seriesJson from '../../../public/data/series.json'
import type { CoursesData, DistrictsData, Params, SeriesData } from '../types'
import estimatesJson from './estimates.json'
import goldenJson from './golden.json'
import walksJson from './walks.json'

export const params = paramsJson as unknown as Params
export const seriesData = seriesJson as unknown as SeriesData
export const coursesData = coursesJson as unknown as CoursesData
export const districtsData = districtsJson as unknown as DistrictsData

export interface GoldenCase {
  id: string
  kind: string
  key: {
    course_id: string
    university_id: string
    stream_quota: string | null
    district_id: string
  }
  flags: { aptitude: boolean; all_island_merit: boolean; edd: boolean; stream_group: string }
  prediction: {
    estimate: number
    confidence: 'high' | 'medium' | 'low'
    method: 'own' | 'f1' | 'f2' | 'f3'
    own_years: number
    inputs: { year?: string; values?: number[]; university_offset?: number }
  }
  pool: string
  quantiles: number[]
  sigma: number
  interval80: [number, number]
  interval50: [number, number]
  probes: { z: number; p: number; label: string }[]
}

export interface EstimateRow {
  key: GoldenCase['key']
  estimate: number | null
  confidence: 'high' | 'medium' | 'low' | null
  method: 'own' | 'f1' | 'f2' | 'f3' | null
  own_years: number
  pool?: string
  sigma?: number
}

export interface WalkCourse {
  uni_code: string
  status: 'scored' | 'no_history' | 'not_eligible'
  series_used?: string | null
  estimate?: number
  confidence?: string
  method?: string
  stream_group?: string
  pool?: string
  sigma?: number
  p?: number
  label?: string
  interval80?: [number, number]
  candidates?: { stream_quota: string | null; p: number }[]
}

export interface WalkCase {
  id: string
  student: { district: string; stream: string; z: number; medium: string }
  preferences: string[]
  courses: WalkCourse[]
  slots: { uni_code: string; p: number | null }[]
  none: number
  approximate: boolean
}

export const golden = goldenJson as unknown as { cases: GoldenCase[] }
export const estimates = estimatesJson as unknown as {
  target_year: string
  university_offsets: Record<string, number>
  estimates: EstimateRow[]
}
export const walks = walksJson as unknown as { walks: WalkCase[] }

export function course(uniCode: string) {
  const c = coursesData.courses.find((x) => x.uni_code === uniCode)
  if (!c) throw new Error(`no course ${uniCode}`)
  return c
}

/** |a - b| <= tol, with null/undefined equal only to each other. */
export function near(a: number | null | undefined, b: number | null | undefined, tol = 1e-6) {
  if (a === null || a === undefined || b === null || b === undefined) {
    return (a ?? null) === (b ?? null)
  }
  return Math.abs(a - b) <= tol
}
