import { useEffect, useState } from 'react'
import { getActionableIssues } from '../../services/ActionableIssuesApi'
import { createClientGoals, deleteClientGoal, getClientGoals } from '../../services/GoalsApi'
import {
  createProtectionNeeds,
  deleteProtectionNeed,
  getProtectionNeeds,
  updateProtectionNeed,
} from '../../services/ProtectionApi'
import ActionableIssuesCard from './ActionableIssuesCard'
import GoalsCard from './GoalsCard'
import GoalsForm from './GoalsForm'
import ProtectionCard from './ProtectionCard'
import ProtectionForm from './ProtectionForm'
import '../../styles/Clients.css'

function ClientOverview({ client }) {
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

  const clientId = client.id

  useEffect(() => {
    let active = true

    async function loadGoals() {
      setGoalsLoading(true)
      setGoalsError('')
      setGoals([])

      try {
        const data = await getClientGoals(clientId)

        if (active) {
          setGoals(data)
        }
      } catch (error) {
        if (active) {
          setGoalsError(error.message)
        }
      } finally {
        if (active) {
          setGoalsLoading(false)
        }
      }
    }

    void loadGoals()

    return () => {
      active = false
    }
  }, [clientId])

  useEffect(() => {
    let active = true

    async function loadProtectionNeeds() {
      setProtectionLoading(true)
      setProtectionError('')
      setProtectionNeeds([])
      setIsProtectionFormOpen(false)
      setEditingProtection(null)

      try {
        const data = await getProtectionNeeds(clientId)

        if (active) {
          setProtectionNeeds(data)
        }
      } catch (error) {
        if (active) {
          setProtectionError(error.message)
        }
      } finally {
        if (active) {
          setProtectionLoading(false)
        }
      }
    }

    void loadProtectionNeeds()

    return () => {
      active = false
    }
  }, [clientId])

  useEffect(() => {
    let active = true

    async function loadActionableIssues() {
      setIssuesLoading(true)
      setIssuesError('')
      setActionableIssues([])

      try {
        const data = await getActionableIssues(clientId)

        if (active) {
          setActionableIssues(data)
        }
      } catch (error) {
        if (active) {
          setIssuesError(error.message)
        }
      } finally {
        if (active) {
          setIssuesLoading(false)
        }
      }
    }

    void loadActionableIssues()

    return () => {
      active = false
    }
  }, [clientId])

  // Save selected financial goals
  const handleSaveGoals = async (selectedGoals) => {
    await createClientGoals(clientId, selectedGoals)

    // Reload goals from the database
    const updatedGoals = await getClientGoals(clientId)

    setGoals(updatedGoals)
    setIsGoalsFormOpen(false)
  }

  const handleDeleteGoal = async (goalId) => {
    await deleteClientGoal(clientId, goalId)

    const updatedGoals = await getClientGoals(clientId)
    setGoals(updatedGoals)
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
      const response = await updateProtectionNeed(clientId, editingProtection.id, data)

      setProtectionNeeds((previous) =>
        previous.map((need) =>
          need.id === editingProtection.id ? response.protection_need : need,
        ),
      )
    } else {
      const response = await createProtectionNeeds(clientId, data)

      setProtectionNeeds((previous) => [...previous, ...response.protection_needs])
    }
  }

  const handleDeleteProtection = async (protectionId) => {
    await deleteProtectionNeed(clientId, protectionId)

    setProtectionNeeds((previous) => previous.filter((need) => need.id !== protectionId))
  }

  const details = [
    ['Email', client.email],
    ['Phone number', client.phone_number],
    ['Address', client.address],
    ['Age', client.age == null ? null : `${client.age} years`],
    ['Occupation', client.occupation],
    ['Planning stage', client.timeline],
  ]

  const financialSummary = [
    [
      'Annual income',
      client.annual_income == null ? null : Number(client.annual_income).toLocaleString(),
    ],
    ['Risk tolerance', client.risk_tolerance],
    [
      'Target retirement age',
      client.target_retirement_age == null ? null : `${client.target_retirement_age} years`,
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
          {financialSummary.map(([label, value]) => (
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

export default ClientOverview
