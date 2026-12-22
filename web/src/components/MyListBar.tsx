import { ChevronRight, ListOrdered } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { HREF } from '@/lib/route'
import { usePreferencesStore } from '@/store/usePreferencesStore'

/** Sticky bottom bar on the results: the size of the preference list and a link to it. */
export function MyListBar() {
  const { t } = useTranslation()
  const count = usePreferencesStore((s) => s.codes.length)
  return (
    <div className="fixed inset-x-0 bottom-0 z-10 border-t border-line bg-white/95 shadow-[0_-2px_8px_rgba(0,0,0,0.06)]">
      <div className="mx-auto max-w-5xl px-4 py-2">
        <a
          href={HREF.list}
          className="flex min-h-12 items-center justify-between gap-3 rounded-lg bg-teal px-4 font-semibold text-white hover:bg-teal-dark"
        >
          <span className="inline-flex items-center gap-2">
            <ListOrdered aria-hidden="true" className="size-5" />
            {t('myList.bar', { count })}
          </span>
          <span className="inline-flex items-center gap-1 font-medium">
            {t('myList.view')}
            <ChevronRight aria-hidden="true" className="size-4" />
          </span>
        </a>
      </div>
    </div>
  )
}
