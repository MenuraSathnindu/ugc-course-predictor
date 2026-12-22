import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'

import { ResultsView } from '@/components/ResultsView'
import { formatP } from '@/engine'
import { coursesData, params } from '@/engine/__fixtures__/load'
import { buildResults } from '@/lib/results'
import { usePreferencesStore } from '@/store/usePreferencesStore'
import { loadTestData, resetStores, setStudent } from '@/test/appData'

beforeEach(() => {
  resetStores()
})

/** Results come from the engine asynchronously (a Web Worker in the browser). */
const ready = () => screen.findByText(/^Showing \d+ of \d+ courses$/)

async function renderPhys() {
  const engine = loadTestData()
  setStudent({ district: 'colombo', stream: 'PHYS', z: '1.6' })
  render(<ResultsView />)
  await ready()
  return buildResults(engine, { district: 'colombo', stream: 'PHYS', z: 1.6 })
}

describe('<ResultsView />', () => {
  it('always shows the estimate notice', async () => {
    await renderPhys()
    expect(screen.getByRole('note', { name: /unofficial estimate/i })).toHaveTextContent(
      'Not an official UGC decision',
    )
  })

  it('renders cards sorted by probability with label, p, distance and the 2026/27 range', async () => {
    const r = await renderPhys()
    const list = screen.getByRole('list', { name: 'Estimated options' })
    const cards = within(list).getAllByRole('article')
    expect(cards).toHaveLength(r.scored.length)
    const first = r.scored[0]!
    const card = cards[0]!
    expect(within(card).getByRole('heading', { level: 3 })).toHaveTextContent(first.course.course)
    const chip = `${first.prediction.label} · ${formatP(first.prediction.p!, params.p_clamp)}`
    expect(within(card).getByText(chip)).toBeInTheDocument()
    expect(card).toHaveTextContent(
      /(above|below|exactly at) the 2025\/26 cut-off for your district/,
    )
    expect(card).toHaveTextContent(
      /2026\/27 cut-off: probably between -?\d\.\d\d and -?\d\.\d\d \(80% range\)/,
    )
  })

  it('collapses Unlikely courses into their own section, never hiding them', async () => {
    const r = await renderPhys()
    const user = userEvent.setup()
    expect(
      screen.getByText(
        "Unlikely this year, based on past cut-offs. Keep one in your list only if you'd accept it.",
      ),
    ).toBeInTheDocument()
    const toggle = screen.getByRole('button', {
      name: `Show ${r.unlikely.length} unlikely courses`,
    })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('list', { name: 'Unlikely courses' })).not.toBeInTheDocument()
    await user.click(toggle)
    const unlikely = screen.getByRole('list', { name: 'Unlikely courses' })
    expect(within(unlikely).getAllByRole('article')).toHaveLength(r.unlikely.length)
  })

  it('filters by label and search, with counts', async () => {
    const r = await renderPhys()
    const user = userEvent.setup()
    const total = r.scored.length + r.unlikely.length + r.noHistory.length
    expect(screen.getByText(`Showing ${total} of ${total} courses`)).toBeInTheDocument()
    const likelyCount = r.scored.filter((x) => x.prediction.label === 'Likely').length
    // Role queries scoped to the filter controls: a role query over ~100 cards is slow in jsdom.
    const labels = within(screen.getByRole('group', { name: 'Label' }))
    const likely = labels.getByRole('button', { name: `Likely (${likelyCount})` })
    await user.click(likely)
    expect(likely).toHaveAttribute('aria-pressed', 'true')
    expect(
      await screen.findByText(`Showing ${likelyCount} of ${total} courses`),
    ).toBeInTheDocument()
    await user.click(screen.getByText('Clear filters'))
    // one change event (typing would re-render ~100 cards per keystroke in jsdom)
    await user.click(screen.getByLabelText('Search courses or universities'))
    await user.paste('zzzz-nothing')
    expect(await screen.findByText('No courses match these filters.')).toBeInTheDocument()
  }, 60_000) // renders the full real list three times; slow under coverage in jsdom

  it('shows courses without past cut-offs in their own section, not scored', async () => {
    const fake = {
      ...coursesData.courses.find((c) => c.uni_code === '013A')!,
      uni_code: '999Z',
      course_id: 'no-such-course',
      course: 'BRAND NEW COURSE',
    }
    loadTestData({ ...coursesData, courses: [...coursesData.courses, fake] })
    setStudent({ district: 'colombo', stream: 'PHYS', z: '1.6' })
    render(<ResultsView />)
    await ready()
    const section = screen.getByRole('region', { name: 'New course — no past cut-offs' })
    expect(within(section).getByText(/brand new course/i)).toBeInTheDocument()
    expect(within(section).getByText('Not scored')).toBeInTheDocument()
  })

  it('says which cut-off series a split course used', async () => {
    loadTestData()
    setStudent({ district: 'colombo', stream: 'COMMERCE', z: '1.25' })
    render(<ResultsView />)
    await ready()
    const card = screen.getByRole('article', { name: /management studies \(tv\).*022R/i })
    expect(card).toHaveTextContent(/Cut-off series: (Commerce|Any stream) quota/)
  })

  it('adds and removes a course from my list', async () => {
    const r = await renderPhys()
    const user = userEvent.setup()
    const first = r.scored[0]!
    const card = screen.getAllByRole('article')[0]!
    await user.click(within(card).getByRole('button', { name: 'Add to my list' }))
    expect(usePreferencesStore.getState().codes).toEqual([first.course.uni_code])
    expect(screen.getByRole('link', { name: /My list \(1\)/ })).toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'In my list — remove' }))
    expect(usePreferencesStore.getState().codes).toEqual([])
  })

  it('asks for inputs when there is no valid student profile', () => {
    loadTestData()
    render(<ResultsView />)
    expect(screen.getByRole('link', { name: 'Enter your details' })).toHaveAttribute('href', '#/')
  })
})
