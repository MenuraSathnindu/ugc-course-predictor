import { ChevronDown, ChevronLeft } from 'lucide-react'
import { useDeferredValue, useId, useMemo, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { CourseCard, NoHistoryCard } from '@/components/CourseCard'
import { DataState } from '@/components/DataState'
import { EstimateNotice } from '@/components/EstimateNotice'
import { MyListBar } from '@/components/MyListBar'
import { ResultsFilters } from '@/components/ResultsFilters'
import { useDataStore } from '@/data/store'
import { z4 } from '@/lib/format'
import {
  NO_FILTERS,
  applyFilters,
  filterOptions,
  labelCounts,
  shownCount,
  type Filters,
} from '@/lib/results'
import { HREF } from '@/lib/route'
import { useStudent } from '@/lib/student'
import { usePromise } from '@/lib/usePromise'

export function NeedInput() {
  const { t } = useTranslation()
  return (
    <div className="rounded-xl border border-line bg-card p-4">
      <p>{t('results.needInput')}</p>
      <a
        href={HREF.home}
        className="mt-3 inline-flex min-h-11 items-center rounded-lg bg-teal px-4 font-medium text-white"
      >
        {t('results.needInputLink')}
      </a>
    </div>
  )
}

export function ResultsView() {
  const { t } = useTranslation()
  const { status, predictor, params, districts } = useDataStore()
  const student = useStudent()
  const [filters, setFilters] = useState<Filters>(NO_FILTERS)
  const [showUnlikely, setShowUnlikely] = useState(false)
  const id = useId()

  // Scored in the engine worker; the UI only groups, filters and displays.
  const { value: results, error } = usePromise(
    predictor && student ? () => predictor.results(student) : null,
    [predictor, student],
  )
  // Typing in search stays responsive: the long list re-renders after the keystroke.
  const deferred = useDeferredValue(filters)
  const shown = useMemo(
    () => (results ? applyFilters(results, deferred) : null),
    [results, deferred],
  )

  const district = student
    ? (districts.find((d) => d.id === student.district)?.name_en ?? student.district)
    : null
  // One header for every state, so the h1 is never re-mounted (focus stays on it).
  const frame = (body: ReactNode) => (
    <div className="space-y-4">
      <div>
        <a
          href={HREF.home}
          className="-ml-2 inline-flex min-h-11 items-center gap-1 rounded-lg px-2 text-sm font-medium text-teal"
        >
          <ChevronLeft aria-hidden="true" className="size-4" />
          {t('results.edit')}
        </a>
        <h1 tabIndex={-1} className="text-[26px] leading-tight font-bold text-ink">
          {t('results.heading')}
        </h1>
        {student && district && (
          <p className="tabular mt-1 text-sm text-ink-2">
            {t('results.summary', {
              stream: t(`streams.${student.stream}`),
              district,
              z: z4(student.z),
            })}
          </p>
        )}
      </div>
      <EstimateNotice />
      {body}
    </div>
  )
  if (status !== 'ready' || !predictor || !params) return frame(<DataState />)
  if (!student) return frame(<NeedInput />)
  if (!results || !shown) {
    return frame(error ? <p role="alert">{t('app.loadError')}</p> : <DataState />)
  }
  const unlikelyOpen = showUnlikely || filters.labels.includes('Unlikely')
  const nothing = shownCount(shown) === 0

  return frame(
    <>
      <ResultsFilters
        filters={filters}
        onChange={setFilters}
        counts={labelCounts(results, filters)}
        options={filterOptions(results)}
        shown={shownCount(shown)}
        total={results.total}
      />
      {nothing && (
        <p className="rounded-xl border border-line bg-card p-4">{t('results.noMatches')}</p>
      )}

      {shown.scored.length > 0 ? (
        <ul aria-label={t('results.listLabel')} className="grid gap-3 lg:grid-cols-2">
          {shown.scored.map((item) => (
            <li key={item.course.uni_code}>
              <CourseCard item={item} z={student.z} params={params} />
            </li>
          ))}
        </ul>
      ) : (
        !nothing &&
        shown.unlikely.length > 0 && <p className="text-ink-2">{t('results.noneLikely')}</p>
      )}

      {shown.unlikely.length > 0 && (
        <section aria-labelledby={`${id}-u`} className="space-y-3 border-t border-line pt-4">
          <h2 id={`${id}-u`} className="text-lg leading-snug font-semibold text-ink">
            {t('results.unlikelyHeading')}
          </h2>
          <button
            type="button"
            aria-expanded={unlikelyOpen}
            aria-controls={`${id}-ul`}
            onClick={() => setShowUnlikely((o) => !o)}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-line bg-white px-3 font-medium text-teal"
          >
            {unlikelyOpen
              ? t('results.hideUnlikely')
              : t('results.showUnlikely', { count: shown.unlikely.length })}
            <ChevronDown
              aria-hidden="true"
              className={unlikelyOpen ? 'size-4 rotate-180' : 'size-4'}
            />
          </button>
          {unlikelyOpen && (
            <ul
              id={`${id}-ul`}
              aria-label={t('results.unlikelyList')}
              className="grid gap-3 lg:grid-cols-2"
            >
              {shown.unlikely.map((item) => (
                <li key={item.course.uni_code}>
                  <CourseCard item={item} z={student.z} params={params} />
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {shown.noHistory.length > 0 && (
        <section aria-labelledby={`${id}-n`} className="space-y-3 border-t border-line pt-4">
          <h2 id={`${id}-n`} className="text-lg font-semibold text-ink">
            {t('results.noHistoryHeading')}
          </h2>
          <p className="text-sm text-ink-2">{t('results.noHistoryIntro')}</p>
          <ul className="grid gap-3 lg:grid-cols-2">
            {shown.noHistory.map((item) => (
              <li key={item.course.uni_code}>
                <NoHistoryCard item={item} />
              </li>
            ))}
          </ul>
        </section>
      )}
      <MyListBar />
    </>,
  )
}
