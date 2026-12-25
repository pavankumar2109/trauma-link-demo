import React, { useCallback, useEffect, useRef, useState } from 'react'
import {
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Loader2,
  Lock,
  LogIn,
  ShieldAlert,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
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

const CAPABILITY_OPTIONS = [
  'trauma_bay',
  'ct_scan',
  'icu',
  'blood_bank',
  'operating_theater',
  'neurosurgery',
  'orthopedics',
  'burn_unit',
  'cath_lab',
  'emergency_ventilator',
]

const STATUS_OPTIONS = ['available', 'limited', 'unavailable', 'unknown']

export default function StaffDashboardPage() {
  const { user, isAuthenticated, isStaff, isAdmin, login } = useAuth()

  // Login form
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [loginLoading, setLoginLoading] = useState(false)
  const [loginError, setLoginError] = useState('')

  // Staff workspace
  const [hospitals, setHospitals] = useState([])
  const [selectedHospitalId, setSelectedHospitalId] = useState(null)
  const [hospitalDetail, setHospitalDetail] = useState(null)
  const [checkins, setCheckins] = useState([])
  const [loadingData, setLoadingData] = useState(false)
  const [dataError, setDataError] = useState('')

  // Check-in form
  const [capType, setCapType] = useState('trauma_bay')
  const [reportedStatus, setReportedStatus] = useState('available')
  const [notes, setNotes] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const submitLockRef = useRef(false)
  const [submitError, setSubmitError] = useState('')
  const [lastResult, setLastResult] = useState(null)

  const handleLogin = async (e) => {
    e.preventDefault()
    setLoginError('')
    if (!username.trim() || !password) {
      setLoginError('Enter both username and password.')
      return
    }
    setLoginLoading(true)
    try {
      await login(username.trim(), password)
      setPassword('')
    } catch (err) {
      setLoginError(extractErrorMessage(err, 'Invalid credentials.'))
    } finally {
      setLoginLoading(false)
    }
  }

  const loadWorkspace = useCallback(async () => {
    if (!isAuthenticated || !isStaff) return
    setLoadingData(true)
    setDataError('')
    try {
      const hList = await traumaApi.listHospitals()
      setHospitals(hList)
      const targetId =
        user.role === 'hospital_staff' && user.hospital_id
          ? user.hospital_id
          : selectedHospitalId || hList[0]?.id || null
      setSelectedHospitalId(targetId)

      if (targetId) {
        const [detail, logs] = await Promise.all([
          traumaApi.getHospital(targetId),
          traumaApi.listCheckIns(targetId),
        ])
        setHospitalDetail(detail)
        setCheckins(logs)
      }
    } catch (err) {
      setDataError(extractErrorMessage(err, 'Failed to load staff workspace.'))
    } finally {
      setLoadingData(false)
    }
  }, [isAuthenticated, isStaff, user, selectedHospitalId])

  useEffect(() => {
    loadWorkspace()
  }, [loadWorkspace])

  const handleCheckInSubmit = async (e) => {
    e.preventDefault()
    if (!selectedHospitalId || submitLockRef.current) return
    submitLockRef.current = true
    setSubmitError('')
    setLastResult(null)
    setSubmitting(true)
    try {
      const result = await traumaApi.submitCheckIn({
        hospital_id: Number(selectedHospitalId),
        capability_type: capType,
        reported_status: reportedStatus,
        source: 'staff_self_reported',
        notes: notes.trim() || undefined,
      })
      setLastResult(result)
      setNotes('')
      const [detail, logs] = await Promise.all([
        traumaApi.getHospital(selectedHospitalId),
        traumaApi.listCheckIns(selectedHospitalId),
      ])
      setHospitalDetail(detail)
      setCheckins(logs)
    } catch (err) {
      setSubmitError(extractErrorMessage(err, 'Failed to submit capability check-in.'))
    } finally {
      submitLockRef.current = false
      setSubmitting(false)
    }
  }

  // Unauthenticated view
  if (!isAuthenticated) {
    return (
      <div className="mx-auto max-w-md space-y-6 pt-4">
        <div className="text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-[#0b1220] text-white shadow-sm">
            <Lock className="h-6 w-6" />
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight text-slate-900">
            Hospital Staff Sign In
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Authorized staff can report capability updates for their assigned hospital only.
          </p>
        </div>

        {loginError && <ErrorAlert title="Sign-in failed" message={loginError} />}

        <form
          onSubmit={handleLogin}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-xs"
        >
          <div>
            <label htmlFor="username" className="block text-sm font-semibold text-slate-800">
              Username
            </label>
            <input
              id="username"
              type="text"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
              placeholder="e.g., staff_alpha"
            />
          </div>
          <div>
            <label htmlFor="password" className="block text-sm font-semibold text-slate-800">
              Password
            </label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
              placeholder="Enter your password"
            />
          </div>
          <button
            type="submit"
            disabled={loginLoading}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-[#0b1220] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-60"
          >
            {loginLoading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Signing in...
              </>
            ) : (
              <>
                <LogIn className="h-4 w-4" />
                Sign In
              </>
            )}
          </button>
        </form>

        <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
          <div className="font-semibold text-slate-800">Prototype Demo Accounts</div>
          <p className="mt-1">
            Use the demo accounts created by <code>demo_seed.py</code> (
            <code>demo_staff_central</code>, <code>demo_staff_marina</code>, or{' '}
            <code>demo_admin</code>). Tokens are stored in <code>sessionStorage</code> and cleared
            on sign-out or expiry.
          </p>
        </div>
      </div>
    )
  }

  // Signed in with non-staff role (e.g. viewer / dispatcher)
  if (!isStaff) {
    return (
      <div className="mx-auto max-w-lg rounded-xl border border-amber-200 bg-amber-50 p-6 text-amber-900">
        <div className="flex items-start gap-3">
          <ShieldAlert className="mt-0.5 h-6 w-6 shrink-0 text-amber-700" />
          <div>
            <h1 className="text-lg font-bold">Hospital Staff Access Required</h1>
            <p className="mt-1 text-sm">
              You are signed in as <strong>{user.username}</strong> with role{' '}
              <strong className="uppercase">{user.role}</strong>. Only{' '}
              <code>hospital_staff</code> or <code>admin</code> accounts can submit capability
              check-ins.
            </p>
          </div>
        </div>
      </div>
    )
  }

  if (loadingData && !hospitalDetail) return <LoadingState message="Loading assigned hospital..." />
  if (dataError) return <ErrorAlert message={dataError} onRetry={loadWorkspace} />

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Hospital Staff Check-In Dashboard
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Signed in as <strong>{user.full_name}</strong> ({user.role.replace('_', ' ')}). All
            updates submitted here are explicitly labelled <strong>staff self-reported</strong>.
          </p>
        </div>
        {isAdmin && hospitals.length > 1 && (
          <select
            value={selectedHospitalId || ''}
            onChange={(e) => setSelectedHospitalId(Number(e.target.value))}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800"
          >
            {hospitals.map((h) => (
              <option key={h.id} value={h.id}>
                {h.name}
              </option>
            ))}
          </select>
        )}
      </div>

      {/* Assigned Hospital Header */}
      {hospitalDetail && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-bold text-slate-900">{hospitalDetail.name}</h2>
              <DemoBadge isDemo={hospitalDetail.is_demo} />
              <FreshnessBadge state={hospitalDetail.overall_freshness} />
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              {hospitalDetail.address}, {hospitalDetail.city} • Code: {hospitalDetail.code}
            </p>
          </div>
          <SelfReportedBadge isSelfReported />
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-5">
        {/* Check-In Form */}
        <div className="lg:col-span-2">
          <form
            onSubmit={handleCheckInSubmit}
            className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
          >
            <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
              <ClipboardCheck className="h-4 w-4 text-red-600" />
              Submit Capability Update
            </h3>

            {submitError && <ErrorAlert title="Update failed" message={submitError} />}

            <div>
              <label htmlFor="capType" className="block text-xs font-semibold text-slate-700">
                Capability Type
              </label>
              <select
                id="capType"
                value={capType}
                onChange={(e) => setCapType(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
              >
                {CAPABILITY_OPTIONS.map((c) => (
                  <option key={c} value={c}>
                    {humanizeLabel(c)}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="repStatus" className="block text-xs font-semibold text-slate-700">
                Current Status
              </label>
              <select
                id="repStatus"
                value={reportedStatus}
                onChange={(e) => setReportedStatus(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
              >
                {STATUS_OPTIONS.map((st) => (
                  <option key={st} value={st}>
                    {humanizeLabel(st)}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="checkinNotes" className="block text-xs font-semibold text-slate-700">
                Notes (optional)
              </label>
              <textarea
                id="checkinNotes"
                rows={3}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="e.g., 2 trauma bays open, team on-site"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-red-500 focus:outline-hidden focus:ring-2 focus:ring-red-200"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-red-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-red-700 disabled:opacity-60"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Saving Check-In...
                </>
              ) : (
                'Submit Self-Reported Update'
              )}
            </button>

            {lastResult && (
              <div className="space-y-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
                <div className="flex items-center gap-1.5 font-semibold">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  Check-in saved ({lastResult.data_label})
                </div>
                <p>
                  {humanizeLabel(lastResult.capability_type)}:{' '}
                  <strong>{humanizeLabel(lastResult.previous_status || 'none')}</strong> →{' '}
                  <strong>{humanizeLabel(lastResult.reported_status)}</strong>
                </p>
                <MLAdvisoryCard advisory={lastResult.ml_staleness_advisory} compact />
              </div>
            )}
          </form>
        </div>

        {/* Assigned Hospital Capabilities */}
        <div className="space-y-4 lg:col-span-3">
          <h3 className="text-base font-semibold text-slate-900">
            Assigned Hospital Capabilities
          </h3>
          {hospitalDetail && (
            <div className="grid gap-3 sm:grid-cols-2">
              {hospitalDetail.capabilities.map((cap) => (
                <div
                  key={cap.id}
                  className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-bold text-slate-900">
                      {humanizeLabel(cap.capability_type)}
                    </span>
                    <StatusBadge status={cap.status} />
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">
                    <FreshnessBadge state={cap.freshness_state} />
                    <SelfReportedBadge isSelfReported={cap.is_self_reported} />
                  </div>
                  <div className="mt-2.5 space-y-1 text-xs text-slate-600">
                    <p>
                      Previous: <strong>{humanizeLabel(cap.previous_status || 'none')}</strong> •
                      24h check-ins: <strong>{cap.historical_checkin_frequency}</strong>
                    </p>
                    <p className="flex items-center gap-1 text-[11px] text-slate-500">
                      <Clock className="h-3 w-3" />
                      {formatAgeMinutes(cap.age_minutes)} ({formatTimestamp(cap.last_updated_at)})
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Recent Audit History */}
          <div className="pt-2">
            <h3 className="mb-2 text-base font-semibold text-slate-900">
              Recent Staff Check-Ins ({checkins.length})
            </h3>
            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50 text-left font-semibold uppercase tracking-wide text-slate-600">
                    <tr>
                      <th className="px-3 py-2.5">Capability</th>
                      <th className="px-3 py-2.5">Change</th>
                      <th className="px-3 py-2.5">Updater</th>
                      <th className="px-3 py-2.5">Label</th>
                      <th className="px-3 py-2.5">Time</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {checkins.slice(0, 10).map((c) => (
                      <tr key={c.id}>
                        <td className="px-3 py-2.5 font-medium text-slate-900">
                          {humanizeLabel(c.capability_type)}
                        </td>
                        <td className="px-3 py-2.5 text-slate-700">
                          {humanizeLabel(c.previous_status || 'none')} →{' '}
                          <strong>{humanizeLabel(c.reported_status)}</strong>
                        </td>
                        <td className="px-3 py-2.5 text-slate-600">{c.reported_by_name}</td>
                        <td className="px-3 py-2.5">
                          <SelfReportedBadge isSelfReported={c.is_self_reported} />
                        </td>
                        <td className="px-3 py-2.5 text-slate-500">
                          {formatTimestamp(c.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
