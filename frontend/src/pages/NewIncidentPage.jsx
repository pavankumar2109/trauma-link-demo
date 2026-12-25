import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Loader2, MapPin, PhoneCall, PlusCircle, ShieldAlert } from 'lucide-react'
import { extractErrorMessage, traumaApi } from '../services/api'
import { useAuth } from '../context/AuthContext'
import { humanizeLabel } from '../utils/format'
import { ErrorAlert } from '../components/States'

const SEVERITIES = ['critical', 'high', 'moderate', 'low']

export default function NewIncidentPage() {
  const navigate = useNavigate()
  const { isDispatcher } = useAuth()
  const [mappings, setMappings] = useState({})
  const [allCapabilities, setAllCapabilities] = useState([])
  const [category, setCategory] = useState('road_traffic_accident')
  const [severity, setSeverity] = useState('critical')
  const [selectedCaps, setSelectedCaps] = useState([])
  const [latitude, setLatitude] = useState('13.0827')
  const [longitude, setLongitude] = useState('80.2707')
  const [locationDescription, setLocationDescription] = useState('')
  const [notes, setNotes] = useState('')
  const [maxDistanceKm, setMaxDistanceKm] = useState('')
  const [maxResults, setMaxResults] = useState('5')
  const [submitting, setSubmitting] = useState(false)
  const [locating, setLocating] = useState(false)
  const [locationError, setLocationError] = useState('')
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})

  const handleUseMyLocation = () => {
    setLocationError('')
    if (!navigator.geolocation) {
      setLocationError('Geolocation is not supported by this browser. Enter coordinates manually.')
      return
    }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLatitude(position.coords.latitude.toFixed(6))
        setLongitude(position.coords.longitude.toFixed(6))
        setFieldErrors((prev) => ({ ...prev, latitude: undefined, longitude: undefined }))
        setLocating(false)
      },
      (err) => {
        setLocating(false)
        setLocationError(
          err.code === err.PERMISSION_DENIED
            ? 'Location permission denied. Enter coordinates manually.'
            : 'Unable to retrieve your location. Enter coordinates manually.'
        )
      },
      { enableHighAccuracy: true, timeout: 10000 }
    )
  }

  useEffect(() => {
    let active = true
    traumaApi
      .getEvaluation()
      .then((data) => {
        if (!active) return
        const map = data.incident_capability_mappings || {}
        setMappings(map)
        const caps = Object.keys(data.freshness_thresholds_minutes || {}).filter(
          (c) => c !== 'default'
        )
        setAllCapabilities(caps)
        if (map.road_traffic_accident) {
          setSelectedCaps(map.road_traffic_accident)
        }
      })
      .catch(() => {
        // Leave empty if backend unreachable; submit will show clear error
      })
    return () => {
      active = false
    }
  }, [])

  const handleCategoryChange = (nextCategory) => {
    setCategory(nextCategory)
    setSelectedCaps(mappings[nextCategory] || ['trauma_bay'])
  }

  const toggleCap = (cap) => {
    setSelectedCaps((prev) =>
      prev.includes(cap) ? prev.filter((c) => c !== cap) : [...prev, cap]
    )
  }

  const validate = () => {
    const errs = {}
    const lat = Number(latitude)
    const lon = Number(longitude)
    if (!category.trim()) errs.category = 'Select an incident category.'
    if (!Number.isFinite(lat) || lat < -90 || lat > 90) {
      errs.latitude = 'Latitude must be a number between -90 and 90.'
    }
    if (!Number.isFinite(lon) || lon < -180 || lon > 180) {
      errs.longitude = 'Longitude must be a number between -180 and 180.'
    }
    if (selectedCaps.length === 0) {
      errs.capabilities = 'Select at least one required capability.'
    }
    setFieldErrors(errs)
    return Object.keys(errs).length === 0
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (!validate()) return

    setSubmitting(true)
    try {
      const incident = await traumaApi.createIncident({
        category,
        severity,
        latitude: Number(latitude),
        longitude: Number(longitude),
        location_description: locationDescription.trim() || undefined,
        notes: notes.trim() || undefined,
      })

      const recResult = await traumaApi.recommend({
        ...(isDispatcher ? { incident_id: incident.id } : {}),
        latitude: Number(latitude),
        longitude: Number(longitude),
        category,
        required_capabilities_override: selectedCaps,
        ...(maxDistanceKm ? { max_distance_km: Number(maxDistanceKm) } : {}),
        ...(maxResults ? { max_results: Number(maxResults) } : {}),
      })

      try {
        sessionStorage.setItem(`trauma_link_incident_${incident.id}`, JSON.stringify(incident))
      } catch {
        // Ignore storage quota errors
      }

      const params = new URLSearchParams({ caps: selectedCaps.join(',') })
      if (maxDistanceKm) params.set('maxDist', maxDistanceKm)
      if (maxResults) params.set('maxResults', maxResults)
      navigate(`/recommendations/${incident.id}?${params.toString()}`, {
        state: { incident, recommendation: recResult },
      })
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to submit incident.'))
    } finally {
      setSubmitting(false)
    }
  }

  const categories = Object.keys(mappings).length > 0
    ? Object.keys(mappings)
    : ['road_traffic_accident', 'major_trauma', 'head_injury', 'cardiac_emergency', 'stroke', 'burn_injury']

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Create Emergency Incident
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Submit an incident to the live FastAPI backend and evaluate eligible hospitals using
          deterministic freshness rules and OSRM routing.
        </p>
      </div>

      <div className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
        <PhoneCall className="mt-0.5 h-5 w-5 shrink-0 text-red-600" />
        <div>
          <strong>Immediate life-safety rule:</strong> Always initiate emergency dispatch via{' '}
          <a href="tel:108" className="font-bold underline hover:text-red-700">
            108
          </a>{' '}
          /{' '}
          <a href="tel:112" className="font-bold underline hover:text-red-700">
            112
          </a>{' '}
          first. Never delay patient care while waiting for this prototype tool.
        </div>
      </div>

      {error && <ErrorAlert title="Submission failed" message={error} />}

      <form
        onSubmit={handleSubmit}
        className="space-y-6 rounded-xl border border-slate-200 bg-white p-6 shadow-xs"
      >
        <div className="grid gap-5 sm:grid-cols-2">
          <div>
            <label htmlFor="category" className="block text-sm font-semibold text-slate-800">
              Incident Type
            </label>
            <select
              id="category"
              value={category}
              onChange={(e) => handleCategoryChange(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
            >
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {humanizeLabel(cat)}
                </option>
              ))}
            </select>
            {fieldErrors.category && (
              <p className="mt-1 text-xs font-medium text-red-600">{fieldErrors.category}</p>
            )}
          </div>

          <div>
            <label htmlFor="severity" className="block text-sm font-semibold text-slate-800">
              Patient Condition / Severity
            </label>
            <select
              id="severity"
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
            >
              {SEVERITIES.map((sev) => (
                <option key={sev} value={sev}>
                  {humanizeLabel(sev)}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Required Capabilities */}
        <div>
          <div className="flex items-center justify-between">
            <label className="block text-sm font-semibold text-slate-800">
              Required Medical Capabilities
            </label>
            <span className="text-xs text-slate-500">
              Pre-filled from backend prototype mapping
            </span>
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            {(allCapabilities.length > 0
              ? allCapabilities
              : ['trauma_bay', 'ct_scan', 'blood_bank', 'operating_theater', 'icu', 'burn_unit']
            ).map((cap) => {
              const active = selectedCaps.includes(cap)
              return (
                <button
                  key={cap}
                  type="button"
                  onClick={() => toggleCap(cap)}
                  className={`rounded-full border px-3 py-1 text-xs font-semibold transition ${
                    active
                      ? 'border-red-600 bg-red-600 text-white'
                      : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {humanizeLabel(cap)}
                </button>
              )
            })}
          </div>
          {fieldErrors.capabilities && (
            <p className="mt-1 text-xs font-medium text-red-600">{fieldErrors.capabilities}</p>
          )}
        </div>

        {/* Coordinates */}
        <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-800">
              <MapPin className="h-4 w-4 text-red-600" />
              Incident Location (WGS84)
            </span>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={handleUseMyLocation}
                disabled={locating}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-800 hover:bg-slate-100 disabled:opacity-60"
              >
                {locating ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Locating...
                  </>
                ) : (
                  <>
                    <MapPin className="h-3.5 w-3.5 text-red-600" />
                    Use my location
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={() => {
                  setLocationError('')
                  setLatitude('13.0827')
                  setLongitude('80.2707')
                }}
                className="text-xs font-semibold text-red-600 hover:underline"
              >
                Use Chennai Demo Origin (13.0827, 80.2707)
              </button>
            </div>
          </div>
          {locationError && (
            <p className="text-xs font-medium text-amber-800">{locationError}</p>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="latitude" className="block text-xs font-semibold text-slate-700">
                Latitude (-90 to 90)
              </label>
              <input
                id="latitude"
                type="number"
                step="any"
                value={latitude}
                onChange={(e) => setLatitude(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 font-mono text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
              />
              {fieldErrors.latitude && (
                <p className="mt-1 text-xs font-medium text-red-600">{fieldErrors.latitude}</p>
              )}
            </div>
            <div>
              <label htmlFor="longitude" className="block text-xs font-semibold text-slate-700">
                Longitude (-180 to 180)
              </label>
              <input
                id="longitude"
                type="number"
                step="any"
                value={longitude}
                onChange={(e) => setLongitude(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 font-mono text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
              />
              {fieldErrors.longitude && (
                <p className="mt-1 text-xs font-medium text-red-600">{fieldErrors.longitude}</p>
              )}
            </div>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label
              htmlFor="location_description"
              className="block text-sm font-semibold text-slate-800"
            >
              Location Description (optional)
            </label>
            <input
              id="location_description"
              type="text"
              value={locationDescription}
              onChange={(e) => setLocationDescription(e.target.value)}
              placeholder="e.g., Ring Road Flyover Junction"
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
            />
          </div>
          <div>
            <label htmlFor="notes" className="block text-sm font-semibold text-slate-800">
              Clinical / Scene Notes (optional)
            </label>
            <input
              id="notes"
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Brief non-PII note for prototype"
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="max_distance_km" className="block text-sm font-semibold text-slate-800">
              Search Range (km)
            </label>
            <select
              id="max_distance_km"
              value={maxDistanceKm}
              onChange={(e) => setMaxDistanceKm(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
            >
              <option value="">Any distance</option>
              <option value="15">Within 15 km</option>
              <option value="30">Within 30 km</option>
              <option value="50">Within 50 km</option>
              <option value="100">Within 100 km</option>
            </select>
          </div>
          <div>
            <label htmlFor="max_results" className="block text-sm font-semibold text-slate-800">
              Max Hospitals Returned
            </label>
            <select
              id="max_results"
              value={maxResults}
              onChange={(e) => setMaxResults(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
            >
              <option value="3">Top 3</option>
              <option value="5">Top 5</option>
              <option value="10">Top 10</option>
              <option value="">All eligible</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4">
          <div className="inline-flex items-center gap-1.5 text-xs text-slate-500">
            <ShieldAlert className="h-4 w-4 text-slate-400" />
            Stale, expired, unknown & missing capabilities are strictly excluded.
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-red-600 px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-red-700 disabled:opacity-60"
          >
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Submitting & Matching...
              </>
            ) : (
              <>
                <PlusCircle className="h-4 w-4" />
                Create Incident & Recommend Hospitals
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  )
}
