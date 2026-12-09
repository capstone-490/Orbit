// Substantial AI assistance used; to improve component structure, goal grouping, and UI styling; implementation was manually reviewed and adapted
// Below 50% AI-generated
import { useEffect, useState } from 'react'
import { FiPlus, FiX } from 'react-icons/fi'
import { listGoalTypes } from '../../api/goals'
import { GOAL_DURATIONS } from '../../constants/enums'
import '../../styles/GoalsForm.css'

function isCustomGoal(goal) {
  return !goal.goal_type || goal.goal_type === 'other'
}

function getGoalKey(duration, goalType) {
  return `${duration}:${goalType}`
}

function GoalsForm({ goals = [], onClose, onSave }) {
  const [goalTypes, setGoalTypes] = useState([])
  const [selectedGoals, setSelectedGoals] = useState(() =>
    goals
      .filter((goal) => !isCustomGoal(goal))
      .map((goal) => getGoalKey(goal.duration, goal.goal_type)),
  )
  const [customGoals, setCustomGoals] = useState(() =>
    goals.filter(isCustomGoal).map((goal, index) => ({
      id: `existing-${goal.id ?? index}`,
      existingId: goal.id,
      initialName: goal.name,
      initialDuration: goal.duration ?? '',
      name: goal.name,
      duration: goal.duration ?? '',
    })),
  )
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()

    listGoalTypes({ signal: controller.signal })
      .then((data) => {
        setGoalTypes(data)
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setError(err.message || 'Unable to load financial goals.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [])

  const toggleGoal = (duration, goalType) => {
    const key = getGoalKey(duration, goalType)
    setSelectedGoals((previous) =>
      previous.includes(key) ? previous.filter((item) => item !== key) : [...previous, key],
    )
  }

  const addCustomGoal = () => {
    setCustomGoals((previous) => [
      ...previous,
      {
        id: `new-${previous.length}-${Date.now()}`,
        existingId: null,
        name: '',
        duration: '',
      },
    ])
  }

  const updateCustomGoal = (id, field, value) => {
    setCustomGoals((previous) =>
      previous.map((goal) => (goal.id === id ? { ...goal, [field]: value } : goal)),
    )
  }

  const removeCustomGoal = (id) => {
    setCustomGoals((previous) => previous.filter((goal) => goal.id !== id))
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')

    const incompleteCustomGoal = customGoals.some((goal) => !goal.name.trim() || !goal.duration)
    if (incompleteCustomGoal) {
      setError('Please enter a description and timeframe for every custom goal.')
      return
    }

    const existingPredefinedByKey = new Map(
      goals
        .filter((goal) => !isCustomGoal(goal))
        .map((goal) => [getGoalKey(goal.duration, goal.goal_type), goal]),
    )

    const selectedSet = new Set(selectedGoals)
    const goalIdsToDelete = []
    const goalsToCreate = []

    // Predefined goals removed by unchecking
    for (const [key, goal] of existingPredefinedByKey.entries()) {
      if (!selectedSet.has(key)) {
        goalIdsToDelete.push(goal.id)
      }
    }

    // Newly checked predefined goals
    for (const option of goalTypes) {
      const key = getGoalKey(option.duration, option.code)
      if (selectedSet.has(key) && !existingPredefinedByKey.has(key)) {
        goalsToCreate.push({
          duration: option.duration,
          goal_type: option.code,
        })
      }
    }

    // Custom goals: diff existing vs edited/removed/new
    const survivingExistingCustomIds = new Set()
    for (const custom of customGoals) {
      const cleanName = custom.name.trim()
      if (custom.existingId) {
        const unchanged =
          cleanName === custom.initialName && custom.duration === custom.initialDuration
        if (unchanged) {
          survivingExistingCustomIds.add(custom.existingId)
        } else {
          goalIdsToDelete.push(custom.existingId)
          goalsToCreate.push({
            duration: custom.duration,
            goal_type: 'other',
            name: cleanName,
          })
        }
      } else {
        goalsToCreate.push({
          duration: custom.duration,
          goal_type: 'other',
          name: cleanName,
        })
      }
    }

    for (const goal of goals.filter(isCustomGoal)) {
      if (!survivingExistingCustomIds.has(goal.id) && !goalIdsToDelete.includes(goal.id)) {
        goalIdsToDelete.push(goal.id)
      }
    }

    try {
      setSaving(true)
      await onSave({ goalsToCreate, goalIdsToDelete })
    } catch (err) {
      setError(err.message || 'Unable to save financial goals.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="goals-modal-overlay">
      <section
        className="goals-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="goals-form-title"
      >
        <div className="goals-modal-header">
          <div>
            <h2 id="goals-form-title">Add Financial Goals</h2>
            <p>Select any goals that apply to your client. This section is optional.</p>
          </div>

          <button
            type="button"
            className="goals-close-button"
            onClick={onClose}
            aria-label="Close form"
            disabled={saving}
          >
            <FiX />
          </button>
        </div>

        {loading ? (
          <p role="status" className="goals-form-loading">
            Loading financial goal options...
          </p>
        ) : (
          <form onSubmit={handleSubmit}>
            <div className="goals-modal-body">
              {GOAL_DURATIONS.map((horizon) => {
                const options = goalTypes.filter((goal) => goal.duration === horizon.value)

                return (
                  <section className="goals-form-horizon" key={horizon.value}>
                    <div className="goals-form-horizon-header">
                      <h3>{horizon.formTitle}</h3>
                      <span>{horizon.years}</span>
                    </div>

                    {options.length === 0 ? (
                      <p>No predefined goals available.</p>
                    ) : (
                      <div className="goals-options-list">
                        {options.map((goal) => (
                          <label className="goals-option" key={goal.code}>
                            <input
                              type="checkbox"
                              checked={selectedGoals.includes(getGoalKey(goal.duration, goal.code))}
                              onChange={() => toggleGoal(goal.duration, goal.code)}
                            />
                            <span>{goal.name}</span>
                          </label>
                        ))}
                      </div>
                    )}
                  </section>
                )
              })}

              <section className="custom-goals-section">
                <div className="goals-form-horizon-header">
                  <h3>Custom goals</h3>
                  <span>Optional</span>
                </div>

                <p>Add a goal that isn&apos;t included in the predefined list.</p>

                {customGoals.map((goal) => (
                  <div className="custom-goal-fields" key={goal.id}>
                    <label>
                      Goal description
                      <input
                        type="text"
                        value={goal.name}
                        onChange={(event) => updateCustomGoal(goal.id, 'name', event.target.value)}
                        placeholder="e.g. Start my own business"
                        maxLength={255}
                      />
                    </label>

                    <label>
                      Timeframe
                      <select
                        value={goal.duration}
                        onChange={(event) =>
                          updateCustomGoal(goal.id, 'duration', event.target.value)
                        }
                      >
                        <option value="">Select timeframe</option>
                        {GOAL_DURATIONS.map((horizon) => (
                          <option key={horizon.value} value={horizon.value}>
                            {horizon.formTitle} ({horizon.years})
                          </option>
                        ))}
                      </select>
                    </label>

                    <button
                      type="button"
                      className="remove-custom-goal"
                      onClick={() => removeCustomGoal(goal.id)}
                      aria-label="Remove custom goal"
                    >
                      <FiX />
                      Remove
                    </button>
                  </div>
                ))}

                <button type="button" className="add-custom-goal-button" onClick={addCustomGoal}>
                  <FiPlus />
                  Add custom goal
                </button>
              </section>

              {error && (
                <p className="goals-form-error" role="alert">
                  {error}
                </p>
              )}
            </div>

            <div className="goals-modal-actions">
              <button
                type="button"
                className="goals-cancel-button"
                onClick={onClose}
                disabled={saving}
              >
                Cancel
              </button>

              <button type="submit" className="goals-save-button" disabled={saving || loading}>
                {saving ? 'Saving...' : 'Save goals'}
              </button>
            </div>
          </form>
        )}
      </section>
    </div>
  )
}

export default GoalsForm
