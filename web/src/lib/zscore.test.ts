import { describe, expect, it } from 'vitest'

import { parseZScore } from './zscore'

describe('parseZScore', () => {
  it.each([
    ['1.2345', 1.2345],
    ['-3.0000', -3],
    ['3', 3],
    ['  0.5 ', 0.5],
    ['1,2345', 1.2345],
    ['−1.5', -1.5],
    ['+2.1', 2.1],
    ['.75', 0.75],
  ])('accepts %s', (text, value) => {
    expect(parseZScore(text)).toEqual({ value })
  })

  it.each([
    ['', 'required'],
    ['   ', 'required'],
    ['abc', 'format'],
    ['1.2.3', 'format'],
    ['1e2', 'format'],
    ['-', 'format'],
    ['3.0001', 'range'],
    ['-3.5', 'range'],
    ['10', 'range'],
    ['1.23456', 'decimals'],
  ])('rejects %s as %s', (text, error) => {
    expect(parseZScore(text)).toEqual({ error })
  })
})
