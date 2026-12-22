# TRAUMA-LINK Backend (Enhanced Prototype v1.1.0)

FastAPI + SQLAlchemy + SQLite backend combining a **deterministic hospital capability freshness engine**, **OSRM road-network routing with transparent fallback**, **strict RBAC**, **rolling 24-hour check-in frequency**, and the existing **advisory-only ML staleness prediction model** (`ml_artifacts/`).

> **Safety Disclaimer:** PROTOTYPE ONLY — NEVER delay emergency calls or replace **108/112** dispatcher or qualified clinical judgment. All seeded hospital records are clearly labelled **DEMO** data, and all training rows in `ml_artifacts/training_dataset.csv` are **SYNTHETIC_SIMULATED**.

---

## Project Structure

```text
trauma link/
├── .env.example                # Environment variables template (secrets, CORS, OSRM)
├── main.py                     # FastAPI entry point, CORS, lifespan startup, /health, /evaluation, /freshness, /auth
├── config.py                   # Env-backed settings, thresholds, incident-capability mappings
├── database.py                 # SQLite WAL + FK engine + idempotent schema_migrations
├── models.py                   # ORM tables (Hospitals, Capabilities, Specialists, StaffCheckIns, Incidents, Recommendations, Users)
├── schemas.py                  # Pydantic v2 validation & honest routing/ML response schemas
├── auth.py                     # JWT + bcrypt auth & role-based access control
├── seed.py                     # Idempotent DEMO data loader
├── requirements.txt
├── routes/
│   ├── hospitals.py            # POST /hospitals (admin), GET /hospitals, GET /hospitals/{id}
│   ├── incidents.py            # POST/GET /incidents, GET /incidents/{id}
│   ├── checkins.py             # POST /checkins (staff/admin), GET /checkins (auth), rolling 24h frequency
│   └── recommendations.py      # POST /recommend
├── services/
│   ├── freshness.py            # Deterministic Current / Stale / Expired / Unknown engine
│   ├── routing.py              # OSRM driving route client + safe fallback (never fakes road distance)
│   ├── matching.py             # Filtering, ranking, exclusion reasons & refusal logic
│   └── predictor.py            # Safe ML wrapper with strict feature validation & no silent clinical aliasing
├── ml_artifacts/               # Original uploaded artifacts (preserved untouched)
└── tests/
    └── test_api.py             # 9 comprehensive test suites covering RBAC, OSRM, ML, concurrency & migrations
```

---

## Setup, Migration & Execution

GitHub Actions runs the backend test suite and frontend production build on pushes and pull requests.

```powershell
# 1. Activate virtual environment
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies (if fresh environment)
pip install -r requirements.txt

# 3. Configure environment variables (TRAUMA_LINK_SECRET_KEY is mandatory)
Copy-Item .env.example .env
# Edit .env and set a strong random TRAUMA_LINK_SECRET_KEY (the server refuses to start
# if it is missing, blank, or still the placeholder value).
# Example generator:
#   python -c "import secrets; print(secrets.token_urlsafe(32))"

# 4. Run safe idempotent migrations + seed DEMO data (preserves existing data)
python seed.py

# 5. Run the test suite
pytest -v

# 6. Start the backend
uvicorn main:app --reload
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### Hosted prototype (Vercel + Render + Supabase)

This deployment is for a **public, prototype-only demonstration using synthetic data**. Do not enter patient information or rely on it for real emergency coordination. Free hosting plans may sleep, pause, or impose usage limits and are not an availability guarantee.

The frontend is a Vercel static site; the FastAPI backend runs on Render and uses Supabase PostgreSQL for persistent storage. The root [`render.yaml`](render.yaml) seeds the synthetic Chennai demo and public location-only entries on backend startup. Production demo accounts use generated passwords from Render environment variables; do not replace them with the documented local demo passwords.

1. Create a Supabase PostgreSQL project and keep its connection string private.
2. Choose the Vercel project name/domain so its production origin is known.
3. Connect the repository to Render as a Blueprint using `render.yaml`. Set `TRAUMA_LINK_DATABASE_URL` to the Supabase connection string and `TRAUMA_LINK_CORS_ORIGINS` to the exact Vercel origin (for example, `https://your-project.vercel.app`). Add any required preview origins explicitly.
4. After the Render API is healthy at `/health`, create the Vercel project with the frontend directory as its root. Set `VITE_API_BASE_URL` to the Render API origin, then deploy. `frontend/vercel.json` sends client-side routes back to the SPA entry point.
5. In Render, retrieve the generated demo-account passwords from the service environment settings and share them only with intended demo users. Never publish them in source control or screenshots.

The Render Blueprint starts the API with seeded data and requires Supabase and the exact CORS origin to be configured before it can serve requests. `TRAUMA_LINK_SECRET_KEY` and the five hosted demo passwords are generated by Render. The database connection string and allowed frontend origin are intentionally left for the owner to supply. Do not use the generated prototype accounts or hosted database for real clinical or patient data.

