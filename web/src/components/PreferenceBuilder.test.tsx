import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'

import { PreferenceBuilder } from '@/components/PreferenceBuilder'
import { formatP, walkPreferences } from '@/engine'
import { params } from '@/engine/__fixtures__/load'
import { usePreferencesStore } from '@/store/usePreferencesStore'
import { loadTestData, resetStores, setStudent } from '@/test/appData'

const student = { district: 'colombo', stream: 'PHYS', z: 1.6 } as const

beforeEach(() => {
  resetStores()
})

/** The walk comes from the engine asynchronously (a Web Worker in the browser). */
async function setup(codes: string[]) {
  const engine = loadTestData()
  setStudent({ district: 'colombo', stream: 'PHYS', z: '1.6' })
  usePreferencesStore.setState({ codes })
  render(<PreferenceBuilder />)
  if (codes.length > 0) await screen.findAllByText(/^No placement: /)
  else await screen.findByText(/Your list is empty/)
  return engine
}

function rows() {
  return within(screen.getByRole('list', { name: 'My preferences' })).getAllByRole('listitem')
}

describe('<PreferenceBuilder />', () => {
  it('shows P(placed) per slot and P(no placement) from the walk, marked approximate', async () => {
    const engine = await setup(['008G', '012T', '013A'])
    const walk = walkPreferences(engine, student, ['008G', '012T', '013A'])
    const items = rows()
    expect(items).toHaveLength(3)
    walk.slots.forEach((s, i) => {
      expect(items[i]).toHaveTextContent(
        `Chance of being placed here: ${formatP(s.p!, params.p_clamp)}`,
      )
    })
    expect(
      screen.getByText(`No placement: ${formatP(walk.none, params.p_clamp)}`),
    ).toBeInTheDocument()
    expect(screen.getAllByText('Approximate').length).toBeGreaterThan(0)
    const advice = screen.getByRole('note', { name: 'UGC advice' })
    expect(advice).toHaveTextContent(/apply for a maximum number of eligible courses/)
    expect(advice).toHaveTextContent(/Handbook 2025\/26, §1\.4, p\. 10/)
    expect(
      screen.getByText(/A course lower in your list never lowers your chance/),
    ).toBeInTheDocument()
    expect(screen.getByRole('note', { name: /unofficial estimate/i })).toBeInTheDocument()
  })

  it('reorders with the keyboard-accessible move buttons and removes', async () => {
    await setup(['008G', '012T', '013A'])
    const user = userEvent.setup()
    const second = rows()[1]!
    const name = within(second).getByRole('heading', { level: 3 }).textContent!
    await user.click(within(second).getByRole('button', { name: `Move ${name} up` }))
    expect(usePreferencesStore.getState().codes).toEqual(['012T', '008G', '013A'])
    await user.click(within(rows()[2]!).getByRole('button', { name: /^Remove / }))
    expect(usePreferencesStore.getState().codes).toEqual(['012T', '008G'])
    expect(within(rows()[0]!).getByRole('button', { name: /up$/ })).toBeDisabled()
    expect(within(rows()[1]!).getByRole('button', { name: /down$/ })).toBeDisabled()
  })

  it('each row has a drag handle that keyboard users can reach', async () => {
    await setup(['008G', '012T'])
    const handle = within(rows()[0]!).getByRole('button', { name: /^Drag to reorder / })
    expect(handle).toHaveAttribute('aria-roledescription', 'sortable')
    expect(handle).toHaveAttribute('tabindex', '0')
  })

  it('flags a course that is not eligible for the stream instead of scoring it', async () => {
    await setup(['008G', '019A'])
    expect(rows()[1]).toHaveTextContent('Skipped — not eligible for your stream')
  })

  it('has an empty state', async () => {
    await setup([])
    expect(screen.getByText(/Your list is empty/)).toBeInTheDocument()
  })
})
