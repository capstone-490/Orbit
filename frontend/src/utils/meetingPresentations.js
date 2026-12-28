const normalize = (value) => value.trim().toLowerCase().replace(/[_-]+/g, ' ').replace(/\s+/g, ' ')

const PRESENTATION_STAGE_BY_MEETING_TYPE = new Map([
  ['introduction', 'Corporate Introduction'],
  ['corporate introduction', 'Corporate Introduction'],
  ['corporate introduction meeting', 'Corporate Introduction'],
  ['investment', 'Investment Education'],
  ['investment education', 'Investment Education'],
  ['investment education session', 'Investment Education'],
  ['tax', 'Tax Education'],
  ['tax education', 'Tax Education'],
  ['tax education session', 'Tax Education'],
  ['insurance', 'Insurance Education'],
  ['insurance education', 'Insurance Education'],
  ['insurance education session', 'Insurance Education'],
])

export function getPresentationStageForMeetingType(meetingType) {
  if (typeof meetingType !== 'string') return null
  return PRESENTATION_STAGE_BY_MEETING_TYPE.get(normalize(meetingType)) ?? null
}

export function findPresentationForStage(presentations, stage) {
  const expectedStage = normalize(stage)
  return presentations.find(
    (presentation) =>
      typeof presentation.stage === 'string' && normalize(presentation.stage) === expectedStage,
  )
}
