import type { Label } from '@/engine'

/**
 * Diverging label scale (validated with the dataviz palette checker): blues for the likely
 * side, a neutral grey midpoint, oranges for the unlikely side. Colour is never the only
 * signal: chips always show the text label and a 4-segment meter.
 */
export const LABEL_STYLE: Record<Label, { color: string; tint: string; level: number }> = {
  Safe: { color: '#16508f', tint: '#e4edf7', level: 4 },
  Likely: { color: '#4a90d9', tint: '#e9f2fb', level: 3 },
  Borderline: { color: '#cccccc', tint: '#efefec', level: 2 },
  Reach: { color: '#e39a52', tint: '#fbefe3', level: 1 },
  Unlikely: { color: '#a0440c', tint: '#f7e7de', level: 0 },
}
