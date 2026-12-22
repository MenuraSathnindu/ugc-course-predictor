import { TriangleAlert } from 'lucide-react'
import { useId } from 'react'
import { useTranslation } from 'react-i18next'

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'

/**
 * Disclaimer that every results view must render.
 * The project is an estimate tool and must never claim to be official.
 */
export function EstimateNotice() {
  const { t } = useTranslation()
  const titleId = useId()

  return (
    <Alert
      role="note"
      aria-labelledby={titleId}
      className="border-amber-300 bg-amber-50 text-amber-950"
    >
      <TriangleAlert aria-hidden="true" />
      <AlertTitle id={titleId}>{t('estimateNotice.title')}</AlertTitle>
      <AlertDescription className="text-amber-900">
        <p>{t('estimateNotice.body')}</p>
        <p>
          {t('estimateNotice.linkPrefix')}{' '}
          <a
            href="https://www.ugc.ac.lk"
            target="_blank"
            rel="noreferrer"
            className="font-medium underline underline-offset-4"
          >
            ugc.ac.lk
          </a>
          .
        </p>
      </AlertDescription>
    </Alert>
  )
}
