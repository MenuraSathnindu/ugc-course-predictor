import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type Announcements,
  type DragEndEvent,
  type UniqueIdentifier,
} from '@dnd-kit/core'
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { ArrowDown, ArrowUp, ChevronLeft, GripVertical, Trash2 } from 'lucide-react'
import { useMemo, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { DataState } from '@/components/DataState'
import { EstimateNotice } from '@/components/EstimateNotice'
import { NeedInput } from '@/components/ResultsView'
import { useDataStore } from '@/data/store'
import type { Course, CoursePrediction, Params } from '@/engine'
import { itemName, percent } from '@/lib/format'
import { HREF } from '@/lib/route'
import { useStudent } from '@/lib/student'
import { usePromise } from '@/lib/usePromise'
import { cn } from '@/lib/utils'
import { usePreferencesStore } from '@/store/usePreferencesStore'

const iconButton =
  'inline-flex size-11 items-center justify-center rounded-lg text-ink-2 hover:bg-page disabled:opacity-35'

function Row({
  course,
  prediction,
  p,
  index,
  count,
  params,
}: {
  course: Course
  /** undefined while the walk is being computed */
  prediction: CoursePrediction | undefined
  p: number | null
  index: number
  count: number
  params: Params
}) {
  const { t } = useTranslation()
  const move = usePreferencesStore((s) => s.move)
  const remove = usePreferencesStore((s) => s.remove)
  const {
    attributes,
    listeners,
    setNodeRef,
    setActivatorNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id: course.uni_code })
  const name = itemName(course)
  const placed = p === null ? null : percent(t, p, params.p_clamp)
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn(
        'relative rounded-xl border border-line bg-card py-3 pr-2 pl-1',
        isDragging && 'z-10 shadow-lg',
      )}
    >
      <div className="flex items-start gap-1">
        <button
          type="button"
          ref={setActivatorNodeRef}
          {...attributes}
          {...listeners}
          aria-label={t('builder.drag', { name })}
          className={cn(iconButton, 'shrink-0 cursor-grab touch-none')}
        >
          <GripVertical aria-hidden="true" className="size-5" />
        </button>
        <span
          aria-hidden="true"
          className="tabular mt-2.5 w-5 shrink-0 text-right font-semibold text-ink-2"
        >
          {index + 1}
        </span>
        <div className="min-w-0 flex-1 pt-2 pl-1.5">
          <h3 className="leading-snug font-semibold text-ink">
            {course.course}
            <span className="sr-only">, </span>
            <span className="block text-sm font-normal text-ink-2">{course.university}</span>
          </h3>
          <p className="tabular mt-1 text-sm text-ink">
            {placed ? (
              <>
                <span aria-hidden="true">{t('builder.placed', { p: placed.visible })}</span>
                <span className="sr-only">{t('builder.placed', { p: placed.sr })}</span>
              </>
            ) : prediction === undefined ? (
              '…'
            ) : prediction.status === 'not_eligible' ? (
              t('builder.notEligible')
            ) : (
              t('builder.noHistory')
            )}
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-center sm:flex-row">
          <button
            type="button"
            aria-label={t('builder.up', { name })}
            disabled={index === 0}
            onClick={() => move(index, index - 1)}
            className={iconButton}
          >
            <ArrowUp aria-hidden="true" className="size-5" />
          </button>
          <button
            type="button"
            aria-label={t('builder.down', { name })}
            disabled={index === count - 1}
            onClick={() => move(index, index + 1)}
            className={iconButton}
          >
            <ArrowDown aria-hidden="true" className="size-5" />
          </button>
          <button
            type="button"
            aria-label={t('builder.remove', { name })}
            onClick={() => remove(course.uni_code)}
            className={iconButton}
          >
            <Trash2 aria-hidden="true" className="size-5" />
          </button>
        </div>
      </div>
    </li>
  )
}

