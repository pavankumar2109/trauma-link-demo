import React from 'react'
import { AlertTriangle, BrainCircuit, Info, ShieldAlert } from 'lucide-react'
import { getFreshnessMeta, getStatusBadge, humanizeLabel } from '../utils/format'

export function FreshnessBadge({ state, className = '' }) {
  const meta = getFreshnessMeta(state)
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${meta.badge} ${className}`}
      title={meta.description}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${meta.dot}`} />
      {meta.label}
    </span>
  )
}

export function StatusBadge({ status, className = '' }) {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-semibold ${getStatusBadge(status)} ${className}`}
    >
      {humanizeLabel(status)}
    </span>
  )
}

export function DemoBadge({ isDemo }) {
  if (!isDemo) {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-sky-200 bg-sky-50 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-sky-800">
        Operational Record
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 rounded border border-purple-200 bg-purple-50 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-purple-800">
      DEMO DATA
    </span>
  )
}

export function SelfReportedBadge({ isSelfReported }) {
  if (isSelfReported) {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
        <Info className="h-3 w-3" />
        Staff self-reported
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 rounded border border-sky-200 bg-sky-50 px-2 py-0.5 text-[11px] font-semibold text-sky-800">
      Audit verified
    </span>
  )
}

export function MLAdvisoryCard({ advisory, compact = false }) {
  if (!advisory) return null

  const unsupported = advisory.ml_mapping_status === 'unsupported'
  const probPct =
    typeof advisory.predicted_probability === 'number'
      ? `${(advisory.predicted_probability * 100).toFixed(1)}%`
      : null
  const thresholdPct =
    typeof advisory.applied_decision_threshold === 'number'
      ? `${(advisory.applied_decision_threshold * 100).toFixed(1)}%`
      : null

  return (
    <div
      className={`rounded-lg border border-slate-200 bg-slate-50 ${
        compact ? 'p-2.5 text-xs' : 'p-3.5 text-xs'
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-semibold text-slate-800">
          <BrainCircuit className="h-3.5 w-3.5 text-slate-600" />
          ML Staleness Advisory
          <span className="rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-medium uppercase text-slate-700">
            Advisory Only
          </span>
        </div>
        {advisory.model_loaded && !advisory.fallback_mode && probPct !== null ? (
          <span className="font-mono text-[11px] font-semibold text-slate-900">
            P(changed) = {probPct}
          </span>
        ) : (
          <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
            {unsupported ? 'Unsupported Capability' : 'Rule-Based Fallback'}
          </span>
        )}
      </div>

      {advisory.model_loaded && !advisory.fallback_mode && probPct !== null ? (
        <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-slate-600">
          <span>
            Predicted class:{' '}
            <strong className="text-slate-800">
              {advisory.predicted_class === 1 ? 'Change likely (1)' : 'Unchanged (0)'}
            </strong>
          </span>
          {thresholdPct && (
            <span>
              Decision threshold: <strong className="font-mono text-slate-800">{thresholdPct}</strong>
            </span>
          )}
        </div>
      ) : (
        <p className="mt-1.5 text-slate-600">
          {advisory.error || 'ML advisory unavailable; deterministic freshness rules are in effect.'}
        </p>
      )}

      <div className="mt-2 flex items-start gap-1.5 border-t border-slate-200 pt-1.5 text-[11px] text-slate-500">
        {advisory.fallback_mode ? (
          <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0 text-amber-600" />
        ) : (
          <ShieldAlert className="mt-0.5 h-3 w-3 shrink-0 text-slate-500" />
        )}
        <span>
          Trained on <strong>SYNTHETIC_SIMULATED</strong> data — not clinically validated. ML
          never independently marks a capability as available.
        </span>
      </div>
    </div>
  )
}
