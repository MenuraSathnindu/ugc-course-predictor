import { create } from 'zustand'

import { STREAMS, type Medium, type Stream } from '@/engine'

import { loadJSON, saveJSON } from './storage'

export const PROFILE_KEY = 'ugc-predictor:profile:v1'
export const MEDIA: readonly Medium[] = ['Sinhala', 'Tamil', 'English']

/** Student inputs, as entered. Remembered in this browser only; never sent anywhere. */
export interface Profile {
  districtId: string | null
  stream: Stream | null
  /** The Z-score as typed (normalised), validated where it is used. */
  zText: string
  medium: Medium | null
}

export interface ProfileState extends Profile {
  setDistrict: (districtId: string | null) => void
  setStream: (stream: Stream | null) => void
  setZText: (zText: string) => void
  setMedium: (medium: Medium | null) => void
}

const EMPTY: Profile = { districtId: null, stream: null, zText: '', medium: null }

export function readSaved(): Profile {
  const v = loadJSON(PROFILE_KEY)
  if (typeof v !== 'object' || v === null) return { ...EMPTY }
  const o = v as Record<string, unknown>
  const str = (x: unknown) => (typeof x === 'string' ? x : null)
  const stream = str(o.stream)
  const medium = str(o.medium)
  const zText = str(o.zText)
  return {
    districtId: str(o.districtId),
    stream:
      stream !== null && (STREAMS as readonly string[]).includes(stream)
        ? (stream as Stream)
        : null,
    zText: zText !== null && zText.length <= 16 ? zText : '',
    medium:
      medium !== null && (MEDIA as readonly string[]).includes(medium) ? (medium as Medium) : null,
  }
}

export const useProfileStore = create<ProfileState>()((set) => ({
  ...readSaved(),
  setDistrict: (districtId) => set({ districtId }),
  setStream: (stream) => set({ stream }),
  setZText: (zText) => set({ zText }),
  setMedium: (medium) => set({ medium }),
}))

useProfileStore.subscribe(({ districtId, stream, zText, medium }) => {
  saveJSON(PROFILE_KEY, { districtId, stream, zText, medium })
})
