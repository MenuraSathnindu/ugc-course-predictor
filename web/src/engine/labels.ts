import type { Label, Params } from './types'

/** Label from p; thresholds are inclusive lower bounds (params.label_thresholds). */
export function labelFor(p: number, thresholds: Params['label_thresholds']): Label {
  for (const name of ['Safe', 'Likely', 'Borderline', 'Reach'] as const) {
    if (p >= thresholds[name]) return name
  }
  return 'Unlikely'
}

/**
 * Percentage for display. At or beyond the clamps it is "<1%" / ">99%", and it never
 * shows "0%" or "100%", also for preference-walk values, which are not clamped:
 * past cut-offs have moved by more than 1.0 in a year.
 */
export function formatP(p: number, clamp: Params['p_clamp']): string {
  const [pMin, pMax] = clamp
  if (p <= pMin) return '<1%'
  if (p >= pMax) return '>99%'
  const pct = Math.min(Math.max(Math.round(p * 100), 1), 99)
  return `${pct}%`
}
