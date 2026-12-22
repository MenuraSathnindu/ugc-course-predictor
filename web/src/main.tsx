import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import '@/i18n'
import './index.css'
import App from './App.tsx'
import { loadDataWhenIdle } from './data/store'

const rootElement = document.getElementById('root')
if (!rootElement) throw new Error('Root element #root not found')

createRoot(rootElement).render(
  <StrictMode>
    <App />
  </StrictMode>,
)

// The cut-off data is fetched after the first paint, so the form shows at once.
loadDataWhenIdle()
