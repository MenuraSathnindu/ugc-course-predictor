// Pure prediction engine: no I/O, no React, no store. Load the JSON in the app and pass it in.
export * from './types'
export {
  buildContext,
  keyString,
  ownEstimate,
  predict,
  seriesFlags,
  universityOffsets,
} from './estimate'
export type { EstimateContext } from './estimate'
export {
  cdfRaw,
  interval,
  mixtureCdf,
  mixtureQuantile,
  pAdmit,
  quadratureOf,
  resolvePool,
  sigmaFor,
} from './probability'
export { formatP, labelFor } from './labels'
export { eligibility, type Eligibility } from './eligible'
export { createEngine, predictCourse } from './engine'
export type { Candidate, CoursePrediction, CourseStatus, Engine, EngineInputs } from './engine'
export {
  preferenceWalk,
  walkPreferences,
  type PreferenceResult,
  type WalkResult,
} from './preferenceWalk'
export { NOTE_KEYS, notesFor, TREND_CAUTION_GROUPS, type Note, type NoteKey } from './notes'
export { cutoffDistance, pastCutoffs, shortYear, type PastCutoff, type PastStatus } from './history'
