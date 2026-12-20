import React, { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { extractErrorMessage, traumaApi } from '../services/api'
import HospitalMap from '../components/HospitalMap'
import { ErrorAlert, LoadingState } from '../components/States'

export default function HospitalMapPage() {
  const [hospitals, setHospitals] = useState([])
  const [cityFilter, setCityFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  const load = useCallback(async (city) => {
    setLoading(true)
    setError('')
    try {
      const data = await traumaApi.listHospitals(city || undefined)
      setHospitals(data)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load hospitals for map.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load('')
  }, [load])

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
          onSubmit={(e) => {
            e.preventDefault()
            load(cityFilter.trim())
          }}
          className="flex items-center gap-2"
        >
          <input
            type="text"
            value={cityFilter}
            onChange={(e) => setCityFilter(e.target.value)}
            placeholder="Filter by city..."
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
          />
          <button
            type="submit"
            className="rounded-lg bg-[#0b1220] px-3.5 py-2 text-sm font-semibold text-white hover:bg-slate-800"
          >
            Filter
          </button>
          <button
            type="button"
            onClick={() => {
              setCityFilter('')
              load('')
            }}
            className="rounded-lg border border-slate-300 bg-white p-2 text-slate-700 hover:bg-slate-50"
            title="Refresh"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </form>
      </div>

      {loading ? (
        <LoadingState message="Loading hospitals..." />
      ) : error ? (
        <ErrorAlert message={error} onRetry={() => load(cityFilter.trim())} />
      ) : (
        <HospitalMap
          hospitals={hospitals}
          heightClass="h-[560px]"
          onSelectHospital={(id) => navigate(`/hospitals/${id}`)}
        />
      )}
    </div>
  )
}
