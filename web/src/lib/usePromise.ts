import { useEffect, useState } from 'react'

/** The latest value of an async request; null while the first one is pending. */
export function usePromise<T>(
  start: (() => Promise<T>) | null,
  deps: readonly unknown[],
): { value: T | null; error: string | null } {
  const [state, setState] = useState<{ value: T | null; error: string | null }>({
    value: null,
    error: null,
  })
  useEffect(() => {
    if (!start) return
    let live = true
    start().then(
      (value) => live && setState({ value, error: null }),
      (e: unknown) =>
        live && setState({ value: null, error: e instanceof Error ? e.message : String(e) }),
    )
    return () => {
      live = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  return state
}
