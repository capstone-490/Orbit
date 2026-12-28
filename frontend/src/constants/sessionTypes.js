export const SESSION_TYPES = {
  introduction: {
    label: 'Introduction Meeting',
    minutes: 60,
    bg: '#EAF2FF',
    bd: '#B8D0FF',
    fg: '#2454A6',
    dot: '#3975D7',
  },

  investment: {
    label: 'Investment Education Session',
    minutes: 60,
    bg: '#FFF3E5',
    bd: '#F4CCA0',
    fg: '#99500B',
    dot: '#D98224',
  },

  tax: {
    label: 'Tax Education Session',
    minutes: 60,
    bg: '#E8F7EF',
    bd: '#B2E2C6',
    fg: '#176B42',
    dot: '#29945D',
  },

  insurance: {
    label: 'Insurance Education Session',
    minutes: 60,
    bg: '#F2ECFF',
    bd: '#D0BDF5',
    fg: '#6235A5',
    dot: '#8959D6',
  },

  financial: {
    label: 'Financial Needs Analysis',
    minutes: 60,
    bg: '#FCEBF0',
    bd: '#F0B9CA',
    fg: '#A32D55',
    dot: '#D64C78',
  },

  planning: {
    label: 'Financial Planning',
    minutes: 60,
    bg: '#E5F6F6',
    bd: '#A9DEDC',
    fg: '#176B70',
    dot: '#26999B',
  },

  business: {
    label: 'Business Presentation',
    minutes: 60,
    bg: '#FFF8DB',
    bd: '#EBD98A',
    fg: '#7A5F00',
    dot: '#C9A200',
  },
}

export const TIMELINE_TO_SESSION_TYPE = {
  'Corporate Introduction': 'introduction',
  'Investment Education': 'investment',
  'Tax Education': 'tax',
  'Insurance Education': 'insurance',
  'Financial Needs Analysis': 'financial',
  'Financial Plan': 'planning',
}

export function getMeetingTypeLabel(category) {
  if (!category) return 'General meeting'
  const matchingType = SESSION_TYPES[category]
  if (matchingType) return matchingType.label
  const normalizedCategory = category.trim().toLowerCase()
  const matchingLabel = Object.values(SESSION_TYPES).find(
    (sessionType) => sessionType.label.toLowerCase() === normalizedCategory,
  )
  return matchingLabel?.label ?? category
}
