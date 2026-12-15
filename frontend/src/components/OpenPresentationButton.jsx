import { useState } from 'react'
import { FiExternalLink } from 'react-icons/fi'
import { getClientPresentations } from '../api/client_presentations'
import {
  findPresentationForStage,
  getPresentationStageForMeetingType,
} from '../utils/meetingPresentations'
import '../styles/OpenPresentationButton.css'

function OpenPresentationButton({ clientId, meetingType, compact = false, className = '' }) {
  const stage = getPresentationStageForMeetingType(meetingType)
  const [isOpening, setIsOpening] = useState(false)
  const [error, setError] = useState('')

  if (!stage || !clientId) return null

  const handleOpen = async () => {
    setError('')
    const presentationWindow = window.open('about:blank', '_blank')
    if (!presentationWindow) {
      setError('Allow pop-ups to open this presentation.')
      return
    }

    presentationWindow.opener = null
    setIsOpening(true)
    try {
      const presentations = await getClientPresentations(clientId)
      const presentation = findPresentationForStage(presentations, stage)
      if (!presentation) {
        throw new Error(`No ${stage} presentation is available for this client.`)
      }
      if (!presentation.deck_url) {
        throw new Error('A deck link is not configured for this presentation.')
      }

      const deckUrl = new URL(presentation.deck_url, window.location.origin)
      if (deckUrl.protocol !== 'http:' && deckUrl.protocol !== 'https:') {
        throw new Error('The configured deck link is invalid.')
      }
      presentationWindow.location.href = deckUrl.href
    } catch (openError) {
      presentationWindow.close()
      setError(openError.message || 'Unable to open this presentation.')
    } finally {
      setIsOpening(false)
    }
  }

  return (
    <span className={`open-presentation-control ${className}`.trim()}>
      <button
        type="button"
        className={`open-presentation-button${compact ? ' compact' : ''}`}
        aria-label={`Open ${stage} presentation`}
        title={`Open ${stage} presentation`}
        disabled={isOpening}
        onClick={() => void handleOpen()}
      >
        {compact ? (
          <FiExternalLink aria-hidden="true" />
        ) : isOpening ? (
          'Opening...'
        ) : (
          'Open presentation'
        )}
      </button>
      {error && (
        <span className="open-presentation-error" role="alert">
          {error}
        </span>
      )}
    </span>
  )
}

export default OpenPresentationButton
