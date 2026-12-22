import { lazy, Suspense, useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'

import { Footer } from '@/components/Footer'
import { HomeView } from '@/components/HomeView'
import { ResultsView } from '@/components/ResultsView'
import { HREF, useHashRoute, type Route } from '@/lib/route'
import { cn } from '@/lib/utils'

const PreferenceBuilder = lazy(() =>
  import('@/components/PreferenceBuilder').then((m) => ({ default: m.PreferenceBuilder })),
)
const AboutView = lazy(() =>
  import('@/components/AboutView').then((m) => ({ default: m.AboutView })),
)

function View({ route }: { route: Route }) {
  switch (route) {
    case 'results':
      return <ResultsView />
    case 'list':
      return <PreferenceBuilder />
    case 'about':
      return <AboutView />
    default:
      return <HomeView />
  }
}

/** On a view change: back to the top, and focus the new view's heading for screen readers. */
function useRouteFocus(route: Route) {
  const shown = useRef(route)
  useEffect(() => {
    if (shown.current === route) return
    shown.current = route
    document.documentElement.scrollTop = 0
    let tries = 0
    const focus = () => {
      const h1 = document.querySelector<HTMLElement>('main h1')
      if (h1) h1.focus()
      else if (tries++ < 20) window.setTimeout(focus, 50)
    }
    focus()
  }, [route])
}

export default function App() {
  const { t } = useTranslation()
  const route = useHashRoute()
  useRouteFocus(route)
  return (
    <div className={cn('flex min-h-dvh flex-col bg-page text-ink', route === 'results' && 'pb-20')}>
      <a
        href="#main"
        onClick={(e) => {
          e.preventDefault()
          document.getElementById('main')?.focus()
        }}
        className="sr-only rounded-lg bg-white px-3 py-2 font-medium text-teal focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50"
      >
        {t('app.skipLink')}
      </a>
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-baseline gap-x-3 px-4 py-3">
          <a href={HREF.home} aria-label={t('app.homeLink')} className="font-bold text-teal">
            {t('app.title')}
          </a>
          <span className="text-[13px] text-ink-2">{t('app.tagline')}</span>
        </div>
      </header>
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-5xl flex-1 px-4 py-5">
        <div className={route === 'results' ? '' : 'mx-auto max-w-xl'}>
          <Suspense fallback={<div className="min-h-dvh" />}>
            <View route={route} />
          </Suspense>
        </div>
      </main>
      <Footer />
    </div>
  )
}
