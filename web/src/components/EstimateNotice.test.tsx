import { render, screen } from '@testing-library/react'

import { EstimateNotice } from '@/components/EstimateNotice'

describe('<EstimateNotice />', () => {
  it('says the result is an unofficial estimate from past cut-offs', () => {
    render(<EstimateNotice />)

    const notice = screen.getByRole('note', { name: /unofficial estimate/i })
    expect(notice).toHaveTextContent(
      'Estimate based on past UGC cut-offs. Not an official UGC decision. Cut-offs change every year.',
    )
  })

  it('links to the official UGC site', () => {
    render(<EstimateNotice />)

    const link = screen.getByRole('link', { name: /ugc\.ac\.lk/i })
    expect(link).toHaveAttribute('href', 'https://www.ugc.ac.lk')
  })

  it('never describes itself as official', () => {
    render(<EstimateNotice />)

    const text = screen.getByRole('note').textContent ?? ''
    expect(text).not.toMatch(/\bofficial (result|selection|prediction)\b/i)
  })
})
