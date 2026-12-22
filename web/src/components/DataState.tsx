import { useTranslation } from 'react-i18next'

import { loadData, useDataStore } from '@/data/store'

/** Loading / error placeholder shown until the cut-off data is ready. */
export function DataState() {
  const { t } = useTranslation()
  const { status, error } = useDataStore()
  if (status === 'error') {
    return (
      <div role="alert" className="rounded-xl border border-line bg-card p-4">
        <p className="text-ink">{t('app.loadError')}</p>
        {error && <p className="mt-1 text-[13px] text-ink-2">{error}</p>}
        <button
          type="button"
          onClick={() => {
            useDataStore.setState({ status: 'idle' })
            void loadData()
          }}
          className="mt-3 inline-flex min-h-11 items-center rounded-lg bg-teal px-4 font-medium text-white"
        >
          {t('app.retry')}
        </button>
      </div>
    )
  }
  return (
    <p role="status" className="py-8 text-center text-ink-2">
      {t('app.loading')}
    </p>
  )
}
