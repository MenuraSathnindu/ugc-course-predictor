import { Check, Plus } from 'lucide-react'
import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import type { TFunction } from 'i18next'

import { LabelChip } from '@/components/LabelChip'
import { NoteBadges } from '@/components/NoteBadges'
import { PastCutoffs } from '@/components/PastCutoffs'
import { Sparkline } from '@/components/Sparkline'
import { shortYear, type Course, type Params } from '@/engine'
import type { ResultItem } from '@/lib/results'
import { quotaName } from '@/lib/quota'
import { cn } from '@/lib/utils'
import { usePreferencesStore } from '@/store/usePreferencesStore'

function distanceText(t: TFunction, item: ResultItem): string | null {
  const last = item.lastCutoff
  if (!last) return null
  const year = shortYear(last.year)
  if (last.status === 'nqc') return t('card.lastNqc', { year })
  if (last.status === 'not_offered' || item.distance === null)
    return t('card.lastNotOffered', { year })
  const ticks = Math.round(item.distance * 10000) // Z-scores have 4 decimals
  if (ticks === 0) return t('card.exactly', { year })
  const d = Math.abs(item.distance)
  if (d < 0.005) return t(ticks > 0 ? 'card.aboveTiny' : 'card.belowTiny', { year })
  return t(ticks > 0 ? 'card.above' : 'card.below', { d: d.toFixed(2), year })
}

export function AddButton({ course }: { course: Course }) {
  const { t } = useTranslation()
  const inList = usePreferencesStore((s) => s.codes.includes(course.uni_code))
  const add = usePreferencesStore((s) => s.add)
  const remove = usePreferencesStore((s) => s.remove)
  return (
    <button
      type="button"
      onClick={() => (inList ? remove(course.uni_code) : add(course.uni_code))}
      className={cn(
        'inline-flex min-h-11 items-center gap-1.5 rounded-lg border px-3 text-sm font-medium',
        inList
          ? 'border-teal bg-[#e7f0ef] text-teal-dark'
          : 'border-teal bg-white text-teal hover:bg-[#f1f7f6]',
      )}
    >
      {inList ? (
        <Check aria-hidden="true" className="size-4" />
      ) : (
        <Plus aria-hidden="true" className="size-4" />
      )}
      {inList ? t('card.remove') : t('card.add')}
    </button>
  )
}

export function CourseTitle({
  course,
  ids,
}: {
  course: Course
  ids: { title: string; meta: string }
}) {
  const { t } = useTranslation()
  return (
    <>
      <h3 id={ids.title} className="text-base leading-snug font-semibold text-ink">
        {course.course}
      </h3>
      <p id={ids.meta} className="mt-0.5 text-sm text-ink-2">
        {course.university} ·{' '}
        <span className="tabular">{t('card.uniCode', { code: course.uni_code })}</span>
      </p>
    </>
  )
}

export function CourseCard({ item, z, params }: { item: ResultItem; z: number; params: Params }) {
  const { t } = useTranslation()
  const id = useId()
  const ids = { title: `${id}-t`, meta: `${id}-m` }
  const { course, prediction: pr } = item
  const distance = distanceText(t, item)
  return (
    <article
      aria-labelledby={`${ids.title} ${ids.meta}`}
      className="rounded-xl border border-line bg-card p-4"
    >
      <CourseTitle course={course} ids={ids} />
      {pr.label !== null && pr.p !== null && (
        <div className="mt-3">
          <LabelChip label={pr.label} p={pr.p} clamp={params.p_clamp} />
        </div>
      )}
      <div className="tabular mt-2 space-y-0.5 text-sm text-ink">
        {distance && <p>{distance}</p>}
        {pr.interval80 && (
          <p>
            {t('card.range', {
              year: shortYear(params.target_year),
              lo: pr.interval80[0].toFixed(2),
              hi: pr.interval80[1].toFixed(2),
            })}
          </p>
        )}
      </div>
      {item.history.length > 0 && (
        <div className="mt-3 flex items-center gap-3">
          <span className="text-[13px] text-ink-2">
            {t('card.pastYears', { count: item.history.length })}
          </span>
          <Sparkline history={item.history} z={z} />
        </div>
      )}
      {course.series.length > 1 && pr.seriesUsed !== null && (
        <p className="mt-2 text-sm text-ink-2">
          {t('card.series', { quota: quotaName(t, pr.seriesUsed) })}
        </p>
      )}
      <NoteBadges notes={pr.notes} />
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <AddButton course={course} />
        {item.history.length > 0 && <PastCutoffs history={item.history} />}
      </div>
    </article>
  )
}

/** A course without past cut-offs: listed, never scored. */
export function NoHistoryCard({ item }: { item: ResultItem }) {
  const { t } = useTranslation()
  const id = useId()
  const ids = { title: `${id}-t`, meta: `${id}-m` }
  return (
    <article
      aria-labelledby={`${ids.title} ${ids.meta}`}
      className="rounded-xl border border-line bg-card p-4"
    >
      <CourseTitle course={item.course} ids={ids} />
      <p className="mt-3">
        <span className="inline-flex min-h-8 items-center rounded-lg border border-dashed border-[#8a8a85] px-2.5 text-sm font-medium text-ink-2">
          {t('chip.notScored')}
        </span>
      </p>
      <NoteBadges notes={item.prediction.notes} />
      <div className="mt-3">
        <AddButton course={item.course} />
      </div>
    </article>
  )
}
