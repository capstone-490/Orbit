// 50% or more AI-generated code
import { useEffect, useMemo, useState } from 'react'
import { FiChevronLeft, FiChevronRight, FiPlus, FiX } from 'react-icons/fi'
import {
  addBreaks,
  clearBreaks,
  clearDay,
  clearMonth,
  clearWeek,
  formatHours,
  getAvailability,
  getDefaultScheme,
  STARTER_SCHEME,
  saveDefaultScheme,
  schemeError,
  setDay,
  setMonth,
  setWeek,
  toDateKey,
  VACATION,
  WEEKDAYS,
  WORK_WEEK,
  windowsError,
} from '../services/AvailabilityApi'
import '../styles/Availability.css'

const WEEKDAY_LABELS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const TIMEZONES = [
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'America/Toronto',
  'America/Vancouver',
]
const TYPE_LABELS = { default: 'Default hours', normal: 'Custom hours', vacation: 'Vacation / off' }

// "09:00:00" from the API -> "09:00" for <input type="time">
const toInputTime = (value) => value.slice(0, 5)

function SchemeEditor({ initialScheme, submitLabel, onSubmit, onCancel }) {
  const [scheme, setScheme] = useState(initialScheme)
  const [error, setError] = useState(null)

  function updateBlock(index, changes) {
    setScheme((current) => ({
      ...current,
      blocks: current.blocks.map((block, i) => (i === index ? { ...block, ...changes } : block)),
    }))
  }

  function toggleDay(index, day) {
    const { days } = scheme.blocks[index]
    const next = days.includes(day) ? days.filter((d) => d !== day) : [...days, day]
    updateBlock(index, { days: WEEKDAYS.filter((d) => next.includes(d)) })
  }

  function handleSubmit(event) {
    event.preventDefault()
    const problem = schemeError(scheme)
    setError(problem)
    if (!problem) onSubmit(scheme)
  }

  return (
    <form className="scheme-editor" onSubmit={handleSubmit}>
      <label className="field">
        <span>Timezone</span>
        <select
          value={scheme.timezone}
          onChange={(event) => setScheme({ ...scheme, timezone: event.target.value })}
        >
          {TIMEZONES.map((zone) => (
            <option key={zone} value={zone}>
              {zone.replace('America/', '').replace('_', ' ')}
            </option>
          ))}
        </select>
      </label>

      {scheme.blocks.map((block, index) => (
        <fieldset className="scheme-block" key={index}>
          <legend className="visually-hidden">Time block {index + 1}</legend>
          <div className="day-chips">
            {WEEKDAYS.map((day, dayIndex) => (
              <button
                type="button"
                key={day}
                className={`day-chip ${block.days.includes(day) ? 'day-chip-on' : ''}`}
                aria-pressed={block.days.includes(day)}
                aria-label={`${day} for time block ${index + 1}`}
                onClick={() => toggleDay(index, day)}
              >
                {WEEKDAY_LABELS[dayIndex]}
              </button>
            ))}
          </div>
          <div className="time-row">
            <input
              type="time"
              aria-label={`Start of time block ${index + 1}`}
              value={block.start_time}
              onChange={(event) => updateBlock(index, { start_time: event.target.value })}
            />
            <span>to</span>
            <input
              type="time"
              aria-label={`End of time block ${index + 1}`}
              value={block.end_time}
              onChange={(event) => updateBlock(index, { end_time: event.target.value })}
            />
            <button
              type="button"
              className="icon-button"
              aria-label={`Remove time block ${index + 1}`}
              onClick={() =>
                setScheme({ ...scheme, blocks: scheme.blocks.filter((_, i) => i !== index) })
              }
            >
              <FiX />
            </button>
          </div>
        </fieldset>
      ))}

      <button
        type="button"
        className="text-link-button"
        onClick={() =>
          setScheme({
            ...scheme,
            blocks: [...scheme.blocks, { days: WORK_WEEK, start_time: '09:00', end_time: '17:00' }],
          })
        }
      >
        <FiPlus /> Add time block
      </button>

      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}

      <div className="form-actions">
        {onCancel && (
          <button type="button" className="secondary-button" onClick={onCancel}>
            Cancel
          </button>
        )}
        <button type="submit" className="primary-button">
          {submitLabel}
        </button>
      </div>
    </form>
  )
}

function WindowsEditor({ windows, onChange, label }) {
  return (
    <div className="windows-editor">
      {windows.map((window, index) => (
        <div className="time-row" key={index}>
          <input
            type="time"
            aria-label={`${label} ${index + 1} start`}
            value={window.start_time}
            onChange={(event) =>
              onChange(
                windows.map((w, i) => (i === index ? { ...w, start_time: event.target.value } : w)),
              )
            }
          />
          <span>to</span>
          <input
            type="time"
            aria-label={`${label} ${index + 1} end`}
            value={window.end_time}
            onChange={(event) =>
              onChange(
                windows.map((w, i) => (i === index ? { ...w, end_time: event.target.value } : w)),
              )
            }
          />
          <button
            type="button"
            className="icon-button"
            aria-label={`Remove ${label.toLowerCase()} ${index + 1}`}
            onClick={() => onChange(windows.filter((_, i) => i !== index))}
          >
            <FiX />
          </button>
        </div>
      ))}
    </div>
  )
}

