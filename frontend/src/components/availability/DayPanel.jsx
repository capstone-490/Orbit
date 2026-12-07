// 50% or more AI-generated code
import { useState } from 'react'
import { FiPlus, FiX } from 'react-icons/fi'
import {
  addBreaks,
  clearBreaks,
  clearDay,
  clearWeek,
  formatHours,
  STARTER_SCHEME,
  setDay,
  setWeek,
  VACATION,
  windowsError,
} from '../../services/AvailabilityApi'
import { TYPE_LABELS } from './constants'
import SchemeEditor from './SchemeEditor'
import WindowsEditor from './WindowsEditor'

// Side panel for one calendar day: its hours, breaks, vacation, and its week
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

export default DayPanel
