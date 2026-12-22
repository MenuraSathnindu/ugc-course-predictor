// Messages between the app and the engine worker. `respond` is pure: it is the whole worker
// logic once the engine is built, and is tested directly.
import { walkPreferences, type Engine, type PreferenceResult, type Student } from '@/engine'
import { buildResults, type Results } from '@/lib/results'

export type Request =
  | { id: number; type: 'results'; student: Student }
  | { id: number; type: 'walk'; student: Student; codes: string[] }

export type Response =
  | { id: number; ok: true; value: Results | PreferenceResult }
  | { id: number; ok: false; error: string }

export function respond(engine: Engine, req: Request): Response {
  try {
    const value =
      req.type === 'results'
        ? buildResults(engine, req.student)
        : walkPreferences(engine, req.student, req.codes)
    return { id: req.id, ok: true, value }
  } catch (e) {
    return { id: req.id, ok: false, error: e instanceof Error ? e.message : String(e) }
  }
}

/** Worker start-up: data loaded and engine built, or why not. */
export type InitMessage = { type: 'init'; base: string }
export type InitReply = { type: 'ready' } | { type: 'failed'; error: string }
