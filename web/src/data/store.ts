// Loads the pipeline's JSON once (after first paint) and builds the engine.
import { create } from 'zustand'

import {
  createEngine,
  type CoursesData,
  type District,
  type DistrictsData,
  type Engine,
  type Params,
  type SeriesData,
} from '@/engine'

export type DataStatus = 'idle' | 'loading' | 'ready' | 'error'

export interface DataState {
  status: DataStatus
  engine: Engine | null
  params: Params | null
  /** In UGC order. */
  districts: District[]
  error: string | null
}

export const useDataStore = create<DataState>()(() => ({
  status: 'idle',
  engine: null,
  params: null,
  districts: [],
  error: null,
}))

async function getJSON<T>(name: string): Promise<T> {
  const res = await fetch(`${import.meta.env.BASE_URL}data/${name}.json`)
  if (!res.ok) throw new Error(`${name}.json: HTTP ${res.status}`)
  return (await res.json()) as T
}

export async function loadData(): Promise<void> {
  const { status } = useDataStore.getState()
  if (status === 'loading' || status === 'ready') return
  useDataStore.setState({ status: 'loading', error: null })
  try {
    const [params, series, courses, districts] = await Promise.all([
      getJSON<Params>('params'),
      getJSON<SeriesData>('series'),
      getJSON<CoursesData>('courses'),
      getJSON<DistrictsData>('districts'),
    ])
    const engine = createEngine({ params, series, courses, districts })
    useDataStore.setState({
      status: 'ready',
      engine,
      params,
      districts: [...districts.districts].sort((a, b) => a.ugc_order - b.ugc_order),
      error: null,
    })
  } catch (e) {
    useDataStore.setState({ status: 'error', error: e instanceof Error ? e.message : String(e) })
  }
}

/** Start loading once the first paint is done, so the input form shows immediately. */
export function loadDataWhenIdle(): void {
  const run = () => void loadData()
  if (typeof window.requestIdleCallback === 'function') {
    window.requestIdleCallback(run, { timeout: 1000 })
  } else {
    window.setTimeout(run, 0)
  }
}
