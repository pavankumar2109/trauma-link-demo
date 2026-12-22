import React, { useEffect, useRef } from 'react'
import L from 'leaflet'
import { getFreshnessMeta } from '../utils/format'

const DEFAULT_CENTER = [13.0827, 80.2707]

function createPinIcon(label, color) {
  return L.divIcon({
    className: '',
    html: `<div class="tl-marker-pin" style="background:${color};">${label}</div>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
    popupAnchor: [0, -14],
  })
}

/**
 * Interactive Leaflet + OpenStreetMap view.
 * Clearly distinguishes OSRM road estimates from straight-line fallback lines
 * and never fabricates routing paths.
 */
export default function HospitalMap({
  hospitals = [],
  incidentLocation = null,
  recommendations = [],
  heightClass = 'h-[420px]',
  onSelectHospital,
}) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const layerGroupRef = useRef(null)

  const skippedCount = hospitals.filter(
    (h) => typeof h.latitude !== 'number' || typeof h.longitude !== 'number'
  ).length

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return

    const map = L.map(containerRef.current, {
      center: DEFAULT_CENTER,
      zoom: 12,
      scrollWheelZoom: true,
    })

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map)

    layerGroupRef.current = L.layerGroup().addTo(map)
    mapRef.current = map

    return () => {
      map.remove()
      mapRef.current = null
      layerGroupRef.current = null
    }
  }, [])

  useEffect(() => {
    const map = mapRef.current
    const group = layerGroupRef.current
    if (!map || !group) return

    group.clearLayers()
    const bounds = []
    const recByHospitalId = new Map(recommendations.map((r) => [r.hospital_id, r]))

    hospitals.forEach((h) => {
      if (typeof h.latitude !== 'number' || typeof h.longitude !== 'number') return
      const rec = recByHospitalId.get(h.id)
      const meta = getFreshnessMeta(h.overall_freshness)
      const pinColor = rec ? '#059669' : meta.hex
      const pinLabel = rec ? `#${rec.rank}` : 'H'

      const marker = L.marker([h.latitude, h.longitude], {
        icon: createPinIcon(pinLabel, pinColor),
      }).addTo(group)

      const routeLine = rec
        ? rec.routing_source === 'osrm' && rec.road_distance_km !== null
          ? `<div style="margin-top:4px;font-size:12px;color:#065f46;"><strong>OSRM road:</strong> ${rec.road_distance_km.toFixed(2)} km (~${rec.estimated_travel_minutes} min)</div>`
          : `<div style="margin-top:4px;font-size:12px;color:#92400e;"><strong>Straight-line fallback:</strong> ${rec.straight_line_distance_km.toFixed(2)} km (~${rec.estimated_travel_minutes} min est. — road distance unavailable)</div>`
        : ''

      const demoTag = h.is_demo
        ? `<span style="display:inline-block;padding:1px 6px;border-radius:4px;background:#f3e8ff;color:#6b21a8;font-size:10px;font-weight:700;">DEMO DATA</span>`
        : ''

      marker.bindPopup(
        `<div style="min-width:210px;line-height:1.4;">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:4px;">
            <strong style="font-size:13px;color:#0f172a;">${h.name}</strong>
            ${demoTag}
          </div>
          <div style="font-size:12px;color:#475569;">${h.address}, ${h.city}</div>
          <div style="margin-top:5px;font-size:12px;">Freshness: <strong style="color:${meta.hex};">${h.overall_freshness}</strong></div>
          <div style="font-size:11px;color:#64748b;">Coords: ${h.latitude.toFixed(4)}, ${h.longitude.toFixed(4)}</div>
          ${routeLine}
          ${
            onSelectHospital
              ? `<button id="tl-popup-btn-${h.id}" style="margin-top:8px;width:100%;padding:5px 8px;border:0;border-radius:6px;background:#0b1220;color:#fff;font-size:12px;font-weight:600;cursor:pointer;">View Hospital Details</button>`
              : ''
          }
        </div>`
      )

      if (onSelectHospital) {
        marker.on('popupopen', () => {
          const btn = document.getElementById(`tl-popup-btn-${h.id}`)
          if (btn) btn.onclick = () => onSelectHospital(h.id)
        })
      }

      bounds.push([h.latitude, h.longitude])

      // Visual connector ONLY for recommended hospitals: solid ONLY for OSRM, dashed for straight-line fallback.
      // Note: backend returns summary distance/duration without road polyline geometry, so dashed line clearly notes approximation.
      if (incidentLocation && rec) {
        L.polyline(
          [
            [incidentLocation.latitude, incidentLocation.longitude],
            [h.latitude, h.longitude],
          ],
          {
            color: rec.routing_source === 'osrm' ? '#059669' : '#f59e0b',
            weight: 3,
            dashArray: '6 8',
            opacity: 0.85,
          }
        ).addTo(group)
      }
    })

    if (
      incidentLocation &&
      typeof incidentLocation.latitude === 'number' &&
      typeof incidentLocation.longitude === 'number'
    ) {
      const incMarker = L.marker([incidentLocation.latitude, incidentLocation.longitude], {
        icon: createPinIcon('!', '#dc2626'),
      }).addTo(group)
      incMarker.bindPopup(
        `<div style="min-width:170px;">
          <strong style="color:#b91c1c;">Incident Location</strong>
          <div style="font-size:12px;color:#475569;margin-top:2px;">${
            incidentLocation.label || `${incidentLocation.latitude.toFixed(4)}, ${incidentLocation.longitude.toFixed(4)}`
          }</div>
        </div>`
      )
      bounds.push([incidentLocation.latitude, incidentLocation.longitude])
    }

    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [40, 40], maxZoom: 14 })
    }
  }, [hospitals, incidentLocation, recommendations, onSelectHospital])

  return (
    <div className="min-w-0 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
      <div ref={containerRef} className={`w-full ${heightClass}`} />
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-slate-50 px-4 py-2 text-xs text-slate-600">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Current
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Stale
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-red-600" /> Expired / Incident
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-slate-500" /> Unknown
          </span>
        </div>
        <span className="text-[11px] text-slate-500">
          {skippedCount > 0 ? `${skippedCount} hospital(s) hidden (missing coordinates). ` : ''}
          Dashed line shows origin-to-hospital vector (route geometry not returned by backend API).
        </span>
      </div>
    </div>
  )
}
