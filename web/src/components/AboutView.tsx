import { useTranslation } from 'react-i18next'

import { EstimateNotice } from '@/components/EstimateNotice'
import { useDataStore } from '@/data/store'
import { shortYear } from '@/engine'

const REPO = 'https://github.com/MenuraSathnindu/ugc-course-predictor'
const per100 = (x: number | null | undefined) => (x == null ? '—' : String(Math.round(x * 100)))

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="text-lg font-semibold text-ink">{title}</h2>
      {children}
    </section>
  )
}

export function AboutView() {
  const { t } = useTranslation()
  const params = useDataStore((s) => s.params)
  const acc = params?.accuracy
  // Until params.json arrives the sections show '—', so nothing below them moves (no CLS).
  const year = acc ? shortYear(acc.held_out_year) : '—'
  const et = acc ? Object.entries(acc.et_shift).sort(([a], [b]) => a.localeCompare(b)) : []
  const [a, b] = et
  return (
    <div className="space-y-6">
      <h1 tabIndex={-1} className="text-[26px] leading-tight font-bold text-ink">
        {t('about.heading')}
      </h1>
      <EstimateNotice />
      <Section title={t('about.howTitle')}>
        <p>{t('about.how1', { year: shortYear(params?.target_year ?? '2026/2027') })}</p>
        <p>{t('about.how2')}</p>
        <p>{t('about.how3')}</p>
      </Section>
      <div aria-busy={!acc}>
        <Section title={t('about.accuracyTitle')}>
          <p>{t('about.accuracyIntro', { year })}</p>
          <ul className="list-disc space-y-1.5 pl-5">
            <li>
              {t('about.safe', {
                n: per100(acc?.safe_admitted_held_out),
                tuning: per100(acc?.safe_admitted_tuning),
              })}
            </li>
            <li>{t('about.unlikely', { n: per100(acc?.unlikely_admitted_held_out) })}</li>
            <li>{t('about.coverage', { year, n: per100(acc?.cov80_held_out) })}</li>
            <li>{t('about.miss', { mae: acc ? acc.mae_held_out.toFixed(2) : '—' })}</li>
          </ul>
        </Section>
      </div>
      <div aria-busy={!acc}>
        <Section title={t('about.etTitle')}>
          <p>
            {t('about.et', {
              a: a?.[1] != null ? a[1].toFixed(2) : '—',
              yearA: a ? shortYear(a[0]) : '—',
              b: b?.[1] != null ? b[1].toFixed(2) : '—',
              yearB: b ? shortYear(b[0]) : '—',
            })}
          </p>
        </Section>
      </div>
      <Section title={t('about.limitsTitle')}>
        <ul className="list-disc space-y-1.5 pl-5">
          <li>{t('about.limit1')}</li>
          <li>{t('about.limit2')}</li>
          <li>{t('about.limit3')}</li>
          <li>{t('about.limit4')}</li>
        </ul>
      </Section>
      <Section title={t('about.privacyTitle')}>
        <p>{t('about.privacy')}</p>
      </Section>
      <Section title={t('about.dataTitle')}>
        <p>{t('about.data')}</p>
        <ul className="space-y-1">
          <li>
            <a
              className="text-teal underline underline-offset-4"
              href={`${REPO}/blob/main/DATA_NOTICE.md`}
            >
              {t('about.dataNotice')}
            </a>
          </li>
          <li>
            <a
              className="text-teal underline underline-offset-4"
              href={`${REPO}/blob/main/data/reports/backtest.md`}
            >
              {t('about.report')}
            </a>
          </li>
        </ul>
      </Section>
    </div>
  )
}
