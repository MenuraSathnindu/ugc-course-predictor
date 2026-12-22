import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'

import { Footer } from '@/components/Footer'
import { params } from '@/engine/__fixtures__/load'
import { loadTestData, resetStores } from '@/test/appData'

beforeEach(() => resetStores())

describe('<Footer />', () => {
  it('credits the UGC data, shows the data version and links the code and About page', () => {
    loadTestData()
    render(<Footer />)
    expect(
      screen.getByRole('link', { name: 'University Grants Commission, Sri Lanka' }),
    ).toHaveAttribute('href', 'https://www.ugc.ac.lk')
    const short = params.data_version.replace('sha256:', '').slice(0, 8)
    expect(screen.getByText(new RegExp(`Data version ${short}`))).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open source · MIT' })).toHaveAttribute(
      'href',
      'https://github.com/MenuraSathnindu/ugc-course-predictor',
    )
    expect(screen.getByRole('link', { name: 'About & accuracy' })).toHaveAttribute(
      'href',
      '#/about',
    )
  })
})
