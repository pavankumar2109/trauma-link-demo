import React, { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BrainCircuit,
  Building2,
  CheckCircle2,
  Clock,
  HelpCircle,
  PlusCircle,
  RefreshCw,
  Route,
  XCircle,
} from 'lucide-react'
import { extractErrorMessage, traumaApi } from '../services/api'
import { useAuth } from '../context/AuthContext'
import { formatTimestamp, humanizeLabel } from '../utils/format'
import { DemoBadge, FreshnessBadge } from '../components/Badges'
import HospitalMap from '../components/HospitalMap'
import { EmptyState, ErrorAlert, LoadingState } from '../components/States'

export default function DispatcherDashboard({ health }) {
  const { isDispatcher } = useAuth()
  const [hospitals, setHospitals] = useState([])
  const [incidents, setIncidents] = useState([])
  const [evaluation, setEvaluation] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const navigate = useNavigate()

  const loadDashboard = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [hList, evalData, iList] = await Promise.all([
        traumaApi.listHospitals(),
        traumaApi.getEvaluation(),
        isDispatcher ? traumaApi.listIncidents() : Promise.resolve([]),
      ])
      setHospitals(hList)
      setEvaluation(evalData)
      setIncidents(iList)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load dispatcher overview.'))
    } finally {
      setLoading(false)
    }
  }, [isDispatcher])

  useEffect(() => {
    loadDashboard()
  }, [loadDashboard])

  if (loading) return <LoadingState message="Loading live dispatcher dashboard..." />
  if (error) return <ErrorAlert message={error} onRetry={loadDashboard} />

  const breakdown = evaluation?.system_summary?.capability_freshness_breakdown || {
    Current: 0,
    Stale: 0,
    Expired: 0,
    Unknown: 0,
  }
  const mlInfo = evaluation?.ml_model_info || {}

  const stats = [
    {
      label: 'Current',
      value: breakdown.Current ?? 0,
      icon: CheckCircle2,
      color: 'text-emerald-700 bg-emerald-50 border-emerald-200',
      sub: 'Within expiry threshold',
    },
    {
      label: 'Stale',
      value: breakdown.Stale ?? 0,
      icon: Clock,
      color: 'text-amber-800 bg-amber-50 border-amber-200',
      sub: 'Needs re-verification',
    },
    {
      label: 'Expired',
      value: breakdown.Expired ?? 0,
      icon: XCircle,
      color: 'text-red-700 bg-red-50 border-red-200',
      sub: 'Excluded from matching',
    },
    {
      label: 'Unknown',
      value: breakdown.Unknown ?? 0,
      icon: HelpCircle,
      color: 'text-slate-700 bg-slate-100 border-slate-300',
      sub: 'No timestamped update',
    },
  ]

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Dispatcher Dashboard
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Real-time snapshot of registered hospitals, deterministic capability freshness, and recent incidents.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={loadDashboard}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-xs transition hover:bg-slate-50"
          >
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
          <Link
            to="/incidents/new"
            className="inline-flex items-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white shadow-xs transition hover:bg-red-700"
          >
            <PlusCircle className="h-4 w-4" />
            New Emergency Incident
          </Link>
        </div>
      </div>

      {/* Freshness KPI Grid */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stats.map(({ label, value, icon: Icon, color, sub }) => (
          <div key={label} className={`rounded-xl border p-4 shadow-xs ${color}`}>
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide">{label}</span>
              <Icon className="h-4 w-4" />
            </div>
            <div className="mt-2 text-3xl font-bold tabular-nums">{value}</div>
            <div className="mt-1 text-xs opacity-80">{sub}</div>
          </div>
        ))}
      </div>

      {/* System Status & ML Advisory Disclosure */}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <Activity className="h-4 w-4 text-emerald-600" />
            Backend Status
          </div>
          <div className="mt-2 text-lg font-bold text-slate-900">
            {health?.status === 'ok' ? 'Operational' : 'Degraded'}
          </div>
          <p className="mt-1 text-xs text-slate-600">
            {hospitals.length} hospital(s) • {evaluation?.system_summary?.capability_count ?? 0} capabilities tracked
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <Route className="h-4 w-4 text-sky-600" />
            Road Routing (OSRM)
          </div>
          <div className="mt-2 text-lg font-bold text-slate-900">
            {evaluation?.system_summary?.routing_osrm_enabled ? 'OSRM Enabled' : 'Offline Fallback'}
          </div>
          <p className="mt-1 text-xs text-slate-600">
            Straight-line distance is never reported as road distance.
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <BrainCircuit className="h-4 w-4 text-slate-700" />
            ML Staleness Model
          </div>
          <div className="mt-2 text-lg font-bold text-slate-900">
            {mlInfo.model_loaded ? 'Loaded (Advisory)' : 'Rule-Based Fallback'}
          </div>
          <p className="mt-1 text-xs text-slate-600">
            Trained on <strong>SYNTHETIC_SIMULATED</strong> data; never confirms availability.
          </p>
        </div>
      </div>

      {/* Warning if stale/expired/unknown exist */}
      {((breakdown.Stale ?? 0) > 0 || (breakdown.Expired ?? 0) > 0 || (breakdown.Unknown ?? 0) > 0) && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          <div>
            <strong>Data freshness notice:</strong>{' '}
            {breakdown.Stale ?? 0} stale, {breakdown.Expired ?? 0} expired, and{' '}
            {breakdown.Unknown ?? 0} unknown capability record(s) are currently excluded from
            confirmed availability until hospital staff submit fresh check-ins.
          </div>
        </div>
      )}

      {/* Map + Registered Hospitals */}
      <div className="grid gap-6 xl:grid-cols-5">
        <div className="xl:col-span-3">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">Registered Hospitals Map</h2>
            <Link to="/map" className="text-xs font-semibold text-red-600 hover:text-red-700">
              Open full map →
            </Link>
          </div>
          <HospitalMap
            hospitals={hospitals}
            heightClass="h-[360px]"
            onSelectHospital={(id) => navigate(`/hospitals/${id}`)}
          />
        </div>

        <div className="xl:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">Hospitals Overview</h2>
            <Link to="/hospitals" className="text-xs font-semibold text-red-600 hover:text-red-700">
              View all →
            </Link>
          </div>
          <div className="space-y-2.5">
            {hospitals.length === 0 ? (
              <EmptyState
                icon={Building2}
                title="No hospitals registered"
                description="Run seed.py on the backend or add hospitals as an admin."
              />
            ) : (
              hospitals.map((h) => (
                <Link
                  key={h.id}
                  to={`/hospitals/${h.id}`}
                  className="block rounded-xl border border-slate-200 bg-white p-3.5 shadow-xs transition hover:border-slate-300 hover:shadow-sm"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="truncate text-sm font-semibold text-slate-900">
                          {h.name}
                        </span>
                        <DemoBadge isDemo={h.is_demo} />
                      </div>
                      <p className="mt-0.5 text-xs text-slate-500">
                        {h.city} • {h.capability_count} capability record(s)
                      </p>
                    </div>
                    <FreshnessBadge state={h.overall_freshness} />
                  </div>
                </Link>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Recent Incidents */}
      <div>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900">Recent Incidents</h2>
          <Link to="/incidents/new" className="text-xs font-semibold text-red-600 hover:text-red-700">
            Create incident →
          </Link>
        </div>
        {!isDispatcher ? (
          <EmptyState
            icon={PlusCircle}
            title="Dispatcher or admin sign-in required"
            description="Sign in with a dispatcher or admin account to view logged incidents. Anyone can still create a new emergency incident and get recommendations."
            action={
              <Link
                to="/staff"
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#0b1220] px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800"
              >
                Sign In
              </Link>
            }
          />
        ) : incidents.length === 0 ? (
          <EmptyState
            icon={PlusCircle}
            title="No incidents logged yet"
            description="Create a new emergency incident to run live freshness-gated hospital recommendations."
            action={
              <Link
                to="/incidents/new"
                className="inline-flex items-center gap-1.5 rounded-lg bg-red-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-red-700"
              >
                <PlusCircle className="h-3.5 w-3.5" />
                Create Incident
              </Link>
            }
          />
        ) : (
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">
                  <tr>
                    <th className="px-4 py-3">Code</th>
                    <th className="px-4 py-3">Category</th>
                    <th className="px-4 py-3">Severity</th>
                    <th className="px-4 py-3">Coordinates</th>
                    <th className="px-4 py-3">Created</th>
                    <th className="px-4 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {incidents.slice(0, 8).map((inc) => (
                    <tr key={inc.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-900">
                        {inc.incident_code}
                      </td>
                      <td className="px-4 py-3 text-slate-800">{humanizeLabel(inc.category)}</td>
                      <td className="px-4 py-3">
                        <span
                          className={`rounded-full px-2 py-0.5 text-xs font-semibold uppercase ${
                            inc.severity === 'critical'
                              ? 'bg-red-100 text-red-700'
                              : inc.severity === 'high'
                              ? 'bg-amber-100 text-amber-800'
                              : 'bg-slate-100 text-slate-700'
                          }`}
                        >
                          {inc.severity}
                        </span>
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-slate-600">
                        {inc.latitude.toFixed(4)}, {inc.longitude.toFixed(4)}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500">
                        {formatTimestamp(inc.created_at)}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <Link
                          to={`/recommendations/${inc.id}`}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-red-600 hover:text-red-700"
                        >
                          Match Hospitals
                          <ArrowRight className="h-3.5 w-3.5" />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
