import { describe, expect, it } from 'vitest'

import { walkPreferences, type Student } from '@/engine'
import { buildResults } from '@/lib/results'
import { loadTestData } from '@/test/appData'

import { localPredictor } from './predictor'
import { respond } from './protocol'

const student: Student = { district: 'kandy', stream: 'PHYS', z: 1.6 }
const codes = ['008G', '012T', '019A']

describe('predictor (the engine behind an async API, run in a Web Worker in the browser)', () => {
  it('returns exactly the engine results and walk', async () => {
    const engine = loadTestData()
    const p = localPredictor(engine)
    expect(await p.results(student)).toEqual(buildResults(engine, student))
    expect(await p.walk(student, codes)).toEqual(walkPreferences(engine, student, codes))
  })

  it('worker protocol: answers each request by id and reports errors', () => {
    const engine = loadTestData()
    expect(respond(engine, { id: 1, type: 'results', student })).toEqual({
      id: 1,
      ok: true,
      value: buildResults(engine, student),
    })
    expect(respond(engine, { id: 2, type: 'walk', student, codes })).toEqual({
      id: 2,
      ok: true,
      value: walkPreferences(engine, student, codes),
    })
    expect(respond(engine, { id: 3, type: 'walk', student, codes: ['999Z'] })).toEqual({
      id: 3,
      ok: false,
      error: 'unknown Uni-Code 999Z',
    })
  })
})
