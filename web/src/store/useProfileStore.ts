import { create } from 'zustand'

/** Student inputs. Prediction logic lives in pure functions elsewhere, not in the store. */
export interface ProfileState {
  districtId: string | null
  stream: string | null
  zScore: number | null
  setDistrict: (districtId: string | null) => void
  setStream: (stream: string | null) => void
  setZScore: (zScore: number | null) => void
}

export const useProfileStore = create<ProfileState>()((set) => ({
  districtId: null,
  stream: null,
  zScore: null,
  setDistrict: (districtId) => set({ districtId }),
  setStream: (stream) => set({ stream }),
  setZScore: (zScore) => set({ zScore }),
}))
