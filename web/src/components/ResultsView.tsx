import { ChevronDown, ChevronLeft } from 'lucide-react'
import { useId, useMemo, useState } from 'react'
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
  buildResults,
  filterOptions,
  labelCounts,
  shownCount,
  type Filters,
} from '@/lib/results'
import { HREF } from '@/lib/route'
import { useStudent } from '@/lib/student'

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
  const { status, engine, params, districts } = useDataStore()
  const student = useStudent()
  const [filters, setFilters] = useState<Filters>(NO_FILTERS)
  const [showUnlikely, setShowUnlikely] = useState(false)
  const id = useId()

  const results = useMemo(
    () => (engine && student ? buildResults(engine, student) : null),
    [engine, student],
  )
  const shown = useMemo(() => (results ? applyFilters(results, filters) : null), [results, filters])

  const heading = (
    <h1 tabIndex={-1} className="text-[26px] leading-tight font-bold text-ink">
      {t('results.heading')}
    </h1>
  )
  if (status !== 'ready' || !engine || !params) {
    return (
      <div className="space-y-4">
        {heading}
        <EstimateNotice />
        <DataState />
      </div>
    )
  }
  if (!student || !results || !shown) {
    return (
      <div className="space-y-4">
        {heading}
        <EstimateNotice />
        <NeedInput />
      </div>
    )
  }
  const district = districts.find((d) => d.id === student.district)?.name_en ?? student.district
  const unlikelyOpen = showUnlikely || filters.labels.includes('Unlikely')
  const nothing = shownCount(shown) === 0

  return (
    <div className="space-y-4 pb-24">
      <div>
        <a
          href={HREF.home}
          className="-ml-2 inline-flex min-h-11 items-center gap-1 rounded-lg px-2 text-sm font-medium text-teal"
        >
          <ChevronLeft aria-hidden="true" className="size-4" />
          {t('results.edit')}
        </a>
        {heading}
        <p className="tabular mt-1 text-sm text-ink-2">
          {t('results.summary', {
            stream: t(`streams.${student.stream}`),
            district,
            z: z4(student.z),
          })}
        </p>
      </div>
      <EstimateNotice />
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
    </div>
  )
}
