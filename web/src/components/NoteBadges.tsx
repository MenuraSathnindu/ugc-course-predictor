import { Info } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import type { Note } from '@/engine'

export function NoteBadges({ notes }: { notes: readonly Note[] }) {
  const { t } = useTranslation()
  if (notes.length === 0) return null
  return (
    <ul aria-label={t('notes.listLabel')} className="mt-3 flex flex-wrap gap-1.5">
      {notes.map((n) => (
        <li
          key={n.key}
          className="inline-flex items-start gap-1.5 rounded-lg border border-line bg-page px-2 py-1 text-[13px] leading-snug text-[#3d3d3d]"
        >
          <Info aria-hidden="true" className="mt-px size-3.5 shrink-0" />
          {n.values ? t(n.i18nKey, n.values) : t(n.i18nKey)}
        </li>
      ))}
    </ul>
  )
}
