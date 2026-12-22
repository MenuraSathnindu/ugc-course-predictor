import type { TFunction } from 'i18next'

/** Plain name of a stream-quota cut-off series (split courses). */
export function quotaName(t: TFunction, quota: string): string {
  switch (quota) {
    case 'ARTS':
    case 'COMMERCE':
    case 'ANY':
    case 'BIO':
    case 'OTHER':
      return t(`quota.${quota}`)
    case 'BIO+PHYS':
      return t('quota.BIO_PHYS')
    default:
      return t('quota.unknown', { quota })
  }
}
