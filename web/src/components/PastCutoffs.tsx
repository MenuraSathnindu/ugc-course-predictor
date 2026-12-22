import { ChevronDown } from 'lucide-react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { shortYear, type PastCutoff } from '@/engine'
import { cn } from '@/lib/utils'
import { z4 } from '@/lib/format'

/** Disclosure with the table view of the sparkline: each year's cut-off or why there was none. */
export function PastCutoffs({ history }: { history: readonly PastCutoff[] }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const id = useId()
  return (
    <>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
        className="ml-auto inline-flex min-h-11 items-center gap-1 rounded-lg px-2 text-sm font-medium text-teal underline-offset-4 hover:underline"
      >
        {t('past.toggle')}
        <ChevronDown
          aria-hidden="true"
          className={cn('size-4 transition-transform', open && 'rotate-180')}
        />
      </button>
      {open && (
        <div id={id} className="basis-full">
          <table className="tabular w-full text-sm">
            <caption className="sr-only">{t('past.caption')}</caption>
            <thead>
              <tr className="border-b border-line text-left text-ink-2">
                <th scope="col" className="py-1.5 font-medium">
                  {t('past.year')}
                </th>
                <th scope="col" className="py-1.5 text-right font-medium">
                  {t('past.cutoff')}
                </th>
              </tr>
            </thead>
            <tbody>
              {history.map((c) => (
                <tr key={c.year} className="border-b border-line last:border-0">
                  <th scope="row" className="py-1.5 text-left font-normal">
                    {shortYear(c.year)}
                  </th>
                  <td className={cn('py-1.5 text-right', c.status !== 'value' && 'text-ink-2')}>
                    {c.status === 'value' && c.z !== null
                      ? z4(c.z)
                      : c.status === 'nqc'
                        ? t('past.nqc')
                        : t('past.notOffered')}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
