# TRAUMA-LINK Frontend (React + Vite + Tailwind + Leaflet)

Responsive emergency-response dashboard connected directly to the **TRAUMA-LINK FastAPI v1.1.0** backend.

> **Safety Notice:** PROTOTYPE ONLY — Never delay emergency calls or replace **108 / 112** dispatchers or clinical judgment. Seeded hospitals are labelled **DEMO DATA**, staff updates are labelled **Staff self-reported**, and ML predictions are **strictly advisory** (trained on `SYNTHETIC_SIMULATED` data).

## Prerequisites
- Node.js 18+ and npm
- Running TRAUMA-LINK FastAPI backend (`http://127.0.0.1:8000`)

## Installation & Run
```powershell
cd frontend
npm install
npm run dev
```

Vite development mode uses the local FastAPI server at `http://127.0.0.1:8000` by default. Set `VITE_API_BASE_URL` in a local `.env` file only if your backend runs at a different URL. For the single-project Vercel deployment, the frontend uses the same origin as the FastAPI API; see the root [deployment instructions](../README.md#hosted-prototype-single-vercel-project--supabase).

Build for production:
```powershell
npm run build
npm run preview
```

## Pages & Features
- **Dispatcher Dashboard (`/`)**: Live hospital counts, `Current`/`Stale`/`Expired`/`Unknown` capability breakdown, backend + OSRM + ML advisory status, interactive Leaflet map, and recent incidents.
- **New Incident (`/incidents/new`)**: Validated emergency incident form submitting to `POST /incidents` and `POST /recommend`.
- **Recommendation Results (`/recommendations/:incidentId`)**: Ranked eligible hospitals, honest OSRM road distance vs straight-line fallback, capability freshness & timestamps, advisory-only ML predictions, exclusion reasons, and exact `108/112` refusal alert when no trustworthy match exists. Eligible locations can be opened in Google Maps for directions.
- **Hospital Map (`/map`)**: Interactive Leaflet + OpenStreetMap view with freshness-colored markers, city/freshness filters, and a directory fallback if map tiles fail.
- **Incident status tracking**: Dispatchers/admins can record allowed manual status transitions and review the audit timeline; this does not contact emergency services or hospitals.
- **Hospitals (`/hospitals`) & Details (`/hospitals/:id`)**: Searchable hospital directory and full capability/specialist view from `/hospitals/{id}` and `/freshness/{id}`.
- **Hospital Staff Check-In (`/staff`)**: JWT sign-in (`sessionStorage`), hospital-scoped capability updates via `POST /checkins`, self-reported labelling, and recent audit history.

## Demo Credentials (from backend `seed.py`)
| Username | Password | Role |
|---|---|---|
| `staff_alpha` | `staff123` | `hospital_staff` (`[DEMO] Apex Trauma Center`) |
| `staff_beta` | `staff123` | `hospital_staff` (`[DEMO] City General Hospital`) |
| `admin_demo` | `admin123` | `admin` |
