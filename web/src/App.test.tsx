import { render, screen } from '@testing-library/react'

import App from '@/App'

describe('<App />', () => {
  it('renders the app title', () => {
    render(<App />)

    expect(
      screen.getByRole('heading', { level: 1, name: /ugc course predictor/i }),
    ).toBeInTheDocument()
  })

  it('always shows the estimate notice', () => {
    render(<App />)

    expect(screen.getByRole('note', { name: /unofficial estimate/i })).toBeInTheDocument()
  })
})
