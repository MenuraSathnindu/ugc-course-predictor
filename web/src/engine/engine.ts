// Prediction for one course: eligibility, the series the student competes in, estimate,
// P(admit), label, ranges and notes. Pure: build the engine once from the loaded data.
import { eligibility } from './eligible'
import { buildContext, predict, seriesFlags, type EstimateContext } from './estimate'
import { labelFor } from './labels'
import { notesFor, type Note } from './notes'
import { interval, pAdmit, quadratureOf, resolvePool, sigmaFor } from './probability'
import type {
  Confidence,
  Course,
  CoursesData,
  DistrictsData,
  Label,
  Method,
  Params,
  Quadrature,
  SeriesData,
  Student,
  WalkItem,
} from './types'

export interface Engine {
  params: Params
  ctx: EstimateContext
  quad: Quadrature
  courses: Map<string, Course>
}

export interface EngineInputs {
  params: Params
  series: SeriesData
  courses: CoursesData
  districts: DistrictsData
}

/** Index the data once. All files must come from the same pipeline run (data_version). */
export function createEngine(inputs: EngineInputs): Engine {
  const version = inputs.params.data_version
  for (const [name, doc] of [
    ['series', inputs.series],
    ['courses', inputs.courses],
    ['districts', inputs.districts],
  ] as const) {
    if (doc.data_version !== version) {
      throw new Error(`${name}.json data_version ${doc.data_version} != params ${version}`)
    }
  }
  return {
    params: inputs.params,
    ctx: buildContext(inputs.series, inputs.params.target_year),
    quad: quadratureOf(inputs.params),
    courses: new Map(inputs.courses.courses.map((c) => [c.uni_code, c])),
  }
}

export type CourseStatus = 'scored' | 'no_history' | 'not_eligible'

export interface Candidate {
  stream_quota: string | null
  p: number
}

export interface CoursePrediction {
  uniCode: string
  status: CourseStatus
  /** stream_quota of the series the probability comes from (null if not split). */
  seriesUsed: string | null
  estimate: number | null
  confidence: Confidence | null
  method: Method | null
  streamGroup: string | null
  pool: string | null
  sigma: number | null
  /** Clamped to params.p_clamp: never 0 or 1. */
  p: number | null
  label: Label | null
  interval80: [number, number] | null
  interval50: [number, number] | null
  /** Every series the student competes in, with its p. */
  candidates: Candidate[]
  notes: Note[]
  reason?: string
  /** Inputs for the preference walk (null when not scored). */
  walkItem: WalkItem | null
}

function unscored(
  uniCode: string,
  status: CourseStatus,
  notes: Note[],
  reason: string,
): CoursePrediction {
  return {
    uniCode,
    status,
    seriesUsed: null,
    estimate: null,
    confidence: null,
    method: null,
    streamGroup: null,
    pool: null,
    sigma: null,
    p: null,
    label: null,
    interval80: null,
    interval50: null,
    candidates: [],
    notes,
    reason,
    walkItem: null,
  }
}

interface Scored {
  quota: string | null
  estimate: number
  confidence: Confidence
  method: Method
  group: string
  pool: string
  quantiles: number[]
  sigma: number
  x: number
  p: number
}

export function predictCourse(engine: Engine, course: Course, student: Student): CoursePrediction {
  const { params, ctx, quad } = engine
  const e = eligibility(course, student.stream)
  if (!e.shown) return unscored(course.uni_code, 'not_eligible', [], 'not eligible for this stream')
  const scored: Scored[] = []
  let reason = 'no cut-off history for this course'
  for (const s of e.series) {
    const key = {
      course_id: course.course_id,
      university_id: course.university_id,
      stream_quota: s.stream_quota,
      district_id: student.district,
    }
    const pred = predict(ctx, key, params)
    if (pred.estimate === null || pred.confidence === null || pred.method === null) {
      reason = pred.reason ?? reason
      continue
    }
    const flags = seriesFlags(ctx, key)
    const pool = resolvePool(params, flags.streamGroup, flags.aptitude, pred.confidence)
    const sigma = sigmaFor(flags.streamGroup, params)
    const x = student.z - pred.estimate
    scored.push({
      quota: s.stream_quota,
      estimate: pred.estimate,
      confidence: pred.confidence,
      method: pred.method,
      group: flags.streamGroup,
      pool: pool.level,
      quantiles: pool.quantiles,
      sigma,
      x,
      p: pAdmit(x, pool.quantiles, sigma, params),
    })
  }
  if (scored.length === 0) {
    const notes = notesFor(course, student, { confidence: null, streamGroup: null })
    return unscored(course.uni_code, 'no_history', notes, reason)
  }
  // the series with the higher p; on a tie the first (same as the Python reference)
  let best = scored[0]!
  for (const c of scored.slice(1)) if (c.p > best.p) best = c
  return {
    uniCode: course.uni_code,
    status: 'scored',
    seriesUsed: best.quota,
    estimate: best.estimate,
    confidence: best.confidence,
    method: best.method,
    streamGroup: best.group,
    pool: best.pool,
    sigma: best.sigma,
    p: best.p,
    label: labelFor(best.p, params.label_thresholds),
    interval80: interval(best.estimate, best.quantiles, best.sigma, quad, 0.1, 0.9),
    interval50: interval(best.estimate, best.quantiles, best.sigma, quad, 0.25, 0.75),
    candidates: scored.map((c) => ({ stream_quota: c.quota, p: c.p })),
    notes: notesFor(course, student, { confidence: best.confidence, streamGroup: best.group }),
    walkItem: { x: best.x, quantiles: best.quantiles, sigma: best.sigma },
  }
}
