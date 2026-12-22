import { useTranslation } from 'react-i18next'

import { EstimateNotice } from '@/components/EstimateNotice'

function App() {
  const { t } = useTranslation()

  return (
    <div className="min-h-svh bg-background text-foreground">
      <main className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-10">
        <header className="flex flex-col gap-2">
          <h1 className="text-3xl font-semibold tracking-tight">{t('app.title')}</h1>
          <p className="text-muted-foreground">{t('app.tagline')}</p>
        </header>
        <EstimateNotice />
      </main>
    </div>
  )
}

export default App
