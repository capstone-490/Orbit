//50% or more AI generated
import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  FiAlertTriangle,
  FiCalendar,
  FiCheck,
  FiCopy,
  FiEdit2,
  FiMail,
  FiPhone,
  FiPlus,
  FiSearch,
  FiUsers,
} from 'react-icons/fi'
import { listClients } from '../api/clients'
import { createTask, listTasks, updateTask } from '../api/tasks'
import {
  awareIsoToDateInput,
  dateInputToAwareIso,
  FOLLOW_UP_STATUSES,
  isTerminalTaskStatus,
  ONBOARDING_STAGE_MAP,
  ONBOARDING_STAGES,
  TASK_PRIORITIES,
} from '../constants/enums'
import '../styles/FollowUps.css'

const STATUS_CSS_CLASS = {
  todo: 'pending',
  in_progress: 'in-progress',
  in_review: 'in-review',
  completed: 'completed',
  cancelled: 'cancelled',
  failed: 'cancelled',
}

const emptyForm = {
  client_id: '',
  title: '',
  onboarding_stage: '',
  due_date: '',
  priority: 'medium',
  task_status: 'todo',
}

function getLocalDateKey() {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

function FollowUps() {
  const [followUps, setFollowUps] = useState([])
  const [clients, setClients] = useState([])
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('All')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')
  const [updatingIds, setUpdatingIds] = useState(() => new Set())
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(emptyForm)
  const [emailDraft, setEmailDraft] = useState(null)
  const [contactNotice, setContactNotice] = useState('')
  const [reloadTick, setReloadTick] = useState(0)

  const clientById = useMemo(() => new Map(clients.map((client) => [client.id, client])), [clients])
  const selectedClient = editing
    ? clientById.get(editing.client_id)
    : clientById.get(form.client_id)

  useEffect(() => {
    const controller = new AbortController()

    Promise.all([
      listTasks({ task_type: 'follow_up', limit: 200, signal: controller.signal }),
      listClients({ limit: 200, signal: controller.signal }),
    ])
      .then(([followUpData, clientData]) => {
        setFollowUps(followUpData)
        setClients(clientData)
        setError('')
      })
      .catch((loadError) => {
        if (loadError.name === 'AbortError') return
        setError(loadError.message || 'Unable to load follow-ups.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [reloadTick])

  const triggerReload = useCallback(() => {
    setReloadTick((n) => n + 1)
  }, [])

  const today = getLocalDateKey()

  const visibleFollowUps = useMemo(() => {
    const term = search.trim().toLowerCase()
    return followUps.filter((followUp) => {
      const client = clientById.get(followUp.client_id)
      const clientName = client?.display_name || followUp.client_display_name || ''
      const stageLabel = ONBOARDING_STAGE_MAP[followUp.onboarding_stage]?.label || ''
      const dueDate = awareIsoToDateInput(followUp.due_at)

      const matchesSearch =
        !term ||
        [clientName, followUp.title, stageLabel]
          .filter(Boolean)
          .some((value) => value.toLowerCase().includes(term))

      const matchesFilter =
        filter === 'All' ||
        (filter === 'Overdue' &&
          !isTerminalTaskStatus(followUp.task_status) &&
          dueDate !== '' &&
          dueDate < today) ||
        (filter === 'Due Today' && dueDate === today) ||
        (filter === 'Upcoming' && !isTerminalTaskStatus(followUp.task_status) && dueDate > today)

      return matchesSearch && matchesFilter
    })
  }, [clientById, filter, followUps, search, today])

  const overdueCount = followUps.filter((item) => {
    const dueDate = awareIsoToDateInput(item.due_at)
    return !isTerminalTaskStatus(item.task_status) && dueDate !== '' && dueDate < today
  }).length

  const dueTodayCount = followUps.filter(
    (item) => awareIsoToDateInput(item.due_at) === today,
  ).length

  const upcomingCount = followUps.filter((item) => {
    const dueDate = awareIsoToDateInput(item.due_at)
    return !isTerminalTaskStatus(item.task_status) && dueDate > today
  }).length

  function openCreate() {
    setEditing(null)
    setForm(emptyForm)
    setFormError('')
    setIsModalOpen(true)
  }

  function openEdit(followUp) {
    setEditing(followUp)
    setForm({
      client_id: followUp.client_id ?? '',
      title: followUp.title,
      onboarding_stage: followUp.onboarding_stage ?? '',
      due_date: awareIsoToDateInput(followUp.due_at),
      priority: followUp.priority,
      task_status: followUp.task_status,
    })
    setFormError('')
    setIsModalOpen(true)
  }

  function openContactModal(followUp, client) {
    if (!client?.email && !client?.phone) {
      setError('This client does not have an email address or phone number on file.')
      return
    }
    setEmailDraft({
      client,
      followUp,
      contactMethod: client.email ? 'email' : 'phone',
      subject: `Follow-up: ${followUp.title}`,
      discussionNotes: followUp.description || '',
    })
    setContactNotice('')
  }

  async function copyContactValue(value, label) {
    try {
      await navigator.clipboard.writeText(value)
      setContactNotice(`${label} copied to clipboard.`)
    } catch {
      setContactNotice(`Unable to copy the ${label.toLowerCase()}.`)
    }
  }

  async function patchFollowUp(followUp, patch) {
    setUpdatingIds((prev) => new Set(prev).add(followUp.id))
    setError('')
    try {
      const updated = await updateTask(followUp.id, {
        ...patch,
        expected_version: followUp.version,
      })
      setFollowUps((current) =>
        current.map((item) => (item.id === followUp.id ? { ...item, ...updated } : item)),
      )
      return updated
    } catch (patchError) {
      if (patchError.status === 409) {
        setError('This follow-up was modified elsewhere. Reloaded latest records.')
        triggerReload()
      } else {
        setError(patchError.message || 'Unable to update follow-up.')
      }
      return null
    } finally {
      setUpdatingIds((prev) => {
        const next = new Set(prev)
        next.delete(followUp.id)
        return next
      })
    }
  }

  async function saveDiscussionNotes() {
    if (!emailDraft) return
    const trimmedNotes = emailDraft.discussionNotes.trim()
    const updated = await patchFollowUp(emailDraft.followUp, {
      description: trimmedNotes || null,
    })
    if (!updated) {
      setContactNotice('Unable to save discussion notes. Please retry.')
      return
    }
    setEmailDraft((prev) =>
      prev
        ? {
            ...prev,
            followUp: { ...prev.followUp, ...updated },
            discussionNotes: updated.description || '',
          }
        : null,
    )
    setContactNotice('Discussion notes saved.')
    window.setTimeout(() => {
      setEmailDraft(null)
    }, 1000)
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setFormError('')

    const dueAt = dateInputToAwareIso(form.due_date)
    if (!dueAt) {
      setFormError('Please choose a valid due date.')
      return
    }
    if (!form.onboarding_stage) {
      setFormError('Please select a planning stage.')
      return
    }
    if (!editing && !form.client_id) {
      setFormError('Please select a client.')
      return
    }

    setSaving(true)
    try {
      if (editing) {
        await updateTask(editing.id, {
          title: form.title.trim(),
          onboarding_stage: form.onboarding_stage,
          due_at: dueAt,
          priority: form.priority,
          task_status: form.task_status,
          expected_version: editing.version,
        })
      } else {
        await createTask({
          title: form.title.trim(),
          task_type: 'follow_up',
          category: 'follow_ups',
          client_id: form.client_id,
          onboarding_stage: form.onboarding_stage,
          due_at: dueAt,
          priority: form.priority,
          task_status: form.task_status,
        })
      }
      setIsModalOpen(false)
      triggerReload()
    } catch (saveError) {
      if (saveError.status === 409) {
        setFormError(
          'This follow-up was changed elsewhere. Close and reopen to edit the latest version.',
        )
        triggerReload()
      } else {
        setFormError(saveError.message || 'Unable to save follow-up.')
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <main className="follow-ups-page">
      <header className="follow-ups-header">
        <div>
          <p className="eyebrow">Advisor workspace</p>
          <h1>Follow-Up Tracker</h1>
          <p>Track Canadian client communications, upcoming follow-ups, and next steps.</p>
        </div>
        <button className="primary-button" type="button" onClick={openCreate}>
          <FiPlus aria-hidden="true" /> New Follow-Up
        </button>
      </header>

      <section className="follow-up-summary" aria-label="Follow-up summary">
        <article className="summary-card overdue">
          <FiAlertTriangle />
          <strong>{overdueCount}</strong>
          <span>Overdue outreach</span>
        </article>
        <article className="summary-card today">
          <FiCalendar />
          <strong>{dueTodayCount}</strong>
          <span>Due today</span>
        </article>
        <article className="summary-card upcoming">
          <FiCheck />
          <strong>{upcomingCount}</strong>
          <span>Upcoming</span>
        </article>
      </section>

      {error && (
        <p className="feedback error" role="alert">
          {error}
        </p>
      )}

      <section className="follow-up-records">
        <div className="records-heading">
          <div>
            <h2>
              Client follow-up records <span>{followUps.length} active</span>
            </h2>
            <div className="filter-tabs">
              {['All', 'Overdue', 'Due Today', 'Upcoming'].map((option) => (
                <button
                  className={filter === option ? 'selected' : ''}
                  key={option}
                  type="button"
                  onClick={() => setFilter(option)}
                >
                  {option}
                </button>
              ))}
            </div>
          </div>
          <label className="search-field">
            <FiSearch aria-hidden="true" />
            <input
              aria-label="Filter follow-ups"
              placeholder="Filter client, reason, or stage..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
        </div>

        {loading ? (
          <p role="status">Loading follow-ups...</p>
        ) : visibleFollowUps.length === 0 ? (
          <p className="empty-state">No follow-ups match your filters.</p>
        ) : (
          <div className="follow-up-table-wrap">
            <table className="follow-up-table">
              <thead>
                <tr>
                  <th>Client</th>
                  <th>Follow-up reason</th>
                  <th>Related stage</th>
                  <th>Due date</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th>Contact</th>
                  <th>
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {visibleFollowUps.map((followUp) => {
                  const client = clientById.get(followUp.client_id)
                  const clientName =
                    client?.display_name || followUp.client_display_name || 'Unknown client'
                  const dueDateValue = awareIsoToDateInput(followUp.due_at)
                  const rowBusy = updatingIds.has(followUp.id)
                  const statusClass = STATUS_CSS_CLASS[followUp.task_status] ?? followUp.task_status

                  return (
                    <tr key={followUp.id}>
                      <td>
                        <strong>{clientName}</strong>
                        <small>{client?.email || 'No email on file'}</small>
                      </td>
                      <td>{followUp.title}</td>
                      <td>
                        <select
                          className="inline-field-select stage-select"
                          aria-label={`Planning stage for ${clientName}`}
                          value={followUp.onboarding_stage ?? ''}
                          disabled={rowBusy}
                          onChange={(event) => {
                            if (event.target.value) {
                              void patchFollowUp(followUp, {
                                onboarding_stage: event.target.value,
                              })
                            }
                          }}
                        >
                          {!followUp.onboarding_stage && (
                            <option value="" disabled>
                              Select stage
                            </option>
                          )}
                          {ONBOARDING_STAGES.map(({ value, shortLabel }) => (
                            <option key={value} value={value}>
                              {shortLabel}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <input
                          className="inline-date-input"
                          aria-label={`Due date for ${clientName}`}
                          type="date"
                          value={dueDateValue}
                          disabled={rowBusy}
                          onChange={(event) => {
                            const nextDueAt = dateInputToAwareIso(event.target.value)
                            if (nextDueAt) {
                              void patchFollowUp(followUp, { due_at: nextDueAt })
                            }
                          }}
                        />
                      </td>
                      <td>
                        <select
                          className={`priority-pill ${followUp.priority}`}
                          aria-label={`Priority for ${clientName}`}
                          value={followUp.priority}
                          disabled={rowBusy}
                          onChange={(event) =>
                            void patchFollowUp(followUp, { priority: event.target.value })
                          }
                        >
                          {TASK_PRIORITIES.map(({ value, label }) => (
                            <option key={value} value={value}>
                              {label}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <select
                          className={`status-select ${statusClass}`}
                          aria-label={`Status for ${clientName}`}
                          value={followUp.task_status}
                          disabled={rowBusy}
                          onChange={(event) =>
                            void patchFollowUp(followUp, { task_status: event.target.value })
                          }
                        >
                          {FOLLOW_UP_STATUSES.map(({ value, label }) => (
                            <option key={value} value={value}>
                              {label}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>
                        {client?.email || client?.phone ? (
                          <button
                            className="email-button"
                            type="button"
                            onClick={() => openContactModal(followUp, client)}
                            aria-label={`Contact info for ${clientName}`}
                          >
                            <FiUsers aria-hidden="true" /> Contact info
                          </button>
                        ) : (
                          <span className="contact-missing">No contact</span>
                        )}
                      </td>
                      <td>
                        <button
                          className="edit-button"
                          type="button"
                          onClick={() => openEdit(followUp)}
                        >
                          <FiEdit2 aria-hidden="true" /> Edit
                        </button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {isModalOpen && (
        <div className="modal-backdrop" role="presentation">
          <form className="follow-up-modal" onSubmit={(event) => void handleSubmit(event)}>
            <div className="modal-heading">
              <div>
                <p className="eyebrow">{editing ? 'Update record' : 'New record'}</p>
                <h2>{editing ? 'Edit follow-up' : 'New Follow-Up'}</h2>
              </div>
              <button
                type="button"
                className="modal-close"
                onClick={() => setIsModalOpen(false)}
                aria-label="Close"
              >
                ×
              </button>
            </div>

            {!editing && (
              <label>
                Client
                <select
                  required
                  value={form.client_id}
                  onChange={(event) => {
                    const nextClientId = event.target.value
                    const matchedClient = clientById.get(nextClientId)
                    setForm((prev) => ({
                      ...prev,
                      client_id: nextClientId,
                      onboarding_stage:
                        prev.onboarding_stage || matchedClient?.onboarding_stage || '',
                    }))
                  }}
                >
                  <option value="">Select a client</option>
                  {clients.map((client) => (
                    <option key={client.id} value={client.id}>
                      {client.display_name}
                    </option>
                  ))}
                </select>
              </label>
            )}

            {selectedClient && (
              <section className="client-contact-card" aria-label="Client contact information">
                <div>
                  <strong>{selectedClient.display_name}</strong>
                  <small>Client contact information</small>
                </div>
                <div className="client-contact-links">
                  {selectedClient.email && (
                    <a href={`mailto:${selectedClient.email}`}>
                      <FiMail aria-hidden="true" /> {selectedClient.email}
                    </a>
                  )}
                  {selectedClient.phone && (
                    <a href={`tel:${selectedClient.phone}`}>
                      <FiPhone aria-hidden="true" /> {selectedClient.phone}
                    </a>
                  )}
                </div>
              </section>
            )}

            <label>
              Reason
              <textarea
                required
                maxLength={2000}
                value={form.title}
                onChange={(event) => setForm({ ...form, title: event.target.value })}
              />
            </label>

            <div className="form-grid">
              <label>
                Planning stage
                <select
                  required
                  value={form.onboarding_stage}
                  onChange={(event) => setForm({ ...form, onboarding_stage: event.target.value })}
                >
                  <option value="">Select stage</option>
                  {ONBOARDING_STAGES.map(({ value, label }) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>

              <label>
                Due date
                <input
                  required
                  type="date"
                  value={form.due_date}
                  onChange={(event) => setForm({ ...form, due_date: event.target.value })}
                />
              </label>

              <label>
                Priority
                <select
                  value={form.priority}
                  onChange={(event) => setForm({ ...form, priority: event.target.value })}
                >
                  {TASK_PRIORITIES.map(({ value, label }) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>

              <label>
                Status
                <select
                  value={form.task_status}
                  onChange={(event) => setForm({ ...form, task_status: event.target.value })}
                >
                  {FOLLOW_UP_STATUSES.map(({ value, label }) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {formError && (
              <p className="feedback error" role="alert">
                {formError}
              </p>
            )}

            <div className="modal-actions">
              <button
                type="button"
                className="secondary-button"
                onClick={() => setIsModalOpen(false)}
              >
                Cancel
              </button>
              <button type="submit" className="primary-button" disabled={saving}>
                {saving ? 'Saving...' : editing ? 'Save changes' : 'Create follow-up'}
              </button>
            </div>
          </form>
        </div>
      )}

      {emailDraft && (
        <div className="modal-backdrop email-composer-backdrop" role="presentation">
          <section
            className="email-composer"
            role="dialog"
            aria-modal="true"
            aria-labelledby="email-composer-title"
          >
            <div className="modal-heading">
              <div>
                <p className="eyebrow">Client engagement</p>
                <h2 id="email-composer-title">Client contact &amp; discussion notes</h2>
              </div>
              <button
                type="button"
                className="modal-close"
                onClick={() => setEmailDraft(null)}
                aria-label="Close email composer"
              >
                ×
              </button>
            </div>

            <div className="email-recipient">
              <span className="client-avatar">
                {emailDraft.client.display_name.charAt(0).toUpperCase()}
              </span>
              <div>
                <strong>{emailDraft.client.display_name}</strong>
                <div className="contact-values">
                  {emailDraft.client.email ? (
                    <button
                      type="button"
                      className={`contact-method-button ${
                        emailDraft.contactMethod === 'email' ? 'selected' : ''
                      }`}
                      onClick={() => {
                        setEmailDraft({ ...emailDraft, contactMethod: 'email' })
                        setContactNotice('')
                      }}
                    >
                      <FiMail aria-hidden="true" /> Email
                    </button>
                  ) : (
                    <small>Email not provided</small>
                  )}
                  {emailDraft.client.phone ? (
                    <button
                      type="button"
                      className={`contact-method-button ${
                        emailDraft.contactMethod === 'phone' ? 'selected' : ''
                      }`}
                      onClick={() => {
                        setEmailDraft({ ...emailDraft, contactMethod: 'phone' })
                        setContactNotice('')
                      }}
                    >
                      <FiPhone aria-hidden="true" /> Phone
                    </button>
                  ) : (
                    <small>Phone not provided</small>
                  )}
                </div>
              </div>
            </div>

            <div className="selected-contact">
              <span>{emailDraft.contactMethod === 'email' ? 'Email address' : 'Phone number'}</span>
              <strong>
                {emailDraft.contactMethod === 'email'
                  ? emailDraft.client.email
                  : emailDraft.client.phone}
              </strong>
              <button
                type="button"
                className="copy-contact-button"
                onClick={() =>
                  void copyContactValue(
                    emailDraft.contactMethod === 'email'
                      ? emailDraft.client.email
                      : emailDraft.client.phone,
                    emailDraft.contactMethod === 'email' ? 'Email' : 'Phone number',
                  )
                }
              >
                <FiCopy aria-hidden="true" /> Copy
              </button>
            </div>

            {emailDraft.contactMethod === 'email' && (
              <label>
                Subject
                <input
                  value={emailDraft.subject}
                  onChange={(event) =>
                    setEmailDraft({ ...emailDraft, subject: event.target.value })
                  }
                />
              </label>
            )}

            <label>
              Discussion notes
              <textarea
                className="email-message"
                maxLength={5000}
                value={emailDraft.discussionNotes}
                placeholder="Record the outcome of your conversation with this client..."
                onChange={(event) =>
                  setEmailDraft({ ...emailDraft, discussionNotes: event.target.value })
                }
              />
            </label>

            <button
              type="button"
              className="save-notes-button"
              disabled={updatingIds.has(emailDraft.followUp.id)}
              onClick={() => void saveDiscussionNotes()}
            >
              {updatingIds.has(emailDraft.followUp.id) ? 'Saving...' : 'Save discussion'}
            </button>

            {contactNotice && <p className="contact-notice">{contactNotice}</p>}

            <div className="modal-actions">
              <button
                type="button"
                className="secondary-button"
                onClick={() => setEmailDraft(null)}
              >
                Cancel
              </button>
            </div>
          </section>
        </div>
      )}
    </main>
  )
}

export default FollowUps
