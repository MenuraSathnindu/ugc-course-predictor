import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { NoteBadges } from '@/components/NoteBadges'
import { NOTE_KEYS, type Note } from '@/engine'

describe('<NoteBadges />', () => {
  it('renders every note from the engine as readable text', () => {
    const notes: Note[] = NOTE_KEYS.map((key) =>
      key === 'medium'
        ? { key, i18nKey: `notes.${key}`, values: { medium: 'English' } }
        : { key, i18nKey: `notes.${key}` },
    )
    render(<NoteBadges notes={notes} />)
    const items = screen.getAllByRole('listitem')
    expect(items).toHaveLength(NOTE_KEYS.length)
    for (const text of [
      'Aptitude or practical test required',
      'Check the subject requirements in the UGC Handbook',
      'Selected on all-island merit',
      /Low confidence/,
      'Check eligibility in the UGC Handbook',
      'ET cut-offs have risen two years running; this estimate may be low',
      'Taught in English; check the UGC Handbook',
    ]) {
      expect(screen.getByText(text)).toBeInTheDocument()
    }
  })

  it('renders nothing without notes', () => {
    const { container } = render(<NoteBadges notes={[]} />)
    expect(container).toBeEmptyDOMElement()
  })
})
