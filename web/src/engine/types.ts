// Types for the prediction engine and the data it reads (web/public/data, written by
// `uv run python -m ugc_pipeline.export_web` and `ugc_pipeline.backtest`).

/**
 * The six A/L streams, and OTHER: "other relevant subject combinations" (Handbook 2025/26
 * §2.2.8.2), a student whose subjects fit none of the six. A course is shown to a stream only
 * if course_stream.csv allows it (see export_web.py for the one §2.2.8 exception).
 */
export const STREAMS = ['ARTS', 'COMMERCE', 'BIO', 'PHYS', 'ET', 'BST', 'OTHER'] as const
export type Stream = (typeof STREAMS)[number]

export type Medium = 'Sinhala' | 'Tamil' | 'English'

export interface Student {
  district: string
  stream: Stream
  z: number
  medium?: Medium
}

export type Confidence = 'high' | 'medium' | 'low'
export type Method = 'own' | 'f1' | 'f2' | 'f3'
export type Label = 'Safe' | 'Likely' | 'Borderline' | 'Reach' | 'Unlikely'

/** One cut-off series. Change course identity here only. */
export interface SeriesKey {
  course_id: string
  university_id: string
  stream_quota: string | null
  district_id: string
}

// --- courses.json ---------------------------------------------------------------------

export interface CourseSeries {
  stream_quota: string | null
  /** Streams that compete in this series (resolved by the pipeline, incl. *REST*). */
  streams: Stream[]
  stream_group: string
}

export interface Course {
  uni_code: string
  course_code: string
  course_id: string
  university_id: string
  course: string
  university: string
  streams: Stream[]
  series: CourseSeries[]
  has_subject_prerequisite: boolean
  rule_note: string
  eligibility_uncertain: boolean
  aptitude_test: boolean
  all_island_merit: boolean
  media: string[]
  proposed_intake: number | null
  has_history: boolean
  /** A §2.2.8 entry that names no stream: open to every stream, eligibility by A/L subjects. */
  open_to_all_streams: boolean
  source: { academic_year: string; page: number }
}

export interface CoursesData {
  schema: number
  data_version: string
  courses: Course[]
}

// --- series.json ----------------------------------------------------------------------

/** A published cut-off, null for NQC (never 0), "-" when not published that year. */
export type ZCell = number | null | '-'

export type SeriesRow = [
  course_id: string,
  university_id: string,
  stream_quota: string | null,
  district_id: string,
  stream_group: string,
  aptitude: boolean,
  all_island_merit: boolean,
  z: ZCell[],
]

export interface SeriesData {
  schema: number
  data_version: string
  years: string[]
  columns: string[]
  rows: SeriesRow[]
}

// --- districts.json -------------------------------------------------------------------

export interface District {
  id: string
  name_en: string
  ugc_order: number
  is_edd: boolean
}

export interface DistrictsData {
  schema: number
  data_version: string
  districts: District[]
}

// --- params.json ----------------------------------------------------------------------

export interface EstimatorParams {
  key: string
  name: 'naive' | 'median3' | 'ewm' | 'ewm_trend'
  weights: number[]
  damping: number
}

export interface Quadrature {
  nodes: number[]
  weights: number[]
}

/** Back-test numbers for the About page (params.accuracy, written by the back-test). */
export interface Accuracy {
  held_out_year: string
  mae_held_out: number
  cov80_held_out: number
  safe_admitted_tuning: number | null
  safe_admitted_held_out: number | null
  unlikely_admitted_held_out: number | null
  et_shift: Record<string, number | null>
}

export interface Params {
  data_version: string
  generated_at: string
  accuracy: Accuracy
  target_year: string
  estimator: EstimatorParams
  confidence: { high_min_own_years: number; medium_min_own_years: number }
  university_offsets: Record<string, number>
  pools: Record<string, { n: number; quantiles: number[] }>
  p_clamp: [number, number]
  label_thresholds: Record<Exclude<Label, 'Unlikely'>, number>
  stream_shift: {
    enabled: boolean
    sigma: Record<string, number>
    sigma_all: number
    quadrature: Quadrature
  }
}

// --- outputs --------------------------------------------------------------------------

export interface Prediction {
  estimate: number | null
  confidence: Confidence | null
  method: Method | null
  ownYears: number
  reason?: string
  inputs: { year?: string; values?: number[]; universityOffset?: number }
}

/** One preference in the walk: x = z - estimate, its residual pool and sigma_g. */
export interface WalkItem {
  x: number
  quantiles: readonly number[]
  sigma: number
}
