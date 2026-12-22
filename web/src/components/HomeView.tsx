import { CircleAlert, ShieldCheck } from 'lucide-react'
import { useId, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { DistrictSheet } from '@/components/DistrictSheet'
import { EstimateNotice } from '@/components/EstimateNotice'
import { useDataStore } from '@/data/store'
import { shortYear, STREAMS, type Medium, type Stream } from '@/engine'
import { navigate } from '@/lib/route'
import { normalizeZText, parseZScore, type ZError } from '@/lib/zscore'
import { MEDIA, useProfileStore } from '@/store/useProfileStore'
import { cn } from '@/lib/utils'

// The target year is known before the data loads (params.target_year is "2026/2027").
const TARGET_YEAR = '2026/2027'

interface Errors {
  district?: true
  stream?: true
  z?: ZError
}

const fieldClass =
  'h-12 w-full rounded-lg border bg-white px-3 text-base text-ink aria-[invalid=true]:border-error aria-[invalid=true]:border-2 disabled:bg-[#efefec] disabled:text-ink-2'

function FieldError({ id, children }: { id: string; children: string }) {
  return (
    <p id={id} className="mt-1.5 flex items-start gap-1.5 text-sm font-medium text-error">
      <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      {children}
    </p>
  )
}

export function HomeView() {
  const { t } = useTranslation()
  const id = useId()
  const profile = useProfileStore()
  const { districts, params } = useDataStore()
  const [district, setDistrict] = useState(profile.districtId ?? '')
  const [stream, setStream] = useState<string>(profile.stream ?? '')
  const [zText, setZText] = useState(profile.zText)
  const [medium, setMedium] = useState<string>(profile.medium ?? '')
  const [errors, setErrors] = useState<Errors>({})
  const [submitted, setSubmitted] = useState(false)
  const refs = {
    district: useRef<HTMLSelectElement>(null),
    stream: useRef<HTMLSelectElement>(null),
    z: useRef<HTMLInputElement>(null),
  }

  const knownDistrict = districts.some((d) => d.id === district)
  const validate = (next: { district: string; stream: string; zText: string }): Errors => {
    const e: Errors = {}
    if (
      !next.district ||
      (districts.length > 0 && !districts.some((d) => d.id === next.district))
    ) {
      e.district = true
    }
    if (!(STREAMS as readonly string[]).includes(next.stream)) e.stream = true
    const z = parseZScore(next.zText)
    if ('error' in z) e.z = z.error
    return e
  }

  const onSubmit = (ev: FormEvent) => {
    ev.preventDefault()
    setSubmitted(true)
    const e = validate({ district, stream, zText })
    setErrors(e)
    if (e.district) return refs.district.current?.focus()
    if (e.stream) return refs.stream.current?.focus()
    if (e.z) return refs.z.current?.focus()
    const store = useProfileStore.getState()
    store.setDistrict(district)
    store.setStream(stream as Stream)
    store.setZText(normalizeZText(zText))
    store.setMedium(medium === '' ? null : (medium as Medium))
    navigate('results')
  }

  // After a first submit, errors update as the student corrects them.
  const revalidate = (next: Partial<{ district: string; stream: string; zText: string }>) => {
    if (submitted) setErrors(validate({ district, stream, zText, ...next }))
  }

  const ids = {
    district: `${id}-d`,
    districtErr: `${id}-de`,
    stream: `${id}-s`,
    streamErr: `${id}-se`,
    otherHint: `${id}-oh`,
    z: `${id}-z`,
    zHint: `${id}-zh`,
    zErr: `${id}-ze`,
    medium: `${id}-m`,
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 tabIndex={-1} className="text-[26px] leading-tight font-bold text-ink">
          {t('home.heading', { year: shortYear(params?.target_year ?? TARGET_YEAR) })}
        </h1>
        <p className="mt-2 text-ink-2">{t('home.intro')}</p>
      </div>
      <EstimateNotice />
      <form
        noValidate
        onSubmit={onSubmit}
        className="space-y-5 rounded-xl border border-line bg-card p-4"
      >
        <div>
          <label htmlFor={ids.district} className="mb-1.5 block font-medium text-ink">
            {t('home.district')}
          </label>
          <select
            ref={refs.district}
            id={ids.district}
            value={knownDistrict || districts.length === 0 ? district : ''}
            disabled={districts.length === 0}
            aria-invalid={errors.district ? true : undefined}
            aria-describedby={errors.district ? ids.districtErr : undefined}
            onChange={(e) => {
              setDistrict(e.target.value)
              revalidate({ district: e.target.value })
            }}
            className={cn(fieldClass, 'border-input')}
          >
            <option value="">
              {districts.length > 0 ? t('home.districtPlaceholder') : t('home.districtLoading')}
            </option>
            {districts.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name_en}
              </option>
            ))}
          </select>
          {errors.district && (
            <FieldError id={ids.districtErr}>{t('home.errors.district')}</FieldError>
          )}
          <div className="mt-1">
            <DistrictSheet />
          </div>
        </div>

        <div>
          <label htmlFor={ids.stream} className="mb-1.5 block font-medium text-ink">
            {t('home.stream')}
          </label>
          <select
            ref={refs.stream}
            id={ids.stream}
            value={stream}
            aria-invalid={errors.stream ? true : undefined}
            aria-describedby={
              [stream === 'OTHER' && ids.otherHint, errors.stream && ids.streamErr]
                .filter(Boolean)
                .join(' ') || undefined
            }
            onChange={(e) => {
              setStream(e.target.value)
              revalidate({ stream: e.target.value })
            }}
            className={cn(fieldClass, 'border-input')}
          >
            <option value="">{t('home.streamPlaceholder')}</option>
            {STREAMS.map((s) => (
              <option key={s} value={s}>
                {t(`streams.${s}`)}
              </option>
            ))}
          </select>
          {stream === 'OTHER' && (
            <p id={ids.otherHint} className="mt-1.5 text-sm text-ink-2">
              {t('home.otherHint')}
            </p>
          )}
          {errors.stream && <FieldError id={ids.streamErr}>{t('home.errors.stream')}</FieldError>}
        </div>

        <div>
          <label htmlFor={ids.z} className="mb-1.5 block font-medium text-ink">
            {t('home.zScore')}
          </label>
          <input
            ref={refs.z}
            id={ids.z}
            type="text"
            inputMode="decimal"
            autoComplete="off"
            spellCheck={false}
            value={zText}
            placeholder="1.2345"
            aria-invalid={errors.z ? true : undefined}
            aria-describedby={errors.z ? `${ids.zHint} ${ids.zErr}` : ids.zHint}
            onChange={(e) => {
              setZText(e.target.value)
              revalidate({ zText: e.target.value })
            }}
            className={cn(fieldClass, 'tabular border-input placeholder:text-[#8a8a85]')}
          />
          <p id={ids.zHint} className="mt-1.5 text-sm text-ink-2">
            {t('home.zHint')}
          </p>
          {errors.z && <FieldError id={ids.zErr}>{t(`home.errors.${errors.z}`)}</FieldError>}
        </div>

        <div>
          <label htmlFor={ids.medium} className="mb-1.5 block font-medium text-ink">
            {t('home.medium')}
          </label>
          <select
            id={ids.medium}
            value={medium}
            onChange={(e) => setMedium(e.target.value)}
            className={cn(fieldClass, 'border-input')}
          >
            <option value="">{t('home.mediumNone')}</option>
            {MEDIA.map((m) => (
              <option key={m} value={m}>
                {t(`media.${m}`)}
              </option>
            ))}
          </select>
        </div>

        <button
          type="submit"
          className="flex h-12 w-full items-center justify-center rounded-lg bg-teal px-4 text-base font-semibold text-white hover:bg-teal-dark"
        >
          {t('home.submit')}
        </button>
        <p className="flex items-start gap-1.5 text-sm text-ink-2">
          <ShieldCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          {t('home.privacy')}
        </p>
      </form>
    </div>
  )
}
