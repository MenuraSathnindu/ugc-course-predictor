import { act, render, screen } from '@testing-library/react'
import { beforeEach } from 'vitest'

import App from '@/App'
import { loadTestData, resetStores, setStudent } from '@/test/appData'

beforeEach(() => {
  resetStores()
  loadTestData()
})

describe('<App />', () => {
  it('opens on the input view with the site name and the estimate notice', () => {
    render(<App />)

    expect(screen.getByRole('link', { name: 'UGC Course Predictor — home' })).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { level: 1, name: 'Estimate your 2026/27 university options' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('note', { name: /unofficial estimate/i })).toBeInTheDocument()
  })

  it('switches views with the hash and keeps one h1 per view', async () => {
    setStudent({ district: 'colombo', stream: 'PHYS', z: '1.6' })
    render(<App />)
    act(() => {
      window.location.hash = '#/results'
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Your estimated options' }),
    ).toBeInTheDocument()
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    expect(screen.getByRole('note', { name: /unofficial estimate/i })).toBeInTheDocument()

    act(() => {
      window.location.hash = '#/about'
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })
    expect(
      // lazy-loaded chunk: allow for a slow first import under a busy test run
      await screen.findByRole('heading', { level: 1, name: 'About & accuracy' }, { timeout: 5000 }),
    ).toBeInTheDocument()
  })
})
