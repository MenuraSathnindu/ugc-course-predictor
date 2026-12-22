import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'

import { AboutView } from '@/components/AboutView'
import { loadTestData, resetStores } from '@/test/appData'

beforeEach(() => {
  resetStores()
  loadTestData()
})

describe('<AboutView />', () => {
  it('gives the back-test numbers in plain English, from params.accuracy', () => {
    render(<AboutView />)
    expect(screen.getByRole('heading', { level: 1, name: 'About & accuracy' })).toBeInTheDocument()
    expect(
      screen.getByText(/courses marked Safe, 92 in 100 students were selected/),
    ).toBeInTheDocument()
    expect(screen.getByText(/Unlikely, 5 in 100 were selected/)).toBeInTheDocument()
    expect(
      screen.getByText(/80% range held the real 2025\/26 cut-off 83 times in 100/),
    ).toBeInTheDocument()
    expect(screen.getByText(/typical miss was 0\.10 Z-score/)).toBeInTheDocument()
    expect(
      screen.getByText(/rose by about 0\.14 in 2024\/25 and 0\.17 in 2025\/26/),
    ).toBeInTheDocument()
    expect(screen.getByRole('note', { name: /unofficial estimate/i })).toBeInTheDocument()
  })
})
