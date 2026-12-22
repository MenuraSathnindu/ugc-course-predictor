import { TriangleAlert } from 'lucide-react'
import { useId } from 'react'
import { useTranslation } from 'react-i18next'

/**
 * Disclaimer that every results view must render.
 * The project is an estimate tool and must never claim to be official.
 */
export function EstimateNotice() {
  const { t } = useTranslation()
  const titleId = useId()

  return (
    <div
      role="note"
      aria-labelledby={titleId}
      className="flex gap-3 rounded-xl border border-amber-300 bg-amber-50 p-3 text-amber-950"
    >
      <TriangleAlert aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-amber-800" />
      <div className="text-sm">
        <p id={titleId} className="font-semibold">
          {t('estimateNotice.title')}
        </p>
        <p>{t('estimateNotice.body')}</p>
        <p className="mt-1">
          {t('estimateNotice.linkPrefix')}{' '}
          <a
            href="https://www.ugc.ac.lk"
            target="_blank"
            rel="noreferrer"
            className="font-medium underline underline-offset-4"
          >
            ugc.ac.lk
          </a>
        </p>
      </div>
    </div>
  )
}
