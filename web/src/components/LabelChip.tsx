import { useTranslation } from 'react-i18next'

import type { Label, Params } from '@/engine'
import { LABEL_STYLE } from '@/lib/labelStyle'
import { percent } from '@/lib/format'

export function Meter({ label }: { label: Label }) {
  const { color, level } = LABEL_STYLE[label]
  return (
    <span aria-hidden="true" className="inline-flex gap-0.5">
      {[0, 1, 2, 3].map((i) => (
        <span
          key={i}
          className="h-3 w-1.5 rounded-[2px] border"
          style={
            i < level
              ? { background: color, borderColor: color }
              : { background: 'transparent', borderColor: '#8a8a85' }
          }
        />
      ))}
    </span>
  )
}

/** "Likely · 78%" with a meter; screen readers hear "Likely, estimated 78 percent chance". */
export function LabelChip({
  label,
  p,
  clamp,
}: {
  label: Label
  p: number
  clamp: Params['p_clamp']
}) {
  const { t } = useTranslation()
  const pct = percent(t, p, clamp)
  const name = t(`labels.${label}`)
  return (
    <span
      className="tabular inline-flex min-h-8 items-center gap-2 rounded-lg px-2.5 py-1 text-sm font-semibold text-ink"
      style={{ background: LABEL_STYLE[label].tint }}
    >
      <Meter label={label} />
      <span aria-hidden="true">{t('chip.visible', { label: name, p: pct.visible })}</span>
      <span className="sr-only">{t('chip.sr', { label: name, p: pct.sr })}</span>
    </span>
  )
}
