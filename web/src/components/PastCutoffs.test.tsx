import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { PastCutoffs } from '@/components/PastCutoffs'
import { Sparkline } from '@/components/Sparkline'
import type { PastCutoff } from '@/engine'

const history: PastCutoff[] = [
  { year: '2021/2022', status: 'not_offered', z: null },
  { year: '2022/2023', status: 'nqc', z: null },
  { year: '2023/2024', status: 'value', z: 1.1372 },
  { year: '2024/2025', status: 'value', z: 1.1361 },
  { year: '2025/2026', status: 'value', z: 1.245 },
]

describe('past cut-offs', () => {
  it('sparkline: hidden from screen readers, with a text equivalent giving each gap reason', () => {
    const { container } = render(<Sparkline history={history} z={1.2} />)
    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
    const text = screen.getByText(/Past cut-offs for your district/)
    expect(text).toHaveTextContent('2021/22: course not offered that year')
    expect(text).toHaveTextContent('2022/23: no qualified candidates')
    expect(text).toHaveTextContent('2025/26: 1.2450')
    expect(text).toHaveTextContent('Your Z-score: 1.2000')
    // a gap in the line where there is no value: one path segment, 3 points
    expect(container.querySelectorAll('path[data-segment]')).toHaveLength(1)
  })

  it('table: 4-decimal cut-offs and the reason for each gap', async () => {
    const user = userEvent.setup()
    render(<PastCutoffs history={history} />)
    await user.click(screen.getByText('Past cut-offs'))
    const table = screen.getByRole('table')
    const rows = within(table).getAllByRole('row').slice(1)
    expect(rows.map((r) => r.textContent)).toEqual([
      '2021/22Course not offered that year',
      '2022/23No qualified candidates',
      '2023/241.1372',
      '2024/251.1361',
      '2025/261.2450',
    ])
  })
})
