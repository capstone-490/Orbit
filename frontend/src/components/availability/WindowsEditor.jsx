// 50% or more AI-generated code
import { FiX } from 'react-icons/fi'

// A list of start/end time inputs, used for a day's hours and its breaks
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

export default WindowsEditor
