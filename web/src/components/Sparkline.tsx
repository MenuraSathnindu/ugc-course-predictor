import { useTranslation } from 'react-i18next'

import { shortYear, type PastCutoff } from '@/engine'
import { z4 } from '@/lib/format'

const W = 120
const H = 32
const PAD = 4

/**
 * Past cut-offs as a small line: a gap where there was no cut-off (the reason is in the
 * screen-reader text and the "Past cut-offs" table), a dashed line at the student's Z-score
 * and a dot on the latest year.
 */
export function Sparkline({ history, z }: { history: readonly PastCutoff[]; z: number }) {
  const { t } = useTranslation()
  const values = history.flatMap((c) => (c.z === null ? [] : [c.z]))
  let lo = Math.min(z, ...values)
  let hi = Math.max(z, ...values)
  if (hi - lo < 0.2) {
    const mid = (hi + lo) / 2
    lo = mid - 0.1
    hi = mid + 0.1
  }
  const x = (i: number) => PAD + (i * (W - 2 * PAD)) / Math.max(history.length - 1, 1)
  const y = (v: number) => PAD + ((hi - v) * (H - 2 * PAD)) / (hi - lo)

  const runs: { i: number; z: number }[][] = []
  let run: { i: number; z: number }[] = []
  history.forEach((c, i) => {
    if (c.z === null) {
      if (run.length) runs.push(run)
      run = []
    } else run.push({ i, z: c.z })
  })
  if (run.length) runs.push(run)
  const lastIndex = history.length - 1
  const last = history[lastIndex]

  const sr = history
    .map((c) => {
      const v =
        c.status === 'value' && c.z !== null
          ? z4(c.z)
          : c.status === 'nqc'
            ? t('past.srNqc')
            : t('past.srNotOffered')
      return `${shortYear(c.year)}: ${v}`
    })
    .join('; ')

  return (
    <>
      <svg
        aria-hidden="true"
        focusable="false"
        width={W}
        height={H}
        viewBox={`0 0 ${W} ${H}`}
        className="shrink-0 overflow-visible"
      >
        <line
          x1={0}
          x2={W}
          y1={y(z)}
          y2={y(z)}
          stroke="#0f5e5a"
          strokeWidth={1.5}
          strokeDasharray="3 3"
        />
        {runs.map((r) =>
          r.length > 1 ? (
            <path
              key={r[0]!.i}
              data-segment=""
              d={r.map((pt, k) => `${k ? 'L' : 'M'}${x(pt.i)},${y(pt.z)}`).join(' ')}
              fill="none"
              stroke="#5f5f5f"
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
            />
          ) : (
            <circle key={r[0]!.i} cx={x(r[0]!.i)} cy={y(r[0]!.z)} r={2} fill="#5f5f5f" />
          ),
        )}
        {last?.z != null && (
          <circle
            cx={x(lastIndex)}
            cy={y(last.z)}
            r={3.5}
            fill="#1b1b1b"
            stroke="#fff"
            strokeWidth={1.5}
          />
        )}
      </svg>
      <p className="sr-only">{`${t('past.srIntro')} ${sr}. ${t('past.srYou', { z: z4(z) })}`}</p>
    </>
  )
}
