// localStorage that never throws (private mode, quota, disabled storage): the app keeps
// working from memory. Only this browser ever sees these values.
export function loadJSON(key: string): unknown {
  try {
    const raw = window.localStorage.getItem(key)
    return raw === null ? null : (JSON.parse(raw) as unknown)
  } catch {
    return null
  }
}

export function saveJSON(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // storage unavailable: keep the value in memory only
  }
}
