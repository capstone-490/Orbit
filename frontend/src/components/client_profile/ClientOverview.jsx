import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { deleteClient } from '../../api/clients'
import { getActionableIssues } from '../../api/financials'
import { createClientGoals, deleteClientGoal, listClientGoals } from '../../api/goals'
import {
  createProtectionNeeds,
  deleteProtectionNeed,
  listProtectionNeeds,
  updateProtectionNeed,
} from '../../api/protectionNeeds'
import {
  CLIENT_STATUS_LABEL,
  ONBOARDING_STAGE_MAP,
  RISK_TOLERANCE_LABEL,
} from '../../constants/enums'
import '../../styles/Clients.css'
import ActionableIssuesCard from './ActionableIssuesCard'
import GoalsCard from './GoalsCard'
import GoalsForm from './GoalsForm'
import ProtectionCard from './ProtectionCard'
import ProtectionForm from './ProtectionForm'

function formatDateTime(iso) {
  if (!iso) return null
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return null
  return date.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

function ClientOverviewContent({ client, financialSummary }) {
  const navigate = useNavigate()
  const clientId = client.id

  const [goals, setGoals] = useState([])
  const [goalsLoading, setGoalsLoading] = useState(true)
  const [goalsError, setGoalsError] = useState('')
  const [isGoalsFormOpen, setIsGoalsFormOpen] = useState(false)

  const [protectionNeeds, setProtectionNeeds] = useState([])
  const [protectionLoading, setProtectionLoading] = useState(true)
  const [protectionError, setProtectionError] = useState('')
  const [isProtectionFormOpen, setIsProtectionFormOpen] = useState(false)
  const [editingProtection, setEditingProtection] = useState(null)

  const [actionableIssues, setActionableIssues] = useState([])
  const [issuesLoading, setIssuesLoading] = useState(true)
  const [issuesError, setIssuesError] = useState('')

  const [deletingClient, setDeletingClient] = useState(false)
  const [deleteClientError, setDeleteClientError] = useState('')

  useEffect(() => {
    const controller = new AbortController()

    listClientGoals(clientId, { signal: controller.signal })
      .then((data) => {
        setGoals(data)
        setGoalsError('')
      })
      .catch((error) => {
        if (error.name === 'AbortError') return
        setGoalsError(error.message || 'Unable to load financial goals.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setGoalsLoading(false)
      })

    listProtectionNeeds(clientId, { signal: controller.signal })
      .then((data) => {
        setProtectionNeeds(data)
        setProtectionError('')
      })
      .catch((error) => {
        if (error.name === 'AbortError') return
        setProtectionError(error.message || 'Unable to load protection needs.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setProtectionLoading(false)
      })

    getActionableIssues(clientId, { signal: controller.signal })
      .then((data) => {
        setActionableIssues(data)
        setIssuesError('')
      })
      .catch((error) => {
        if (error.name === 'AbortError') return
        setIssuesError(error.message || 'Unable to load actionable issues.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setIssuesLoading(false)
      })

    return () => controller.abort()
  }, [clientId])

  const handleSaveGoals = async ({ goalsToCreate, goalIdsToDelete }) => {
    if (goalIdsToDelete.length > 0) {
      await Promise.all(goalIdsToDelete.map((goalId) => deleteClientGoal(clientId, goalId)))
    }
    if (goalsToCreate.length > 0) {
      await createClientGoals(clientId, goalsToCreate)
    }

    if (goalIdsToDelete.length > 0 || goalsToCreate.length > 0) {
      const updatedGoals = await listClientGoals(clientId)
      setGoals(updatedGoals)
    }
    setIsGoalsFormOpen(false)
  }

  const handleDeleteGoal = async (goalId) => {
    await deleteClientGoal(clientId, goalId)
    setGoals((previous) => previous.filter((goal) => goal.id !== goalId))
  }

  const handleAddProtection = () => {
    setEditingProtection(null)
    setIsProtectionFormOpen(true)
  }

  const handleEditProtection = (protectionNeed) => {
    setEditingProtection(protectionNeed)
    setIsProtectionFormOpen(true)
  }

  const handleCloseProtectionForm = () => {
    setIsProtectionFormOpen(false)
    setEditingProtection(null)
  }

  const handleSaveProtection = async (data) => {
    if (editingProtection) {
      const updated = await updateProtectionNeed(clientId, editingProtection.id, data)
      setProtectionNeeds((previous) =>
        previous.map((need) => (need.id === editingProtection.id ? updated : need)),
      )
    } else {
      const createdList = await createProtectionNeeds(clientId, data)
      setProtectionNeeds((previous) => [...previous, ...createdList])
    }
  }

  const handleDeleteProtection = async (protectionId) => {
    await deleteProtectionNeed(clientId, protectionId)
    setProtectionNeeds((previous) => previous.filter((need) => need.id !== protectionId))
  }

  const handleDeleteClient = async () => {
    if (deletingClient) return
    if (!window.confirm(`Archive and remove "${client.display_name}" from your client list?`)) {
      return
    }
    setDeletingClient(true)
    setDeleteClientError('')
    try {
      await deleteClient(clientId)
      navigate('/clients', { replace: true })
    } catch (err) {
      setDeleteClientError(err.message || 'Unable to delete client.')
      setDeletingClient(false)
    }
  }

  const stageLabel = client.onboarding_stage
    ? (ONBOARDING_STAGE_MAP[client.onboarding_stage]?.label ?? client.onboarding_stage)
    : null

  const details = [
    ['Email', client.email],
    ['Phone number', client.phone],
    ['Address', client.address],
    [
      'Age',
      client.age == null
        ? null
        : `${client.age} years${client.date_of_birth ? ` (DOB: ${client.date_of_birth})` : ''}`,
    ],
    ['Occupation', client.occupation],
    ['Planning stage', stageLabel],
    ['Status', CLIENT_STATUS_LABEL[client.status] ?? client.status],
    ['Last contacted', formatDateTime(client.last_contacted_at)],
  ]

  const financialDetails = [
    [
      'Annual income',
      financialSummary?.annual_income == null
        ? null
        : Number(financialSummary.annual_income).toLocaleString('en-CA', {
            style: 'currency',
            currency: 'CAD',
          }),
    ],
    [
      'Risk tolerance',
      financialSummary?.risk_tolerance
        ? (RISK_TOLERANCE_LABEL[financialSummary.risk_tolerance] ?? financialSummary.risk_tolerance)
        : null,
    ],
    [
      'Target retirement age',
      financialSummary?.target_retirement_age == null
        ? null
        : `${financialSummary.target_retirement_age} years`,
    ],
  ]

  return (
    <>
      <h2 id="personal-information-title">Personal Information</h2>

      <dl className="client-profile-details">
        {details.map(([label, value]) => (
          <div className="client-profile-detail" key={label}>
            <dt>{label}</dt>
            <dd>{value || 'Not provided'}</dd>
          </div>
        ))}
      </dl>

      <section className="client-financial-summary" aria-labelledby="financial-summary-title">
        <h2 id="financial-summary-title">Financial summary</h2>

        <dl className="client-profile-details">
          {financialDetails.map(([label, value]) => (
            <div className="client-profile-detail" key={label}>
              <dt>{label}</dt>
              <dd>{value ?? 'Not provided'}</dd>
            </div>
          ))}
        </dl>
      </section>

      <div className="client-overview-grid">
        <ProtectionCard
          protectionNeeds={protectionNeeds}
          loading={protectionLoading}
          error={protectionError}
          onAddDetails={handleAddProtection}
          onEdit={handleEditProtection}
          onDelete={handleDeleteProtection}
        />

        <GoalsCard
          goals={goals}
          loading={goalsLoading}
          error={goalsError}
          onAddDetails={() => setIsGoalsFormOpen(true)}
          onDelete={handleDeleteGoal}
        />
      </div>

      <div className="client-actionable-issues">
        <ActionableIssuesCard
          issues={actionableIssues}
          loading={issuesLoading}
          error={issuesError}
        />
      </div>

      {deleteClientError && (
        <p className="clients-error" role="alert">
          {deleteClientError}
        </p>
      )}

      <div className="client-modal-actions">
        <button
          type="button"
          className="client-cancel-button"
          disabled={deletingClient}
          onClick={() => void handleDeleteClient()}
        >
          {deletingClient ? 'Removing...' : 'Delete Client'}
        </button>
      </div>

      {isGoalsFormOpen && (
        <GoalsForm
          goals={goals}
          onClose={() => setIsGoalsFormOpen(false)}
          onSave={handleSaveGoals}
        />
      )}

      {isProtectionFormOpen && (
        <ProtectionForm
          protectionNeed={editingProtection}
          onClose={handleCloseProtectionForm}
          onSave={handleSaveProtection}
        />
      )}
    </>
  )
}

function ClientOverview(props) {
  return <ClientOverviewContent key={props.client.id} {...props} />
}

export default ClientOverview
