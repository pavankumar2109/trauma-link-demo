import React, { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Building2, MapPin, Phone, Search } from 'lucide-react'
import { extractErrorMessage, traumaApi } from '../services/api'
import { DemoBadge, FreshnessBadge } from '../components/Badges'
import { EmptyState, ErrorAlert, LoadingState } from '../components/States'

export default function HospitalsListPage() {
  const [hospitals, setHospitals] = useState([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await traumaApi.listHospitals()
      setHospitals(data)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load hospitals.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const filtered = hospitals.filter((h) => {
    const q = query.trim().toLowerCase()
    if (!q) return true
    return (
      h.name.toLowerCase().includes(q) ||
      h.city.toLowerCase().includes(q) ||
      h.code.toLowerCase().includes(q)
    )
  })

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Hospitals</h1>
          <p className="mt-1 text-sm text-slate-600">
            Browse registered hospitals and inspect their capability freshness states.
          </p>
        </div>
        <div className="relative w-full sm:w-72">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by name, city, or code..."
            className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
          />
        </div>
      </div>

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorAlert message={error} onRetry={load} />
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={Building2}
          title="No matching hospitals"
          description="Try clearing your search filter."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {filtered.map((h) => (
            <div
              key={h.id}
              className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition hover:border-slate-300 hover:shadow-sm"
            >
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="break-words text-base font-bold leading-snug text-slate-900">{h.name}</h2>
                      <DemoBadge isDemo={h.is_demo} />
                    </div>
                    <p className="font-mono text-xs text-slate-500">{h.code}</p>
                  </div>
                  <FreshnessBadge state={h.overall_freshness} className="shrink-0" />
                </div>

                <div className="mt-3 space-y-1 text-xs text-slate-600">
                  <p className="flex min-w-0 items-start gap-1.5 break-words">
                    <MapPin className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                    {h.address}, {h.city}
                    {h.state ? `, ${h.state}` : ''}
                  </p>
                  {h.phone && (
                    <p className="flex items-center gap-1.5">
                      <Phone className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                      <a
                        href={`tel:${h.phone.replace(/\s+/g, '')}`}
                        className="font-medium text-red-700 underline hover:text-red-800"
                      >
                        {h.phone}
                      </a>
                    </p>
                  )}
                </div>

                <p className="mt-3 break-words rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-600">
                  {h.data_source_note}
                </p>
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
                <span className="text-xs font-medium text-slate-500">
                  {h.capability_count} capability record(s)
                </span>
                <Link
                  to={`/hospitals/${h.id}`}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-red-600 hover:text-red-700"
                >
                  View Details
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
