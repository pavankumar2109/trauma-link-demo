import React, { useCallback, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  PhoneCall,
  RefreshCw,
  Route,
  ShieldX,
  XCircle,
} from 'lucide-react'
import { extractErrorMessage, traumaApi } from '../services/api'
import { useAuth } from '../context/AuthContext'
import { formatAgeMinutes, formatTimestamp, humanizeLabel } from '../utils/format'
import {
  DemoBadge,
  FreshnessBadge,
  MLAdvisoryCard,
  SelfReportedBadge,
  StatusBadge,
} from '../components/Badges'
import HospitalMap from '../components/HospitalMap'
import { ErrorAlert, LoadingState } from '../components/States'

export default function RecommendationsPage() {
  const { incidentId } = useParams()
  const { isDispatcher } = useAuth()
  const [searchParams] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()

  const capsOverrideParam = searchParams.get('caps')
  const maxDistParam = searchParams.get('maxDist')
  const maxResultsParam = searchParams.get('maxResults')
  const capsOverride = capsOverrideParam
    ? capsOverrideParam
        .split(',')
        .map((c) => c.trim())
        .filter(Boolean)
    : undefined
  const rangeAndCountParams = {
    ...(maxDistParam && Number(maxDistParam) > 0 ? { max_distance_km: Number(maxDistParam) } : {}),
    ...(maxResultsParam && Number(maxResultsParam) > 0 ? { max_results: Number(maxResultsParam) } : {}),
  }

  const getCachedIncident = () => {
    if (location.state?.incident) return location.state.incident
    try {
      const raw = sessionStorage.getItem(`trauma_link_incident_${incidentId}`)
      return raw ? JSON.parse(raw) : null
    } catch {
      return null
    }
  }

  const [incident, setIncident] = useState(() => getCachedIncident())
  const [result, setResult] = useState(location.state?.recommendation || null)
  const [hospitals, setHospitals] = useState([])
  const [loading, setLoading] = useState(!location.state?.recommendation)
  const [error, setError] = useState('')

  const loadData = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const hPromise = traumaApi.listHospitals()
      if (isDispatcher) {
        const [hList, recData, incData] = await Promise.all([
          hPromise,
          traumaApi.recommend({
            incident_id: Number(incidentId),
            ...(capsOverride && capsOverride.length > 0
              ? { required_capabilities_override: capsOverride }
              : {}),
            ...rangeAndCountParams,
          }),
          traumaApi.getIncident(incidentId).catch(() => null),
        ])
        setHospitals(hList)
        setResult(recData)
        if (incData) setIncident(incData)
      } else {
        const cachedIncident = getCachedIncident()
        if (!cachedIncident) {
          setError(
            'Sign in as a dispatcher or admin to reload stored incident recommendations, or create a new incident.'
          )
          return
        }
        const [hList, recData] = await Promise.all([
          hPromise,
          traumaApi.recommend({
            latitude: cachedIncident.latitude,
            longitude: cachedIncident.longitude,
            category: cachedIncident.category,
            ...(capsOverride && capsOverride.length > 0
              ? { required_capabilities_override: capsOverride }
              : {}),
            ...rangeAndCountParams,
          }),
        ])
        setHospitals(hList)
        setResult(recData)
        setIncident(cachedIncident)
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to fetch hospital recommendations.'))
    } finally {
      setLoading(false)
    }
  }, [incidentId, capsOverrideParam, maxDistParam, maxResultsParam, isDispatcher])

  useEffect(() => {
    if (!result || !hospitals.length) {
      if (!result) {
        loadData()
      } else {
        traumaApi.listHospitals().then(setHospitals).catch(() => {})
      }
    }
  }, [result, hospitals.length, loadData])

  if (loading) return <LoadingState message="Evaluating hospital freshness and routing..." />
  if (error) return <ErrorAlert message={error} onRetry={loadData} />
  if (!result) return null

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link
            to="/"
            className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 hover:text-slate-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Dashboard
          </Link>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
            Hospital Recommendation Results
          </h1>
          {incident && (
            <p className="mt-1 text-sm text-slate-600">
              Incident <span className="font-mono font-semibold">{incident.incident_code}</span> •{' '}
              {humanizeLabel(result.category)} • Severity:{' '}
              <strong className="uppercase">{incident.severity}</strong>
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={loadData}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-4 w-4" />
          Re-evaluate
        </button>
      </div>

      {/* Required Capabilities Strip */}
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white p-4 text-xs shadow-xs">
        <span className="font-semibold uppercase tracking-wide text-slate-500">
          Required Capabilities:
        </span>
        {result.required_capabilities.map((cap) => (
          <span
            key={cap}
            className="rounded-full border border-slate-300 bg-slate-100 px-2.5 py-0.5 font-semibold text-slate-800"
          >
            {humanizeLabel(cap)}
          </span>
        ))}
      </div>

      {/* Refusal Banner (exact required phrasing) */}
      {!result.match_found && (
        <div
          role="alert"
          className="rounded-xl border-2 border-red-400 bg-red-50 p-6 text-red-950 shadow-xs"
        >
          <div className="flex items-start gap-3">
            <ShieldX className="mt-0.5 h-7 w-7 shrink-0 text-red-600" />
            <div className="space-y-2">
              <h2 className="text-lg font-bold text-red-800">
                No trustworthy hospital match available. Contact emergency services immediately
                through 108/112.
              </h2>
              <p className="text-sm text-red-900">{result.message}</p>
              <div className="flex flex-wrap items-center gap-2">
                <a
                  href="tel:108"
                  className="inline-flex items-center gap-2 rounded-lg bg-red-700 px-4 py-2 text-sm font-bold text-white hover:bg-red-800"
                >
                  <PhoneCall className="h-4 w-4" />
                  Call 108
                </a>
                <a
                  href="tel:112"
                  className="inline-flex items-center gap-2 rounded-lg bg-red-700 px-4 py-2 text-sm font-bold text-white hover:bg-red-800"
                >
                  <PhoneCall className="h-4 w-4" />
                  Call 112
                </a>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Map */}
      {incident && (
        <HospitalMap
          hospitals={hospitals}
          incidentLocation={{
            latitude: incident.latitude,
            longitude: incident.longitude,
            label: `${incident.incident_code} (${humanizeLabel(incident.category)})`,
          }}
          recommendations={result.recommendations}
          heightClass="h-[360px]"
          onSelectHospital={(id) => navigate(`/hospitals/${id}`)}
        />
      )}

      {/* Eligible Ranked Hospitals */}
      {result.recommendations.length > 0 && (
        <div className="space-y-4">
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <CheckCircle2 className="h-5 w-5 text-emerald-600" />
            Eligible Ranked Hospitals ({result.recommendations.length})
          </h2>
          {result.recommendations.map((rec) => {
            const destinationHospital = hospitals.find((hospital) => hospital.id === rec.hospital_id)
            return (
            <div
              key={rec.hospital_id}
              className={`rounded-xl border bg-white p-5 shadow-xs ${
                rec.rank === 1 ? 'border-emerald-400 ring-1 ring-emerald-200' : 'border-slate-200'
              }`}
            >
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-[#0b1220] text-xs font-bold text-white">
                      #{rec.rank}
                    </span>
                    <Link
                      to={`/hospitals/${rec.hospital_id}`}
                      className="text-lg font-bold text-slate-900 hover:text-red-600"
                    >
                      {rec.hospital_name}
                    </Link>
                    <DemoBadge isDemo={rec.is_demo} />
                    <SelfReportedBadge isSelfReported={rec.is_self_reported} />
                    <FreshnessBadge state={rec.overall_freshness} />
                  </div>
                  <p className="text-xs text-slate-500">
                    Code: {rec.hospital_code} • City: {rec.city}
                  </p>
                </div>
                <div className="flex flex-wrap items-center justify-start gap-3 sm:justify-end">
                  {incident && destinationHospital && (
                    <a
                      href={`https://www.google.com/maps/dir/?api=1&origin=${incident.latitude},${incident.longitude}&destination=${destinationHospital.latitude},${destinationHospital.longitude}&travelmode=driving`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-xs font-semibold text-sky-900 hover:bg-sky-100"
                    >
                      <Route className="h-4 w-4" />
                      Open directions
                    </a>
                  )}
                  <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5">
                    <div className="text-[10px] font-semibold uppercase text-slate-500">
                      Est. Travel
                    </div>
                    <div className="text-sm font-bold text-slate-900">
                      ~{rec.estimated_travel_minutes} min
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5">
                    <div className="text-[10px] font-semibold uppercase text-slate-500">
                      Freshness Score
                    </div>
                    <div className="text-sm font-bold text-emerald-700">
                      {(rec.freshness_score * 100).toFixed(0)}%
                    </div>
                  </div>
                </div>
              </div>

              {/* Honest Routing Box */}
              <div
                className={`mt-4 flex items-start gap-2.5 rounded-lg border p-3 text-xs ${
                  rec.routing_source === 'osrm'
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                    : 'border-amber-200 bg-amber-50 text-amber-900'
                }`}
              >
                {rec.routing_source === 'osrm' ? (
                  <Route className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
                ) : (
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                )}
                <div className="space-y-0.5">
                  <div>
                    {rec.routing_source === 'osrm' && rec.road_distance_km !== null ? (
                      <>
                        <strong>OSRM road distance:</strong> {rec.road_distance_km.toFixed(2)} km •{' '}
                        <span className="opacity-80">
                          Straight-line: {rec.straight_line_distance_km.toFixed(2)} km
                        </span>
                      </>
                    ) : (
                      <>
                        <strong>Road distance unavailable (OSRM fallback).</strong> Straight-line
                        distance: {rec.straight_line_distance_km.toFixed(2)} km —{' '}
                        <em>not actual road distance</em>.
                      </>
                    )}
                  </div>
                  <p className="opacity-90">{rec.routing_note}</p>
                </div>
              </div>

              {/* Matched Capabilities */}
              <div className="mt-4 grid gap-3 md:grid-cols-2 lg:grid-cols-3">
                {rec.matched_capabilities.map((cap) => (
                  <div
                    key={cap.capability_type}
                    className="space-y-2 rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900">
                        {humanizeLabel(cap.capability_type)}
                      </span>
                      <StatusBadge status={cap.reported_status} />
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <FreshnessBadge state={cap.freshness_state} />
                      <SelfReportedBadge isSelfReported={cap.is_self_reported} />
                    </div>
                    <div className="flex items-center gap-1 text-[11px] text-slate-500">
                      <Clock className="h-3 w-3" />
                      {formatAgeMinutes(cap.age_minutes)} ({formatTimestamp(cap.last_updated_at)})
                    </div>
                    <MLAdvisoryCard advisory={cap.ml_staleness_advisory} compact />
                  </div>
                ))}
              </div>

              {/* Reasons */}
              <ul className="mt-4 space-y-1 border-t border-slate-100 pt-3 text-xs text-slate-600">
                {rec.reasons.map((r, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-500" />
                    <span>{r}</span>
                  </li>
                ))}
              </ul>
            </div>
            )
          })}
        </div>
      )}

      {/* Excluded Hospitals */}
      {result.excluded_hospitals.length > 0 && (
        <div className="space-y-3">
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <XCircle className="h-5 w-5 text-red-600" />
            Excluded Hospitals ({result.excluded_hospitals.length})
          </h2>
          <div className="grid gap-3 md:grid-cols-2">
            {result.excluded_hospitals.map((ex) => (
              <div
                key={ex.hospital_id}
                className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
              >
                <div className="flex items-center justify-between">
                  <Link
                    to={`/hospitals/${ex.hospital_id}`}
                    className="text-sm font-semibold text-slate-900 hover:text-red-600"
                  >
                    {ex.hospital_name}
                  </Link>
                  <span className="rounded bg-red-50 px-2 py-0.5 text-[11px] font-semibold text-red-700">
                    Excluded
                  </span>
                </div>
                <ul className="mt-2 space-y-1 text-xs text-slate-600">
                  {ex.exclusion_reasons.map((reason, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-red-500" />
                      <span>{reason}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
