// Web Worker: loads the cut-off data, builds the engine once and answers requests.
import type { Engine } from '@/engine'

import { loadEngine } from './loadEngine'
import { respond, type InitMessage, type InitReply, type Request } from './protocol'

const scope = self as unknown as {
  postMessage(message: unknown): void
  onmessage: ((event: MessageEvent<InitMessage | Request>) => void) | null
}

let engine: Engine | null = null

scope.onmessage = (event) => {
  const msg = event.data
  if (msg.type === 'init') {
    loadEngine(msg.base).then(
      (e) => {
        engine = e
        scope.postMessage({ type: 'ready' } satisfies InitReply)
      },
      (err: unknown) =>
        scope.postMessage({
          type: 'failed',
          error: err instanceof Error ? err.message : String(err),
        } satisfies InitReply),
    )
    return
  }
  if (engine) scope.postMessage(respond(engine, msg))
  else scope.postMessage({ id: msg.id, ok: false, error: 'engine not ready' })
}
