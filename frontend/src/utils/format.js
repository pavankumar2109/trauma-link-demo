export function formatTimestamp(value) {
  if (!value) return 'Never reported'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Invalid timestamp'
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatAgeMinutes(ageMinutes) {
  if (ageMinutes === null || ageMinutes === undefined) return 'Unknown age'
  if (ageMinutes < 1) return 'Just now'
  if (ageMinutes < 60) return `${Math.round(ageMinutes)} min ago`
  const hours = ageMinutes / 60
  if (hours < 24) return `${hours.toFixed(1)} hr ago`
  return `${(hours / 24).toFixed(1)} d ago`
}

export function humanizeLabel(value) {
  if (!value) return 'Unknown'
  return String(value)
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

export function getFreshnessMeta(state) {
  switch (state) {
    case 'Current':
      return {
        label: 'Current',
        badge: 'bg-emerald-50 text-emerald-700 border-emerald-200',
        dot: 'bg-emerald-500',
        hex: '#10b981',
        description: 'Within configured prototype freshness threshold.',
      }
    case 'Stale':
      return {
        label: 'Stale',
        badge: 'bg-amber-50 text-amber-800 border-amber-200',
        dot: 'bg-amber-500',
        hex: '#f59e0b',
        description: 'Outdated — requires staff re-verification before counting as available.',
      }
    case 'Expired':
      return {
        label: 'Expired',
        badge: 'bg-red-50 text-red-700 border-red-200',
        dot: 'bg-red-600',
        hex: '#dc2626',
        description: 'Expired — never counted as confirmed availability.',
      }
    default:
      return {
        label: 'Unknown',
        badge: 'bg-slate-100 text-slate-700 border-slate-300',
        dot: 'bg-slate-500',
        hex: '#64748b',
        description: 'No timestamped update available.',
      }
  }
}

export function getStatusBadge(status) {
  const s = (status || 'unknown').toLowerCase()
  switch (s) {
    case 'available':
    case 'on_call':
      return 'bg-emerald-50 text-emerald-700 border-emerald-200'
    case 'limited':
      return 'bg-amber-50 text-amber-800 border-amber-200'
    case 'unavailable':
      return 'bg-red-50 text-red-700 border-red-200'
    default:
      return 'bg-slate-100 text-slate-700 border-slate-300'
  }
}
