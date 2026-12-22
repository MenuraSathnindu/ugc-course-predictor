import { Check, ChevronDown, Search, SlidersHorizontal, X } from 'lucide-react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Meter } from '@/components/LabelChip'
import type { Label } from '@/engine'
import { LABELS, hasFilters, type Filters, type Option } from '@/lib/results'
import { cn } from '@/lib/utils'

const selectClass = 'h-11 w-full rounded-lg border border-input bg-white px-3 text-base text-ink'

export function ResultsFilters({
  filters,
  onChange,
  counts,
  options,
  shown,
  total,
}: {
  filters: Filters
  onChange: (f: Filters) => void
  counts: Record<Label, number>
  options: { universities: Option[]; families: Option[] }
  shown: number
  total: number
}) {
  const { t } = useTranslation()
  const id = useId()
  const [more, setMore] = useState(false)
  const narrowed = (filters.university !== null ? 1 : 0) + (filters.family !== null ? 1 : 0)
  const moreOpen = more || narrowed > 0
  const toggle = (label: Label) =>
    onChange({
      ...filters,
      labels: filters.labels.includes(label)
        ? filters.labels.filter((l) => l !== label)
        : [...filters.labels, label],
    })
  return (
    <section aria-labelledby={`${id}-h`} className="space-y-3">
      <h2 id={`${id}-h`} className="sr-only">
        {t('filters.heading')}
      </h2>
      <div>
        <label htmlFor={`${id}-q`} className="mb-1 block text-sm font-medium">
          {t('filters.search')}
        </label>
        <div className="relative">
          <Search
            aria-hidden="true"
            className="pointer-events-none absolute top-3 left-3 size-5 text-ink-2"
          />
          <input
            id={`${id}-q`}
            type="search"
            value={filters.query}
            placeholder={t('filters.searchPlaceholder')}
            onChange={(e) => onChange({ ...filters, query: e.target.value })}
            className="h-11 w-full rounded-lg border border-input bg-white pr-3 pl-10 text-base text-ink placeholder:text-[#6b6b6b]"
            autoComplete="off"
          />
        </div>
      </div>
      <div
        role="group"
        aria-label={t('filters.label')}
        className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1"
      >
        {LABELS.map((label) => {
          const pressed = filters.labels.includes(label)
          return (
            <button
              key={label}
              type="button"
              aria-pressed={pressed}
              onClick={() => toggle(label)}
              className={cn(
                'tabular inline-flex min-h-11 shrink-0 items-center gap-2 rounded-lg px-3 text-sm font-medium whitespace-nowrap text-ink',
                pressed
                  ? 'border-2 border-teal bg-[#e7f0ef] font-semibold'
                  : 'border border-line bg-white',
              )}
            >
              {pressed && <Check aria-hidden="true" className="-ml-1 size-4 text-teal" />}
              <Meter label={label} />
              {t('filters.labelCount', { label: t(`labels.${label}`), count: counts[label] })}
            </button>
          )
        })}
      </div>
      <button
        type="button"
        aria-expanded={moreOpen}
        aria-controls={`${id}-more`}
        onClick={() => setMore(!moreOpen)}
        className="-ml-2 inline-flex min-h-11 items-center gap-1.5 rounded-lg px-2 text-sm font-medium text-teal"
      >
        <SlidersHorizontal aria-hidden="true" className="size-4" />
        {narrowed > 0 ? t('filters.moreActive', { count: narrowed }) : t('filters.more')}
        <ChevronDown aria-hidden="true" className={cn('size-4', moreOpen && 'rotate-180')} />
      </button>
      <div id={`${id}-more`} hidden={!moreOpen} className="grid grid-cols-2 gap-2">
        <div>
          <label htmlFor={`${id}-u`} className="mb-1 block text-sm font-medium">
            {t('filters.university')}
          </label>
          <select
            id={`${id}-u`}
            value={filters.university ?? ''}
            onChange={(e) => onChange({ ...filters, university: e.target.value || null })}
            className={selectClass}
          >
            <option value="">{t('filters.all')}</option>
            {options.universities.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={`${id}-f`} className="mb-1 block text-sm font-medium">
            {t('filters.family')}
          </label>
          <select
            id={`${id}-f`}
            value={filters.family ?? ''}
            onChange={(e) => onChange({ ...filters, family: e.target.value || null })}
            className={selectClass}
          >
            <option value="">{t('filters.all')}</option>
            {options.families.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="flex min-h-11 flex-wrap items-center justify-between gap-2">
        <p aria-live="polite" className="tabular text-sm text-ink-2">
          {t('filters.showing', { shown, total })}
        </p>
        {hasFilters(filters) && (
          <button
            type="button"
            onClick={() => onChange({ labels: [], university: null, family: null, query: '' })}
            className="inline-flex min-h-11 items-center gap-1 rounded-lg px-2 text-sm font-medium text-teal"
          >
            <X aria-hidden="true" className="size-4" />
            {t('filters.clear')}
          </button>
        )}
      </div>
    </section>
  )
}
