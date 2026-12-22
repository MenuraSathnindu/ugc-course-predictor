import { useTranslation } from 'react-i18next'

import { useDataStore } from '@/data/store'
import { formatDate, shortVersion } from '@/lib/format'
import { HREF } from '@/lib/route'

const REPO = 'https://github.com/MenuraSathnindu/ugc-course-predictor'
const link = 'text-teal underline underline-offset-4'

export function Footer() {
  const { t } = useTranslation()
  const params = useDataStore((s) => s.params)
  return (
    <footer className="border-t border-line bg-white">
      <div className="mx-auto max-w-5xl space-y-2 px-4 py-6 text-sm text-ink-2">
        <p>
          {t('footer.dataPrefix')}{' '}
          <a className={link} href="https://www.ugc.ac.lk" target="_blank" rel="noreferrer">
            {t('footer.ugc')}
          </a>
        </p>
        {params && (
          <p className="tabular">
            {t('footer.version', {
              version: shortVersion(params.data_version),
              date: formatDate(params.generated_at),
            })}
          </p>
        )}
        <p className="flex flex-wrap gap-x-4 gap-y-1">
          <a className={link} href={REPO} target="_blank" rel="noreferrer">
            {t('footer.source')}
          </a>
          <a className={link} href={HREF.about}>
            {t('footer.about')}
          </a>
        </p>
      </div>
    </footer>
  )
}
