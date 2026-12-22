import type { Course, CourseSeries, Stream } from './types'

export interface Eligibility {
  /** Show the course to this student. Uncertain courses are always shown, never hidden. */
  shown: boolean
  /** Cut-off series the student competes in (several for a split course). */
  series: CourseSeries[]
  /** Streams not settled by the maintainer: show "check eligibility in the Handbook". */
  uncertain: boolean
}

/**
 * Stream filter from course_stream + stream_quota_series (resolved in courses.json).
 * A student competes in every series whose streams include theirs; an
 * eligibility-uncertain course is shown to every stream, with all its series.
 */
export function eligibility(course: Course, stream: Stream): Eligibility {
  if (course.eligibility_uncertain) {
    return { shown: true, series: [...course.series], uncertain: true }
  }
  const series = course.series.filter((s) => s.streams.includes(stream))
  return { shown: series.length > 0, series, uncertain: false }
}
