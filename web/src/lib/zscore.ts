// Z-score text input: what the student typed -> a number, or the reason it is not valid.
export type ZError = 'required' | 'format' | 'range' | 'decimals'
export type ZParse = { value: number } | { error: ZError }

export const Z_MIN = -3
export const Z_MAX = 3
export const Z_DECIMALS = 4

const NUMBER = /^[+-]?(\d*)(?:\.(\d*))?$/

/** Trim, accept "," as the decimal separator and the Unicode minus sign. */
export function normalizeZText(text: string): string {
  return text.trim().replace(',', '.').replace('\u2212', '-')
}

export function parseZScore(text: string): ZParse {
  const t = normalizeZText(text)
  if (t === '') return { error: 'required' }
  const m = NUMBER.exec(t)
  const whole = m?.[1] ?? ''
  const decimals = m?.[2] ?? ''
  if (!m || (whole === '' && decimals === '')) return { error: 'format' }
  const value = Number(t) + 0 // + 0 turns -0 into 0
  if (!Number.isFinite(value)) return { error: 'format' }
  if (value < Z_MIN || value > Z_MAX) return { error: 'range' }
  if (decimals.length > Z_DECIMALS) return { error: 'decimals' }
  return { value }
}

/** The student's Z-score from saved text, or null when it is not a valid Z-score. */
export function zValue(text: string): number | null {
  const r = parseZScore(text)
  return 'value' in r ? r.value : null
}
