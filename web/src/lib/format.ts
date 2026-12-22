// Display helpers (no probability maths).
import type { TFunction } from 'i18next'

import type { Course, Params } from '@/engine'
import { formatP } from '@/engine'

/** "78%" for display, and "78 percent" for screen readers. */
export function percent(t: TFunction, p: number, clamp: Params['p_clamp']) {
  const visible = formatP(p, clamp)
  const sr =
    visible === '<1%'
      ? t('percentSr.less')
      : visible === '>99%'
        ? t('percentSr.more')
        : t('percentSr.value', { n: visible.replace('%', '') })
  return { visible, sr }
}

/** A course in lists and button labels: "ENGINEERING, University of Moratuwa". */
export const itemName = (c: Course) => `${c.course}, ${c.university}`

/** Z-scores keep 4 decimals, as printed by the UGC. */
export const z4 = (z: number) => z.toFixed(4)

export function shortVersion(dataVersion: string): string {
  return dataVersion.replace(/^sha256:/, '').slice(0, 8)
}

export function formatDate(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(d)
}
