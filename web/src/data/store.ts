// App data: the small JSON files on the main thread (districts for the form, course names,
// params for labels and the About page) and a predictor backed by the engine worker.
import { create } from 'zustand'

import type { Course, CoursesData, District, DistrictsData, Params } from '@/engine'

import { getJSON, loadEngine } from './loadEngine'
import { localPredictor, type Predictor } from './predictor'
import { startWorkerPredictor } from './workerPredictor'

export type DataStatus = 'idle' | 'loading' | 'ready' | 'error'

export interface DataState {
  status: DataStatus
  predictor: Predictor | null
  courses: Map<string, Course>
  params: Params | null
  /** In UGC order; filled as soon as districts.json arrives. */
  districts: District[]
  error: string | null
}

export const useDataStore = create<DataState>()(() => ({
  status: 'idle',
  predictor: null,
  courses: new Map(),
  params: null,
  districts: [],
  error: null,
}))

function startPredictor(base: string): Promise<Predictor> {
  if (typeof Worker === 'function') return startWorkerPredictor(base)
  return loadEngine(base).then(localPredictor)
}

export async function loadData(): Promise<void> {
  const { status } = useDataStore.getState()
  if (status === 'loading' || status === 'ready') return
  useDataStore.setState({ status: 'loading', error: null })
  const base = new URL(import.meta.env.BASE_URL, window.location.href).href
  try {
    const predictor = startPredictor(base)
    const districts = getJSON<DistrictsData>(base, 'districts').then((d) => {
      useDataStore.setState({
        districts: [...d.districts].sort((a, b) => a.ugc_order - b.ugc_order),
      })
      return d
    })
    const [params, courses, d] = await Promise.all([
      getJSON<Params>(base, 'params'),
      getJSON<CoursesData>(base, 'courses'),
      districts,
    ])
    if (courses.data_version !== params.data_version || d.data_version !== params.data_version) {
      throw new Error('data files come from different pipeline runs')
    }
    useDataStore.setState({
      params,
      courses: new Map(courses.courses.map((c) => [c.uni_code, c])),
    })
    useDataStore.setState({ status: 'ready', predictor: await predictor })
  } catch (e) {
    useDataStore.setState({ status: 'error', error: e instanceof Error ? e.message : String(e) })
  }
}

/** Start loading once the first paint is done, so the input form shows at once. */
export function loadDataWhenIdle(): void {
  const run = () => void loadData()
  if (typeof window.requestIdleCallback === 'function') {
    window.requestIdleCallback(run, { timeout: 500 })
  } else {
    window.setTimeout(run, 0)
  }
}