### Safe Database Migrations
`init_db()` automatically runs `run_migrations()` on startup for SQLite or PostgreSQL, tracking applied versions in `schema_migrations`:
- `001_initial_schema`: creates base tables if missing.
- `002_recommendation_routing_columns`: non-destructively adds `road_distance_km`, `straight_line_distance_km`, and `routing_source` to `recommendations`.
- `003_incident_status_timeline`: adds manual incident status and audit timeline fields/events.

---

## API Endpoints & RBAC

| Method | Endpoint | Access | Notes |
|---|---|---|---|
| `GET` | `/health` | Public | DB status, ML model status, freshness mode |
| `GET` | `/evaluation` | Public | System counts, thresholds, routing config, ML metadata/metrics, supported/unsupported mappings |
| `POST` | `/auth/register` | Public (`viewer` only) / `admin` (privileged) | Blocks unauthenticated privilege escalation (`403`) |
| `POST` | `/auth/token` | Public | OAuth2 password login returning Bearer JWT |
| `GET` | `/auth/me` | Authenticated | Current user profile |
| `POST` | `/hospitals` | `admin` only | Register hospital + optional capabilities/specialists |
| `GET` | `/hospitals` | Public | List hospitals with conservative overall freshness |
| `GET` | `/hospitals/{id}` | Public | Full hospital detail with `self-reported` labels |
| `GET` | `/freshness/{hospital_id}` | Public | Per-capability freshness + advisory ML prediction |
| `POST` | `/checkins` | `hospital_staff` / `admin` | Records updater, source, timestamp, rolling 24h frequency; staff cannot spoof `verified_audit` |
| `GET` | `/checkins` | `hospital_staff` / `dispatcher` / `admin` | Audit history (staff scoped to their assigned hospital) |
| `POST` | `/incidents` | Optional auth | Create trauma incident & resolve required capabilities |
| `GET` | `/incidents`, `/{id}` | `dispatcher` / `admin` | Retrieve incidents |
| `PATCH` | `/incidents/{id}/status` | `dispatcher` / `admin` | Record an allowed manual status transition |
| `GET` | `/incidents/{id}/timeline` | `dispatcher` / `admin` | Read the status audit timeline |
| `POST` | `/recommend` | Public | OSRM-backed ranking of eligible hospitals or safe refusal with `108/112` guidance |

### Capability-to-ML Feature Mapping Policy
- **Directly mapped:** `ct_scan` → `CT_Scanner`, `icu`/`icu_bed` → `ICU_Bed`, `trauma_bay`/`emergency_dept` → `Emergency_Dept`, `blood_bank` → `Blood_Bank`, `neurosurgery` → `Neurosurgeon`, `orthopedics` → `Orthopaedic_Specialist`.
- **Explicitly unsupported (no silent aliasing):** `operating_theater`, `cath_lab`, `burn_unit`, `emergency_ventilator`, and unknown custom types return `ml_mapping_status: "unsupported"` with `fallback_mode: true` and `predicted_probability: null`. Deterministic freshness rules remain authoritative.

### Demo Accounts

The following accounts are created by [`seed.py`](seed.py) for the original MetroDemo dataset:

| Username | Password | Role | Hospital |
|---|---|---|---|
| `admin_demo` | `admin123` | `admin` | All |
| `staff_alpha` | `staff123` | `hospital_staff` | `[DEMO] Apex Trauma Center` |
| `staff_beta` | `staff123` | `hospital_staff` | `[DEMO] City General Hospital` |
| `dispatcher_demo` | `dispatch123` | `dispatcher` | Read/Dispatch |

Running [`demo_seed.py`](demo_seed.py) instead creates the separate Chennai/Synthetic Demo account set:

| Username | Password | Role | Hospital |
|---|---|---|---|
| `demo_admin` | `admin123` | `admin` | All |
| `demo_dispatcher` | `dispatch123` | `dispatcher` | Read/Dispatch |
| `demo_staff_central` | `staff123` | `hospital_staff` | `[SYNTHETIC DEMO] Chennai Central Trauma Center` |
| `demo_staff_marina` | `staff123` | `hospital_staff` | `[SYNTHETIC DEMO] Marina Emergency Hospital` |
| `demo_viewer` | `viewer123` | `viewer` | None |

For Chennai public-directory locations, run `python -c "from tn_hospitals_seed import seed_tamil_nadu_hospitals; seed_tamil_nadu_hospitals('Chennai')"` after configuring the environment. These directory records are approximate location data only; capability statuses remain `Unknown` until authorized staff report them. They are not verified live availability.

### Incident Status Tracking

Dispatchers and admins can update an incident through `open` → `contacted` → `en_route` → `arrived` → `closed`, with cancellation permitted before arrival. Each change is recorded in an audit timeline. These are manual prototype status updates; they do not contact emergency services or confirm hospital dispatch.
