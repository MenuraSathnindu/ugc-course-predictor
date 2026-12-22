// Test helpers: the real committed data, an engine built from it, and the app stores.
import { localPredictor } from '@/data/predictor'
import { useDataStore } from '@/data/store'
import { createEngine, type CoursesData, type Medium, type Stream } from '@/engine'
import { coursesData, districtsData, params, seriesData } from '@/engine/__fixtures__/load'
import { usePreferencesStore } from '@/store/usePreferencesStore'
import { useProfileStore } from '@/store/useProfileStore'

export function loadTestData(courses: CoursesData = coursesData) {
  const engine = createEngine({ params, series: seriesData, courses, districts: districtsData })
  useDataStore.setState({
    status: 'ready',
    predictor: localPredictor(engine),
    courses: engine.courses,
    params,
    districts: districtsData.districts,
    error: null,
  })
  return engine
}

export function setStudent(s: { district: string; stream: Stream; z: string; medium?: Medium }) {
  useProfileStore.setState({
    districtId: s.district,
    stream: s.stream,
    zText: s.z,
    medium: s.medium ?? null,
  })
}

export function resetStores() {
  useDataStore.setState({
    status: 'idle',
    predictor: null,
    courses: new Map(),
    params: null,
    districts: [],
    error: null,
  })
  useProfileStore.setState({ districtId: null, stream: null, zText: '', medium: null })
  usePreferencesStore.setState({ codes: [] })
  window.location.hash = ''
}
