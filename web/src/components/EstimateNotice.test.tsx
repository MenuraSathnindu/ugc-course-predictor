import { render, screen } from '@testing-library/react'

import { EstimateNotice } from '@/components/EstimateNotice'

describe('<EstimateNotice />', () => {
  it('says the result is an unofficial estimate', () => {
    render(<EstimateNotice />)

    const notice = screen.getByRole('note', { name: /unofficial estimate/i })
    expect(notice).toBeInTheDocument()
  })

  it('states it is not affiliated with the UGC and links to the official site', () => {
    render(<EstimateNotice />)

    expect(
      screen.getByText(/not affiliated with.*University Grants Commission/i),
    ).toBeInTheDocument()
    const link = screen.getByRole('link', { name: /ugc\.ac\.lk/i })
    expect(link).toHaveAttribute('href', 'https://www.ugc.ac.lk')
  })

  it('never describes itself as official', () => {
    render(<EstimateNotice />)

    const text = screen.getByRole('note').textContent ?? ''
    expect(text).not.toMatch(/\bofficial (result|selection|prediction)\b/i)
  })
})
