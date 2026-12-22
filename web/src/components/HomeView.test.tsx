import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'

import { HomeView } from '@/components/HomeView'
import { useProfileStore } from '@/store/useProfileStore'
import { loadTestData, resetStores } from '@/test/appData'

beforeEach(() => {
  resetStores()
  loadTestData()
})

async function fill(z: string) {
  const user = userEvent.setup()
  render(<HomeView />)
  await user.selectOptions(screen.getByLabelText('District'), 'kandy')
  await user.selectOptions(screen.getByLabelText('A/L stream'), 'PHYS')
  const input = screen.getByLabelText('Z-score')
  await user.clear(input)
  if (z) await user.type(input, z)
  await user.click(screen.getByRole('button', { name: 'See my estimated options' }))
  return { user, input }
}

describe('<HomeView /> input', () => {
  it('asks about the 2026/27 intake and labels every input', () => {
    render(<HomeView />)
    expect(
      screen.getByRole('heading', { level: 1, name: 'Estimate your 2026/27 university options' }),
    ).toBeInTheDocument()
    for (const label of ['District', 'A/L stream', 'Z-score', 'Medium (optional)']) {
      expect(screen.getByLabelText(label)).toBeInTheDocument()
    }
    expect(screen.getByLabelText('Z-score')).toHaveAttribute('inputmode', 'decimal')
  })

  it('lists districts in UGC order and the seven stream options', () => {
    render(<HomeView />)
    const districts = within(screen.getByLabelText('District')).getAllByRole('option')
    expect(districts.slice(1, 4).map((o) => o.textContent)).toEqual([
      'Colombo',
      'Gampaha',
      'Kalutara',
    ])
    expect(districts).toHaveLength(26)
    const streams = within(screen.getByLabelText('A/L stream')).getAllByRole('option')
    expect(streams.slice(1).map((o) => o.textContent)).toEqual([
      'Arts',
      'Commerce',
      'Biological Science',
      'Physical Science',
      'Engineering Technology',
      'Biosystems Technology',
      'Other subject combination',
    ])
  })

  it('explains "Other subject combination" from the Handbook when it is chosen', async () => {
    const user = userEvent.setup()
    render(<HomeView />)
    const select = screen.getByLabelText('A/L stream')
    expect(screen.queryByText(/other relevant subject combinations/)).not.toBeInTheDocument()
    await user.selectOptions(select, 'OTHER')
    const hint = screen.getByText(/other relevant subject combinations/)
    expect(hint).toHaveTextContent(/Handbook 2025\/26, §2\.2\.8/)
    expect(select).toHaveAccessibleDescription(expect.stringContaining('subject combination'))
  })

  it.each([
    ['', 'Enter your Z-score'],
    ['abc', 'Enter a number, like 1.2345'],
    ['3.5', 'A Z-score is between -3.0000 and 3.0000'],
    ['1.23456', 'Use at most 4 decimal places'],
  ])('shows an inline error for %j', async (z, message) => {
    const { input } = await fill(z)
    expect(screen.getByText(message)).toBeInTheDocument()
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(input).toHaveAccessibleDescription(expect.stringContaining(message))
    expect(window.location.hash).not.toBe('#/results')
  })

  it('asks for a district and a stream', async () => {
    const user = userEvent.setup()
    render(<HomeView />)
    await user.type(screen.getByLabelText('Z-score'), '1.5')
    await user.click(screen.getByRole('button', { name: 'See my estimated options' }))
    expect(screen.getByText('Choose your district')).toBeInTheDocument()
    expect(screen.getByText('Choose your A/L stream')).toBeInTheDocument()
  })

  it('accepts a comma decimal, stores the inputs and opens the results', async () => {
    await fill('1,2345')
    expect(useProfileStore.getState()).toMatchObject({
      districtId: 'kandy',
      stream: 'PHYS',
      zText: '1.2345',
    })
    expect(window.location.hash).toBe('#/results')
  })

  it('explains how the district is decided, citing Handbook 1.5', async () => {
    const user = userEvent.setup()
    render(<HomeView />)
    await user.click(screen.getByRole('button', { name: 'How is my district decided?' }))
    const dialog = screen.getByRole('dialog', { name: 'How is my district decided?' })
    expect(within(dialog).getByText(/studied longest during the 3 years/)).toBeInTheDocument()
    expect(within(dialog).getByText(/permanent residence/)).toBeInTheDocument()
    expect(within(dialog).getByText(/Handbook 2025\/26, §1\.5/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})
