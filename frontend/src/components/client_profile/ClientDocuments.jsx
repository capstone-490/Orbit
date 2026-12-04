// 50% or more AI-generated code

import { useEffect, useState } from 'react'
import {
  getClientPresentations,
  updateClientPresentationStatus,
} from '../../services/ClientPresentationsApi'

function ClientDocuments(props) {
  return <ClientDocumentsContent key={props.clientId} {...props} />
}

function ClientDocumentsContent({ clientId }) {
  const [presentations, setPresentations] = useState([])
  const [loading, setLoading] = useState(true)
  const [savingSlug, setSavingSlug] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true

    const loadPresentations = async () => {
      try {
        const data = await getClientPresentations(clientId)
        if (active) setPresentations(data)
      } catch (loadError) {
        if (active) setError(loadError.message)
      } finally {
        if (active) setLoading(false)
      }
    }

    void loadPresentations()
    return () => {
      active = false
    }
  }, [clientId])

  const completedCount = presentations.filter((item) => item.status === 'completed').length

  const handleStatusChange = async (presentation, status) => {
    setSavingSlug(presentation.slug)
    setError('')

    try {
      const updated = await updateClientPresentationStatus(clientId, presentation.slug, status)
      setPresentations((current) =>
        current.map((item) =>
          item.slug === presentation.slug
            ? { ...item, status: updated.status, completed_at: updated.completed_at }
            : item,
        ),
      )
    } catch (updateError) {
      setError(updateError.message)
    } finally {
      setSavingSlug('')
    }
  }

  return (
    <section className="client-presentations" aria-labelledby="client-documents-heading">
      <header className="client-presentations-header">
        <div>
          <h2 id="client-documents-heading">Stage presentations</h2>
          <p>Track the presentations completed with this client.</p>
        </div>
        {!loading && !error && (
          <p className="client-presentations-summary" role="status">
            {completedCount} of {presentations.length} completed
            <span> · {presentations.length - completedCount} remaining</span>
          </p>
        )}
      </header>

      {loading ? (
        <p role="status">Loading presentations...</p>
      ) : error && presentations.length === 0 ? (
        <p className="clients-error" role="alert">
          {error}
        </p>
      ) : (
        <>
          {error && (
            <p className="clients-error" role="alert">
              {error}
            </p>
          )}
          <div className="client-presentations-list">
            {presentations.map((presentation) => (
              <article className="client-presentation-card" key={presentation.slug}>
                <div className="client-presentation-details">
                  <p>{presentation.stage}</p>
                  <h3>{presentation.name}</h3>
                  <span className={`client-presentation-status status-${presentation.status}`}>
                    {
                      {
                        not_started: 'Not started',
                        in_progress: 'In progress',
                        completed: 'Completed',
                      }[presentation.status]
                    }
                  </span>
                  {presentation.completed_at && (
                    <time dateTime={presentation.completed_at}>
                      Completed{' '}
                      {new Date(`${presentation.completed_at}T00:00:00`).toLocaleDateString()}
                    </time>
                  )}
                </div>
                <div className="client-presentation-actions">
                  {presentation.deck_url ? (
                    <a href={presentation.deck_url} target="_blank" rel="noreferrer">
                      View
                    </a>
                  ) : (
                    <span className="client-presentation-link-unavailable">
                      Deck link not configured
                    </span>
                  )}
                  <label>
                    <span className="visually-hidden">Status for {presentation.name}</span>
                    <select
                      value={presentation.status}
                      disabled={savingSlug === presentation.slug}
                      onChange={(event) => {
                        void handleStatusChange(presentation, event.target.value)
                      }}
                    >
                      <option value="not_started">Not started</option>
                      <option value="in_progress">In progress</option>
                      <option value="completed">Completed</option>
                    </select>
                  </label>
                </div>
              </article>
            ))}
          </div>
        </>
      )}
    </section>
  )
}

export default ClientDocuments
