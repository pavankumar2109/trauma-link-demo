import React, { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowLeft,
  Clock,
  MapPin,
  Phone,
  RefreshCw,
  Stethoscope,
} from 'lucide-react'
import { extractErrorMessage, traumaApi } from '../services/api'
import { formatAgeMinutes, formatTimestamp, humanizeLabel } from '../utils/format'
import {
  DemoBadge,
  FreshnessBadge,
  MLAdvisoryCard,
  SelfReportedBadge,
  StatusBadge,
} from '../components/Badges'
import { ErrorAlert, LoadingState } from '../components/States'

export default function HospitalDetailsPage() {
  const { hospitalId } = useParams()
  const [hospital, setHospital] = useState(null)
  const [freshness, setFreshness] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [hData, fData] = await Promise.all([
        traumaApi.getHospital(hospitalId),
        traumaApi.getFreshness(hospitalId),
      ])
      setHospital(hData)
      setFreshness(fData)
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load hospital details.'))
    } finally {
      setLoading(false)
    }
  }, [hospitalId])

  useEffect(() => {
    load()
  }, [load])

  if (loading) return <LoadingState message="Loading hospital capability details..." />
  if (error) return <ErrorAlert message={error} onRetry={load} />
  if (!hospital) return null

  const advisoryByCap = new Map(
    (freshness?.capabilities || []).map((c) => [c.capability_type, c])
  )

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <Link
            to="/hospitals"
            className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 hover:text-slate-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Hospitals
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">{hospital.name}</h1>
            <DemoBadge isDemo={hospital.is_demo} />
            <FreshnessBadge state={hospital.overall_freshness} />
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
            <span className="font-mono">{hospital.code}</span>
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3.5 w-3.5 text-slate-400" />
              {hospital.address}, {hospital.city}
              {hospital.state ? `, ${hospital.state}` : ''} ({hospital.latitude.toFixed(4)},{' '}
              {hospital.longitude.toFixed(4)})
            </span>
            {hospital.phone && (
              <span className="inline-flex items-center gap-1">
                <Phone className="h-3.5 w-3.5 text-slate-400" />
                <a
                  href={`tel:${hospital.phone.replace(/\s+/g, '')}`}
                  className="font-medium text-red-700 underline hover:text-red-800"
                >
                  {hospital.phone}
                </a>
              </span>
            )}
          </div>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {/* Warning if overall freshness is not Current */}
      {hospital.overall_freshness !== 'Current' && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          <div>
            <strong>Caution — Incomplete or outdated data:</strong> Overall freshness is{' '}
            <strong>{hospital.overall_freshness}</strong>. Missing, stale, expired, or unknown
            capabilities are never counted as confirmed availability.
          </div>
        </div>
      )}

      {/* Capabilities Grid */}
      <div className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          Capabilities & Deterministic Freshness ({hospital.capabilities.length})
        </h2>
        <div className="grid gap-4 md:grid-cols-2">
          {hospital.capabilities.map((cap) => {
            const freshDetail = advisoryByCap.get(cap.capability_type)
            return (
              <div
                key={cap.id}
                className="flex flex-col justify-between space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
              >
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-bold text-slate-900">
                      {humanizeLabel(cap.capability_type)}
                    </h3>
                    <StatusBadge status={cap.status} />
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <FreshnessBadge state={cap.freshness_state} />
                    <SelfReportedBadge isSelfReported={cap.is_self_reported} />
                    <span
                      className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                        cap.confirmed_available
                          ? 'bg-emerald-100 text-emerald-800'
                          : 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {cap.confirmed_available ? 'Confirmed available' : 'Not confirmed'}
                    </span>
                  </div>

                  <div className="space-y-1 text-xs text-slate-600">
                    <p className="flex items-center gap-1.5">
                      <Clock className="h-3.5 w-3.5 text-slate-400" />
                      Last updated: <strong>{formatTimestamp(cap.last_updated_at)}</strong> (
                      {formatAgeMinutes(cap.age_minutes)})
                    </p>
                    <p>
                      Previous status: <strong>{humanizeLabel(cap.previous_status || 'none')}</strong>{' '}
                      • Changes recorded: <strong>{cap.previous_status_changes}</strong> • 24h
                      check-ins: <strong>{cap.historical_checkin_frequency}</strong>
                    </p>
                    {cap.notes && (
                      <p className="rounded bg-slate-50 px-2.5 py-1.5 text-[11px] text-slate-600">
                        Note: {cap.notes}
                      </p>
                    )}
                  </div>
                </div>

                {freshDetail?.ml_staleness_advisory && (
                  <MLAdvisoryCard advisory={freshDetail.ml_staleness_advisory} />
                )}
              </div>
            )
          })}
        </div>
      </div>

      {/* Specialists */}
      <div className="space-y-3">
        <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
          <Stethoscope className="h-4 w-4 text-slate-600" />
          Reported Specialists ({hospital.specialists.length})
        </h2>
        {hospital.specialists.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-500">
            No specialists currently recorded for this hospital.
          </div>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {hospital.specialists.map((spec) => (
              <div
                key={spec.id}
                className="flex items-start justify-between rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
              >
                <div>
                  <div className="text-sm font-semibold text-slate-900">{spec.name}</div>
                  <div className="text-xs text-slate-600">{humanizeLabel(spec.specialty)}</div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    <SelfReportedBadge isSelfReported={spec.is_self_reported} />
                    <span className="text-[11px] text-slate-500">
                      Updated {formatTimestamp(spec.last_updated_at)}
                    </span>
                  </div>
                </div>
                <StatusBadge status={spec.on_call_status} />
              </div>
            ))}
          </div>
        )}
      </div>

      <p className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
        {hospital.data_source_note}. {hospital.disclaimer}
      </p>
    </div>
  )
}
