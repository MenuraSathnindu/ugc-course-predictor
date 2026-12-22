import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterEach } from 'vitest'

import '@/i18n'

// Views render the full real result list; give findBy* room on slow CI runners.
configure({ asyncUtilTimeout: 10_000 })

afterEach(() => {
  cleanup()
})
