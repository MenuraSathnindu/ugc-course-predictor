// The engine behind an async API: in the browser it runs in a Web Worker (data/engine.worker.ts),
// so building it and scoring ~250 courses never blocks the page.
import { walkPreferences, type Engine, type PreferenceResult, type Student } from '@/engine'
import { buildResults, type Results } from '@/lib/results'

export interface Predictor {
  results(student: Student): Promise<Results>
  walk(student: Student, codes: string[]): Promise<PreferenceResult>
}

/** Same thread (tests, and browsers without module workers). */
export function localPredictor(engine: Engine): Predictor {
  return {
    results: (student) => Promise.resolve(buildResults(engine, student)),
    walk: (student, codes) => Promise.resolve(walkPreferences(engine, student, codes)),
  }
}
