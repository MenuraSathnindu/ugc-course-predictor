import { useProfileStore } from '@/store/useProfileStore'

describe('useProfileStore', () => {
  beforeEach(() => {
    useProfileStore.setState({ districtId: null, stream: null, zScore: null })
  })

  it('starts empty', () => {
    const { districtId, stream, zScore } = useProfileStore.getState()
    expect({ districtId, stream, zScore }).toEqual({ districtId: null, stream: null, zScore: null })
  })

  it('stores the student inputs', () => {
    const { setDistrict, setStream, setZScore } = useProfileStore.getState()
    setDistrict('kandy')
    setStream('physical-science')
    setZScore(1.8123)

    const { districtId, stream, zScore } = useProfileStore.getState()
    expect({ districtId, stream, zScore }).toEqual({
      districtId: 'kandy',
      stream: 'physical-science',
      zScore: 1.8123,
    })
  })
})