export function PreferenceBuilder() {
  const { t } = useTranslation()
  const { status, predictor, courses, params } = useDataStore()
  const student = useStudent()
  const allCodes = usePreferencesStore((s) => s.codes)
  const move = usePreferencesStore((s) => s.move)
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )
  const codes = useMemo(() => allCodes.filter((c) => courses.has(c)), [courses, allCodes])
  // The walk runs in the engine worker. P(no placement) does not depend on the order, and a
  // slot's chance updates a moment after a reorder.
  const { value: walk } = usePromise(
    predictor && student ? () => predictor.walk(student, codes) : null,
    [predictor, student, codes],
  )
  const byCode = useMemo(
    () =>
      new Map(
        (walk?.predictions ?? []).map((pr, i) => [
          pr.uniCode,
          { prediction: pr, p: walk?.slots[i]?.p ?? null },
        ]),
      ),
    [walk],
  )

  const heading = (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <h1 tabIndex={-1} className="text-[26px] leading-tight font-bold text-ink">
        {t('builder.heading')}
      </h1>
      <span className="rounded-lg border border-line bg-white px-2 py-0.5 text-[13px] font-medium text-ink-2">
        {t('builder.approximate')}
      </span>
    </div>
  )

  const back = (
    <a
      href={HREF.results}
      className="-ml-2 inline-flex min-h-11 items-center gap-1 rounded-lg px-2 text-sm font-medium text-teal"
    >
      <ChevronLeft aria-hidden="true" className="size-4" />
      {t('builder.addMore')}
    </a>
  )

  // One header for every state, so the h1 is never re-mounted (focus stays on it).
  const frame = (body: ReactNode) => (
    <div className="space-y-4">
      <div>
        {back}
        {heading}
      </div>
      <EstimateNotice />
      {body}
    </div>
  )
  if (status !== 'ready' || !predictor || !params) return frame(<DataState />)
  if (!student) return frame(<NeedInput />)

  const nameOf = (id: UniqueIdentifier) => {
    const c = courses.get(String(id))
    return c ? itemName(c) : String(id)
  }
  const pos = (id: UniqueIdentifier | undefined) =>
    id === undefined ? 0 : codes.indexOf(String(id)) + 1
  const total = codes.length
  const announcements: Announcements = {
    onDragStart: ({ active }) =>
      t('builder.dnd.start', { name: nameOf(active.id), pos: pos(active.id), total }),
    onDragOver: ({ active, over }) =>
      over
        ? t('builder.dnd.over', { name: nameOf(active.id), pos: pos(over.id), total })
        : undefined,
    onDragEnd: ({ active, over }) =>
      t('builder.dnd.end', { name: nameOf(active.id), pos: pos(over?.id ?? active.id), total }),
    onDragCancel: ({ active }) =>
      t('builder.dnd.cancel', { name: nameOf(active.id), pos: pos(active.id) }),
  }
  const onDragEnd = ({ active, over }: DragEndEvent) => {
    if (!over || active.id === over.id) return
    move(codes.indexOf(String(active.id)), codes.indexOf(String(over.id)))
  }
  const none = walk ? percent(t, walk.none, params.p_clamp) : null

  return frame(
    <>
      <aside
        role="note"
        aria-labelledby="ugc-advice"
        className="rounded-xl border border-line bg-card p-4"
      >
        <h2 id="ugc-advice" className="font-semibold text-ink">
          {t('builder.adviceTitle')}
        </h2>
        <p className="mt-1 text-ink">
          {t('builder.advice')}{' '}
          <span className="text-sm text-ink-2">({t('builder.adviceSource')})</span>
        </p>
      </aside>
      <p className="text-ink">{t('builder.how')}</p>

      {codes.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[#8a8a85] bg-card p-4">
          <p>{t('builder.empty')}</p>
          <a
            href={HREF.results}
            className="mt-3 inline-flex min-h-11 items-center rounded-lg bg-teal px-4 font-medium text-white"
          >
            {t('builder.addMore')}
          </a>
        </div>
      ) : (
        <>
          <DndContext
            sensors={sensors}
            collisionDetection={closestCenter}
            onDragEnd={onDragEnd}
            accessibility={{
              announcements,
              screenReaderInstructions: { draggable: t('builder.dnd.instructions') },
            }}
          >
            <SortableContext items={codes} strategy={verticalListSortingStrategy}>
              <ol aria-label={t('builder.listLabel')} className="space-y-2">
                {codes.map((code, i) => (
                  <Row
                    key={code}
                    course={courses.get(code)!}
                    prediction={byCode.get(code)?.prediction}
                    p={byCode.get(code)?.p ?? null}
                    index={i}
                    count={codes.length}
                    params={params}
                  />
                ))}
              </ol>
            </SortableContext>
          </DndContext>
          <div className="rounded-xl border border-line bg-card p-4">
            {none && (
              <p className="tabular text-lg font-semibold text-ink">
                <span aria-hidden="true">{t('builder.none', { p: none.visible })}</span>
                <span className="sr-only">{t('builder.none', { p: none.sr })}</span>
              </p>
            )}
            <p className="mt-1 text-sm text-ink-2">{t('builder.approxNote')}</p>
          </div>
        </>
      )}
    </>,
  )
}
