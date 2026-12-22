import { CircleHelp, X } from 'lucide-react'
import { Dialog } from 'radix-ui'
import { useTranslation } from 'react-i18next'

/** Bottom sheet: how the UGC decides a candidate's district (Handbook 2025/26 §1.5, paraphrased). */
export function DistrictSheet() {
  const { t } = useTranslation()
  return (
    <Dialog.Root>
      <Dialog.Trigger asChild>
        <button
          type="button"
          className="-ml-2 inline-flex min-h-11 items-center gap-1.5 rounded-lg px-2 text-sm font-medium text-teal underline-offset-4 hover:underline"
        >
          <CircleHelp aria-hidden="true" className="size-4" />
          {t('home.districtHelp')}
        </button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/40" />
        <Dialog.Content className="fixed inset-x-0 bottom-0 z-50 max-h-[85dvh] overflow-y-auto rounded-t-2xl bg-white p-5 pb-8 shadow-xl sm:inset-x-auto sm:top-1/2 sm:bottom-auto sm:left-1/2 sm:w-[32rem] sm:-translate-x-1/2 sm:-translate-y-1/2 sm:rounded-2xl">
          <div className="flex items-start justify-between gap-4">
            <Dialog.Title className="text-lg leading-snug font-semibold text-ink">
              {t('districtSheet.title')}
            </Dialog.Title>
            <Dialog.Close asChild>
              <button
                type="button"
                aria-label={t('districtSheet.close')}
                className="-mt-2 -mr-2 inline-flex size-11 shrink-0 items-center justify-center rounded-lg text-ink-2"
              >
                <X aria-hidden="true" className="size-5" />
              </button>
            </Dialog.Close>
          </div>
          <Dialog.Description asChild>
            <div className="mt-3 space-y-3 text-ink">
              <p>{t('districtSheet.rule')}</p>
              <p>{t('districtSheet.fallback')}</p>
            </div>
          </Dialog.Description>
          <p className="mt-4 text-sm text-ink-2">{t('districtSheet.source')}</p>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
