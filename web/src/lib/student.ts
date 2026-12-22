import { useMemo } from 'react'

import { useDataStore } from '@/data/store'
import type { Student } from '@/engine'
import { useProfileStore } from '@/store/useProfileStore'

import { zValue } from './zscore'

/** The student from the saved inputs, or null when any input is missing or invalid. */
export function useStudent(): Student | null {
  const districtId = useProfileStore((s) => s.districtId)
  const stream = useProfileStore((s) => s.stream)
  const medium = useProfileStore((s) => s.medium)
  const z = zValue(useProfileStore((s) => s.zText))
  const known = useDataStore(
    (s) => districtId !== null && s.districts.some((d) => d.id === districtId),
  )
  return useMemo(() => {
    if (z === null || stream === null || districtId === null || !known) return null
    return medium === null
      ? { district: districtId, stream, z }
      : { district: districtId, stream, z, medium }
  }, [districtId, stream, z, medium, known])
}
