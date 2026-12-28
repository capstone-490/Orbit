// 50% or more AI-generated code
import { useEffect, useMemo, useState } from 'react'
import { FiChevronLeft, FiChevronRight } from 'react-icons/fi'
import {
  clearMonth,
  formatHours,
  getAvailability,
  getDefaultScheme,
  STARTER_SCHEME,
  saveDefaultScheme,
  setMonth,
  toDateKey,
  VACATION,
} from '../api/availability'
import { TYPE_LABELS, WEEKDAY_LABELS } from '../components/availability/constants'
import DayPanel from '../components/availability/DayPanel'
import SchemeEditor from '../components/availability/SchemeEditor'
import '../styles/Availability.css'

// "09:00:00" from the API -> "09:00" for <input type="time">
const toInputTime = (value) => value.slice(0, 5)

function monthDays(month) {
  const first = new Date(month.getFullYear(), month.getMonth(), 1)
  const count = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate()
  return {
    leadingBlanks: first.getDay(),
    days: Array.from(
      { length: count },
      (_, i) => new Date(first.getFullYear(), first.getMonth(), i + 1),
    ),
  }
}

function Availability() {
  const [month, setMonthDate] = useState(() => {
    const now = new Date()
    return new Date(now.getFullYear(), now.getMonth(), 1)
  })
  const [scheme, setScheme] = useState(null)
  const [schemeLoaded, setSchemeLoaded] = useState(false)
  const [byDate, setByDate] = useState(new Map())
  const [selected, setSelected] = useState(null)
  const [monthEditor, setMonthEditor] = useState(false)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)
  const [reloads, setReloads] = useState(0)

  const { leadingBlanks, days } = useMemo(() => monthDays(month), [month])
  const monthKey = toDateKey(month).slice(0, 7)
  const today = toDateKey(new Date())
  const timezone = scheme?.timezone ?? STARTER_SCHEME.timezone

  useEffect(() => {
    const controller = new AbortController()

    getDefaultScheme({ signal: controller.signal })
      .then((loaded) => {
        setScheme(loaded)
        setSchemeLoaded(true)
      })
      .catch((loadError) => {
        if (loadError.name === 'AbortError') return
        setError(loadError.message || 'Unable to load default hours.')
        setSchemeLoaded(true)
      })

    return () => controller.abort()
  }, [])

  useEffect(() => {
    const controller = new AbortController()

    getAvailability(toDateKey(days[0]), toDateKey(days.at(-1)), { signal: controller.signal })
      .then((groups) => {
        const map = new Map()
        for (const group of groups) {
          for (const date of group.dates) map.set(date, group)
        }
        setByDate(map)
      })
      .catch((loadError) => {
        if (loadError.name === 'AbortError') return
        setError(loadError.message || 'Unable to load availability.')
      })

    return () => controller.abort()
  }, [days, reloads])

  async function runAction(successMessage, action) {
    setError(null)
    setMessage(null)
    try {
      await action()
      setMessage(successMessage)
      setSelected(null)
      setMonthEditor(false)
      setReloads((count) => count + 1)
    } catch (actionError) {
      setError(actionError.message || 'Unable to save availability changes.')
    }
  }

  function changeMonth(step) {
    setSelected(null)
    setMonthEditor(false)
    setMonthDate(new Date(month.getFullYear(), month.getMonth() + step, 1))
  }

  const monthLabel = month.toLocaleDateString('en-US', { month: 'long', year: 'numeric' })

  return (
    <main className="availability-page">
      <header className="availability-header">
        <p className="eyebrow">Scheduling</p>
        <h1>Availability</h1>
        <p>
          Set the hours clients can book you. Anything you don&apos;t change uses your default
          hours.
        </p>
      </header>

      {error && (
        <p className="availability-banner availability-error" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="availability-banner availability-success" role="status">
          {message}
        </p>
      )}

      <section className="availability-card">
        <h2>Default weekly hours</h2>
        <p className="card-hint">
          Used for every week unless you set different hours for a month, week or day.
        </p>
        {schemeLoaded ? (
          <SchemeEditor
            initialScheme={
              scheme
                ? {
                    timezone: scheme.timezone,
                    blocks: scheme.blocks.map((block) => ({
                      days: block.days,
                      start_time: toInputTime(block.start_time),
                      end_time: toInputTime(block.end_time),
                    })),
                  }
                : STARTER_SCHEME
            }
            submitLabel="Save default hours"
            onSubmit={(next) =>
              runAction('Default hours saved', async () => {
                await saveDefaultScheme(next)
                setScheme(next)
              })
            }
          />
        ) : (
          <p role="status">Loading your hours...</p>
        )}
      </section>

      <section className="availability-card">
        <div className="calendar-toolbar">
          <button
            type="button"
            className="icon-button"
            aria-label="Previous month"
            onClick={() => changeMonth(-1)}
          >
            <FiChevronLeft />
          </button>
          <h2>{monthLabel}</h2>
          <button
            type="button"
            className="icon-button"
            aria-label="Next month"
            onClick={() => changeMonth(1)}
          >
            <FiChevronRight />
          </button>
          <div className="form-actions calendar-month-actions">
            <button type="button" className="secondary-button" onClick={() => setMonthEditor(true)}>
              Different hours this month
            </button>
            <button
              type="button"
              className="secondary-button"
              onClick={() =>
                runAction('Month marked as vacation', () => setMonth(monthKey, VACATION))
              }
            >
              Vacation month
            </button>
            <button
              type="button"
              className="secondary-button"
              onClick={() => runAction('Month reset', () => clearMonth(monthKey))}
            >
              Reset month
            </button>
          </div>
        </div>

        {monthEditor && (
          <SchemeEditor
            initialScheme={{ ...STARTER_SCHEME, timezone }}
            submitLabel={`Save ${monthLabel}`}
            onCancel={() => setMonthEditor(false)}
            onSubmit={(next) => runAction('Month saved', () => setMonth(monthKey, next))}
          />
        )}

        <ul className="availability-legend" aria-label="Legend">
          {Object.entries(TYPE_LABELS).map(([type, label]) => (
            <li key={type}>
              <span className={`legend-swatch day-${type}`} />
              {label}
            </li>
          ))}
        </ul>

        <div className="availability-layout">
          <div className="availability-grid">
            {WEEKDAY_LABELS.map((label) => (
              <div key={label} className="grid-heading">
                {label}
              </div>
            ))}
            {Array.from({ length: leadingBlanks }, (_, i) => (
              <div key={`blank-${i}`} className="grid-blank" />
            ))}
            {days.map((day) => {
              const key = toDateKey(day)
              const info = byDate.get(key)
              const hours = info?.availability ?? []
              return (
                <button
                  type="button"
                  key={key}
                  className={`grid-day day-${info?.type ?? 'none'} ${selected === key ? 'grid-day-selected' : ''}`}
                  disabled={key < today}
                  aria-label={`${key}: ${
                    hours.length
                      ? hours.map(([s, e]) => `${formatHours(s)} to ${formatHours(e)}`).join(', ')
                      : 'off'
                  }`}
                  onClick={() => setSelected(key)}
                >
                  <span className="grid-day-number">{day.getDate()}</span>
                  {hours.length ? (
                    hours.map(([start, end]) => (
                      <span key={start} className="grid-day-hours">
                        {formatHours(start)}–{formatHours(end)}
                      </span>
                    ))
                  ) : (
                    <span className="grid-day-hours">Off</span>
                  )}
                </button>
              )
            })}
          </div>

          {selected && (
            <DayPanel
              key={selected}
              dateKey={selected}
              info={byDate.get(selected)}
              timezone={timezone}
              onAction={runAction}
              onClose={() => setSelected(null)}
            />
          )}
        </div>
      </section>
    </main>
  )
}

export default Availability
