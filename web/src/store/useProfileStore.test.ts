import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { PREFERENCES_KEY, usePreferencesStore } from '@/store/usePreferencesStore'
import { PROFILE_KEY, readSaved, useProfileStore } from '@/store/useProfileStore'

beforeEach(() => {
  localStorage.clear()
  useProfileStore.setState({ districtId: null, stream: null, zText: '', medium: null })
  usePreferencesStore.setState({ codes: [] })
})
afterEach(() => vi.restoreAllMocks())

describe('useProfileStore', () => {
  it('stores the student inputs and remembers them in localStorage', () => {
    const { setDistrict, setStream, setZText, setMedium } = useProfileStore.getState()
    setDistrict('kandy')
    setStream('PHYS')
    setZText('1.8123')
    setMedium('Tamil')

    const { districtId, stream, zText, medium } = useProfileStore.getState()
    expect({ districtId, stream, zText, medium }).toEqual({
      districtId: 'kandy',
      stream: 'PHYS',
      zText: '1.8123',
      medium: 'Tamil',
    })
    expect(JSON.parse(localStorage.getItem(PROFILE_KEY)!)).toEqual({
      districtId: 'kandy',
      stream: 'PHYS',
      zText: '1.8123',
      medium: 'Tamil',
    })
  })

  it('ignores saved values that are not valid', () => {
    localStorage.setItem(PROFILE_KEY, JSON.stringify({ stream: 'MUSIC', zText: 5, medium: 'x' }))
    expect(readSaved()).toEqual({ districtId: null, stream: null, zText: '', medium: null })
    localStorage.setItem(PROFILE_KEY, '{not json')
    expect(readSaved()).toEqual({ districtId: null, stream: null, zText: '', medium: null })
  })

  it('keeps working when localStorage throws (private mode, quota)', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('QuotaExceededError')
    })
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('SecurityError')
    })
    expect(() => useProfileStore.getState().setZText('1.5')).not.toThrow()
    expect(useProfileStore.getState().zText).toBe('1.5')
    expect(readSaved().zText).toBe('')
    expect(() => usePreferencesStore.getState().add('012T')).not.toThrow()
  })
})

describe('usePreferencesStore', () => {
  it('adds once, removes and moves, and remembers the list', () => {
    const { add, remove, move } = usePreferencesStore.getState()
    add('008G')
    add('012T')
    add('008G')
    add('013A')
    expect(usePreferencesStore.getState().codes).toEqual(['008G', '012T', '013A'])
    move(2, 0)
    expect(usePreferencesStore.getState().codes).toEqual(['013A', '008G', '012T'])
    move(0, 9)
    expect(usePreferencesStore.getState().codes).toEqual(['013A', '008G', '012T'])
    remove('008G')
    expect(usePreferencesStore.getState().codes).toEqual(['013A', '012T'])
    expect(JSON.parse(localStorage.getItem(PREFERENCES_KEY)!)).toEqual(['013A', '012T'])
  })
})
