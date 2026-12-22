// Ordered preferences -> P(placed at each slot) and P(no placement). Cut-offs in a stream
// move together, so the walk conditions on the shared shock: at each quadrature node k
// every course's shift is sigma_g * nodes[k], the walk runs with those p_j, and the
// results are averaged with the weights. p_j is NOT clamped here, so the slots and
// P(none) sum to 1; "never 0% / 100%" is applied at display time by formatP.
import { predictCourse, type CoursePrediction, type Engine } from './engine'
import { cdfRaw } from './probability'
import type { Quadrature, Student, WalkItem } from './types'

export type { WalkItem } from './types'

export interface WalkResult {
  /** null for a preference that was skipped (not eligible or no estimate). */
  slots: (number | null)[]
  none: number
  /** Courses are treated as independent given the shared shock. */
  approximate: true
}

export function preferenceWalk(items: readonly (WalkItem | null)[], quad: Quadrature): WalkResult {
  const slots: (number | null)[] = items.map((it) => (it === null ? null : 0))
  let none = 0
  for (let k = 0; k < quad.nodes.length; k++) {
    const n = quad.nodes[k]!
    const w = quad.weights[k]!
    let remaining = 1
    items.forEach((it, j) => {
      if (it === null) return
      const p = cdfRaw(it.x - it.sigma * n, it.quantiles)
      slots[j] = slots[j]! + w * remaining * p
      remaining *= 1 - p
    })
    none += w * remaining
  }
  return { slots, none, approximate: true }
}

export interface PreferenceResult {
  predictions: CoursePrediction[]
  slots: { uni_code: string; p: number | null }[]
  none: number
  approximate: true
}

/** Predict each preference (unknown Uni-Codes throw) and walk the list. */
export function walkPreferences(
  engine: Engine,
  student: Student,
  uniCodes: readonly string[],
): PreferenceResult {
  const predictions = uniCodes.map((u) => {
    const course = engine.courses.get(u)
    if (!course) throw new Error(`unknown Uni-Code ${u}`)
    return predictCourse(engine, course, student)
  })
  const walk = preferenceWalk(
    predictions.map((p) => p.walkItem),
    engine.quad,
  )
  return {
    predictions,
    slots: uniCodes.map((u, i) => ({ uni_code: u, p: walk.slots[i] ?? null })),
    none: walk.none,
    approximate: true,
  }
}
