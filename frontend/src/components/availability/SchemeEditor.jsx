// 50% or more AI-generated code
import { useState } from 'react'
import { FiPlus, FiX } from 'react-icons/fi'
import { schemeError, WEEKDAYS, WORK_WEEK } from '../../services/AvailabilityApi'
import { WEEKDAY_LABELS } from './constants'

const TIMEZONES = [
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'America/Toronto',
  'America/Vancouver',
]

// Edits a weekly scheme: a timezone plus time blocks, each on chosen weekdays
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

export default SchemeEditor
