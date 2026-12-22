import { act, render, screen } from '@testing-library/react'
import { beforeAll, beforeEach } from 'vitest'

import App from '@/App'
import { loadTestData, resetStores, setStudent } from '@/test/appData'

// The builder and About are lazy chunks: import them once up front, so the hash switch below
// tests routing, not how fast the test runner transforms a module.
beforeAll(async () => {
  await Promise.all([import('@/components/AboutView'), import('@/components/PreferenceBuilder')])
})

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
      await screen.findByRole('heading', { level: 1, name: 'About & accuracy' }),
    ).toBeInTheDocument()
  })
})
