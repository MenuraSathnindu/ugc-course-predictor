import {
  createEngine,
  type CoursesData,
  type DistrictsData,
  type Engine,
  type Params,
  type SeriesData,
} from '@/engine'

export async function getJSON<T>(base: string, name: string): Promise<T> {
  const res = await fetch(`${base}data/${name}.json`)
  if (!res.ok) throw new Error(`${name}.json: HTTP ${res.status}`)
  return (await res.json()) as T
}

/** Fetch the four data files and build the engine (in the worker, or as a fallback). */
export async function loadEngine(base: string): Promise<Engine> {
  const [params, series, courses, districts] = await Promise.all([
    getJSON<Params>(base, 'params'),
    getJSON<SeriesData>(base, 'series'),
    getJSON<CoursesData>(base, 'courses'),
    getJSON<DistrictsData>(base, 'districts'),
  ])
  return createEngine({ params, series, courses, districts })
}
