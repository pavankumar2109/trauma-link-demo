import React, { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { extractErrorMessage, traumaApi } from '../services/api'
import HospitalMap from '../components/HospitalMap'
import { FreshnessBadge } from '../components/Badges'
import { ErrorAlert, LoadingState } from '../components/States'

export default function HospitalMapPage() {
  const [hospitals, setHospitals] = useState([])
  const [cityFilter, setCityFilter] = useState('')
  const [freshnessFilter, setFreshnessFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await traumaApi.listHospitals()
      setHospitals(data)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load hospitals for map.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const cities = [...new Set(hospitals.map((hospital) => hospital.city))].sort()
  const filteredHospitals = hospitals.filter((hospital) => {
    const matchesCity = !cityFilter || hospital.city === cityFilter
    const matchesFreshness =
      freshnessFilter === 'all' || hospital.overall_freshness === freshnessFilter
    return matchesCity && matchesFreshness
  })

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Hospital Map</h1>
          <p className="mt-1 text-sm text-slate-600">
            Interactive OpenStreetMap view of registered hospitals colored by deterministic
            freshness state.
          </p>
        </div>
        <form
          onSubmit={(e) => e.preventDefault()}
          className="flex flex-wrap items-center gap-2"
        >
          <label htmlFor="map-city-filter" className="sr-only">Filter hospitals by city</label>
          <select
            id="map-city-filter"
            value={cityFilter}
            onChange={(e) => setCityFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
          >
            <option value="">All cities</option>
            {cities.map((city) => <option key={city} value={city}>{city}</option>)}
          </select>
          <label htmlFor="map-freshness-filter" className="sr-only">Filter by freshness</label>
          <select
            id="map-freshness-filter"
            value={freshnessFilter}
            onChange={(e) => setFreshnessFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
          >
            <option value="all">All freshness states</option>
            {['Current', 'Stale', 'Expired', 'Unknown'].map((state) => (
              <option key={state} value={state}>{state}</option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => {
              setCityFilter('')
              setFreshnessFilter('all')
              load()
            }}
            className="rounded-lg border border-slate-300 bg-white p-2 text-slate-700 hover:bg-slate-50"
            aria-label="Refresh hospital list and clear filters"
            title="Refresh"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </form>
      </div>

      {loading ? (
        <LoadingState message="Loading hospitals..." />
      ) : error ? (
        <ErrorAlert message={error} onRetry={load} />
      ) : (
        <>
          <p className="text-sm text-slate-600" aria-live="polite">
            Showing {filteredHospitals.length} of {hospitals.length} hospitals. The directory remains available below if map tiles cannot load.
          </p>
          {filteredHospitals.length > 0 ? (
            <HospitalMap
              hospitals={filteredHospitals}
              heightClass="h-[560px]"
              onSelectHospital={(id) => navigate(`/hospitals/${id}`)}
            />
          ) : (
            <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
              No hospitals match these filters.
            </div>
          )}
          <section aria-labelledby="hospital-directory-heading" className="space-y-3">
            <h2 id="hospital-directory-heading" className="text-base font-semibold text-slate-900">
              Hospital directory
            </h2>
            {filteredHospitals.length > 0 ? (
              <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {filteredHospitals.map((hospital) => (
                  <li key={hospital.id}>
                    <Link
                      to={`/hospitals/${hospital.id}`}
                      className="flex h-full items-start justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 hover:border-slate-300 hover:shadow-sm"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block break-words text-sm font-semibold text-slate-900">{hospital.name}</span>
                        <span className="mt-1 block text-xs text-slate-500">
                          {hospital.city}, {hospital.state}
                        </span>
                        {!hospital.is_demo && (
                          <span className="mt-1 block text-xs text-amber-800">
                            Public location listing; live availability is unverified.
                          </span>
                        )}
                      </span>
                      <FreshnessBadge state={hospital.overall_freshness} className="shrink-0" />
                    </Link>
                  </li>
                ))}
              </ul>
            ) : null}
          </section>
        </>
      )}
    </div>
  )
}
