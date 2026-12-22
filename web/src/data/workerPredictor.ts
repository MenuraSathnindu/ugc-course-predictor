import type { PreferenceResult, Student } from '@/engine'
import type { Results } from '@/lib/results'

import type { Predictor } from './predictor'
import type { InitReply, Request, Response } from './protocol'

type RequestBody = Request extends infer R ? (R extends Request ? Omit<R, 'id'> : never) : never
type Pending = { resolve: (v: never) => void; reject: (e: Error) => void }

/** Start the engine worker; resolves once its data is loaded and the engine is built. */
export function startWorkerPredictor(base: string): Promise<Predictor> {
  const worker = new Worker(new URL('./engine.worker.ts', import.meta.url), { type: 'module' })
  const pending = new Map<number, Pending>()
  let nextId = 1

  return new Promise((resolve, reject) => {
    worker.onerror = (e) => reject(new Error(e.message || 'engine worker failed'))
    worker.onmessage = (event: MessageEvent<InitReply | Response>) => {
      const msg = event.data
      if ('type' in msg) {
        if (msg.type === 'failed') reject(new Error(msg.error))
        else resolve(predictor)
        return
      }
      const p = pending.get(msg.id)
      if (!p) return
      pending.delete(msg.id)
      if (msg.ok) p.resolve(msg.value as never)
      else p.reject(new Error(msg.error))
    }
    const ask = <T>(req: RequestBody) =>
      new Promise<T>((res, rej) => {
        const id = nextId++
        pending.set(id, { resolve: res as (v: never) => void, reject: rej })
        worker.postMessage({ ...req, id })
      })
    const predictor: Predictor = {
      results: (student: Student) => ask<Results>({ type: 'results', student }),
      walk: (student: Student, codes: string[]) =>
        ask<PreferenceResult>({ type: 'walk', student, codes }),
    }
    worker.postMessage({ type: 'init', base })
  })
}