function DayPanel({ dateKey, info, timezone, onAction, onClose }) {
  const startingHours = (info?.availability ?? []).map(([start, end]) => ({
    start_time: formatHours(start).padStart(5, '0'),
    end_time: formatHours(end).padStart(5, '0'),
  }))
  const [hours, setHours] = useState(
    startingHours.length ? startingHours : [{ start_time: '09:00', end_time: '17:00' }],
  )
  const [breaks, setBreaks] = useState([{ start_time: '12:00', end_time: '12:30' }])
  const [weekEditor, setWeekEditor] = useState(false)
  const [error, setError] = useState(null)
  const title = new Date(`${dateKey}T12:00:00`).toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
  })

  function submitWindows(windows, action) {
    const problem = windowsError(windows)
    setError(problem)
    if (!problem) action({ timezone, windows })
  }

  return (
    <aside className="day-panel" aria-label={`Edit ${title}`}>
      <div className="day-panel-header">
        <h3>{title}</h3>
        <button type="button" className="icon-button" aria-label="Close" onClick={onClose}>
          <FiX />
        </button>
      </div>
      <p className="day-panel-type">{TYPE_LABELS[info?.type] ?? 'No hours'}</p>

      <section>
        <h4>Hours this day</h4>
        <WindowsEditor windows={hours} onChange={setHours} label="Hours" />
        <button
          type="button"
          className="text-link-button"
          onClick={() => setHours([...hours, { start_time: '13:00', end_time: '17:00' }])}
        >
          <FiPlus /> Add hours
        </button>
        <button
          type="button"
          className="primary-button"
          onClick={() =>
            submitWindows(hours, (body) => onAction('Day saved', () => setDay(dateKey, body)))
          }
        >
          Save day
        </button>
      </section>

      <section>
        <h4>Breaks</h4>
        <WindowsEditor windows={breaks} onChange={setBreaks} label="Break" />
        <div className="form-actions">
          <button
            type="button"
            className="secondary-button"
            onClick={() => onAction('Breaks removed', () => clearBreaks(dateKey))}
          >
            Remove breaks
          </button>
          <button
            type="button"
            className="primary-button"
            onClick={() =>
              submitWindows(breaks, (body) =>
                onAction('Break added', () => addBreaks(dateKey, body)),
              )
            }
          >
            Add break
          </button>
        </div>
      </section>

      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}

      <section className="form-actions">
        <button
          type="button"
          className="secondary-button"
          onClick={() => onAction('Day marked as vacation', () => setDay(dateKey, VACATION))}
        >
          Vacation day
        </button>
        <button
          type="button"
          className="secondary-button"
          onClick={() => onAction('Day reset', () => clearDay(dateKey))}
        >
          Reset to default
        </button>
      </section>

      <section>
        <h4>This week</h4>
        {weekEditor ? (
          <SchemeEditor
            initialScheme={{ ...STARTER_SCHEME, timezone }}
            submitLabel="Save week"
            onCancel={() => setWeekEditor(false)}
            onSubmit={(scheme) => onAction('Week saved', () => setWeek(dateKey, scheme))}
          />
        ) : (
          <div className="form-actions">
            <button type="button" className="secondary-button" onClick={() => setWeekEditor(true)}>
              Different hours this week
            </button>
            <button
              type="button"
              className="secondary-button"
              onClick={() => onAction('Week marked as vacation', () => setWeek(dateKey, VACATION))}
            >
              Vacation week
            </button>
            <button
              type="button"
              className="secondary-button"
              onClick={() => onAction('Week reset', () => clearWeek(dateKey))}
            >
              Reset week
            </button>
          </div>
        )}
      </section>
    </aside>
  )
}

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
  // bumped after each change so the month reloads
  const [reloads, setReloads] = useState(0)

  const { leadingBlanks, days } = useMemo(() => monthDays(month), [month])
  const monthKey = toDateKey(month).slice(0, 7)
  const today = toDateKey(new Date())
  const timezone = scheme?.timezone ?? STARTER_SCHEME.timezone

  useEffect(() => {
    getDefaultScheme()
      .then((loaded) => {
        setScheme(loaded)
        setSchemeLoaded(true)
      })
      .catch((loadError) => setError(loadError.message))
  }, [])

  useEffect(() => {
    let active = true
    getAvailability(toDateKey(days[0]), toDateKey(days.at(-1)))
      .then((groups) => {
        if (!active) return
        const map = new Map()
        for (const group of groups) {
          for (const date of group.dates) map.set(date, group)
        }
        setByDate(map)
      })
      .catch((loadError) => active && setError(loadError.message))
    return () => {
      active = false
    }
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
      setError(actionError.message)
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
          Set the hours clients can book you. Anything you don't change uses your default hours.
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
