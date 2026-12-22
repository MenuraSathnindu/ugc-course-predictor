import { create } from 'zustand'

import { loadJSON, saveJSON } from './storage'

export const PREFERENCES_KEY = 'ugc-predictor:list:v1'
const UNI_CODE = /^\d{3}[A-Z]$/

/** The student's ordered preference list (Uni-Codes), remembered in this browser only. */
export interface PreferencesState {
  codes: string[]
  add: (code: string) => void
  remove: (code: string) => void
  move: (from: number, to: number) => void
}

function readSaved(): string[] {
  const v = loadJSON(PREFERENCES_KEY)
  if (!Array.isArray(v)) return []
  return [...new Set(v.filter((x): x is string => typeof x === 'string' && UNI_CODE.test(x)))]
}

export const usePreferencesStore = create<PreferencesState>()((set) => ({
  codes: readSaved(),
  add: (code) => set((s) => (s.codes.includes(code) ? s : { codes: [...s.codes, code] })),
  remove: (code) => set((s) => ({ codes: s.codes.filter((c) => c !== code) })),
  move: (from, to) =>
    set((s) => {
      const n = s.codes.length
      if (from === to || from < 0 || to < 0 || from >= n || to >= n) return s
      const codes = [...s.codes]
      const [item] = codes.splice(from, 1)
      codes.splice(to, 0, item!)
      return { codes }
    }),
}))

usePreferencesStore.subscribe(({ codes }) => saveJSON(PREFERENCES_KEY, codes))
