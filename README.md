# TRAUMA-LINK (v1.1.0)

**Safety-first trauma hospital capability freshness & road-network routing prototype** built with **FastAPI**, **SQLAlchemy**, **React 19 + Vite + Tailwind CSS + Leaflet**, **OSRM**, and an **advisory-only ML staleness model**.

* **Live Demo:** [https://trauma-link-demo.vercel.app](https://trauma-link-demo.vercel.app)

> **Safety Disclaimer:** PROTOTYPE ONLY — NEVER delay emergency calls or replace **108/112** dispatcher or qualified clinical judgment. All seeded demo records are clearly labelled **DEMO** data, public-directory hospital locations are intentionally marked **Unknown** (`public_directory_unverified`) until authorized staff check in, and all training rows in `ml_artifacts/training_dataset.csv` are **SYNTHETIC_SIMULATED**.

---

## Key Features

* **Deterministic Freshness Engine (`Current` / `Stale` / `Expired` / `Unknown`):** Evaluates every capability against capability-specific expiry thresholds. Missing, `Stale`, `Expired`, `Unknown`, or non-`available` capabilities are **strictly excluded**.
* **Honest Refusal:** If no hospital qualifies for an incident's required capabilities, TRAUMA-LINK refuses to guess and instructs the user to call **108 / 112** immediately.
* **Range & Count Controls:** Filter recommendations by `max_distance_km` and cap results with `max_results` (also exposed in the New Incident UI), plus proximity/radius filtering (`near_lat`, `near_lon`, `radius_km`) and pagination on `GET /hospitals`.
* **OSRM Matrix Routing + Honest Fallback:** Uses single-request **OSRM `/table/v1/driving/`** matrix routing (with concurrent `/route` fallback) and never mislabels straight-line Haversine distance as actual road distance.
* **Batched Advisory ML Model:** Runs a Gradient Boosting Classifier (`freshness_model.joblib`) via vectorized batch inference (`predict_for_capabilities_batch`) to warn about potential staleness without ever overriding deterministic availability rules.
* **RBAC, Check-In Audits & Rate Limiting:** JWT + bcrypt authentication (`admin`, `hospital_staff`, `dispatcher`, `viewer`), hospital-scoped check-ins with rolling 24h frequency, incident status timelines, and per-IP rate limiting on `POST /incidents`.

---

## Project Structure

```text
Trauma-Link/
├── .env.example                # Environment variables template (secrets, CORS, OSRM, rate limits)
├── main.py                     # FastAPI app, CORS, lifespan startup, /health, /evaluation, /freshness, /auth
├── config.py                   # Env-backed settings, freshness thresholds, mappings, rate-limit config
├── database.py                 # SQLite WAL / PostgreSQL engine + idempotent schema_migrations
├── models.py                   # ORM tables (Hospital, Capability, Specialist, StaffCheckIn, Incident, IncidentStatusEvent, Recommendation, User)
├── schemas.py                  # Pydantic v2 schemas, normalization, range/count & ML contracts
├── auth.py                     # JWT + bcrypt auth & role-based access control
├── demo_seed.py                # Idempotent Chennai synthetic demo seed (10 scenarios + demo users)
├── tn_hospitals_seed.py        # Public Tamil Nadu hospital directory (status='unknown', unverified)
├── india_hospitals_seed.py     # Public pan-India apex trauma hospital directory (status='unknown')
├── seed.py                     # Original MetroDemo seed script
├── pyproject.toml              # Vercel runtime dependencies + frontend build hook
├── vercel.json                 # Vercel Python function config (includes ml_artifacts/**)
├── render.yaml                 # Render Blueprint deployment config
├── requirements.txt            # Backend Python dependencies
├── routes/
│   ├── hospitals.py            # POST /hospitals (admin), GET /hospitals (paginated + radius filter), GET /hospitals/{id}
│   ├── incidents.py            # POST /incidents (rate-limited), GET /incidents, PATCH /incidents/{id}/status, GET /timeline
│   ├── checkins.py             # POST /checkins (staff/admin), GET /checkins, rolling 24h frequency
│   └── recommendations.py      # POST /recommend
├── services/
│   ├── freshness.py            # Deterministic Current / Stale / Expired / Unknown engine
│   ├── routing.py              # OSRM /table + /route client with transparent straight-line fallback
│   ├── matching.py             # Range pre-filtering, batch ML, OSRM ranking & honest refusal
│   └── predictor.py            # Batched ML wrapper with strict feature validation & no silent aliasing
├── frontend/                   # React 19 + Vite + Tailwind CSS + Leaflet SPA (code-split routes)
├── ml_artifacts/               # Serialized model, feature definitions, metadata & training dataset
└── tests/
    ├── test_api.py             # API, RBAC, OSRM, ML batching, rate-limit & migration tests
    └── test_seeds.py           # Idempotency & safety-invariant tests for all seed scripts
```

---

## Local Setup & Run

GitHub Actions (`.github/workflows/ci.yml`) runs the backend test suite and frontend production build on every push and pull request.

### 1. Backend Setup

```powershell
# Activate virtual environment (or create one with python -m venv .venv)
.\.venv\Scripts\Activate.ps1

# Install Python dependencies
pip install -r requirements.txt

# Configure environment variables (TRAUMA_LINK_SECRET_KEY is mandatory)
Copy-Item .env.example .env
# Edit .env and set a strong random TRAUMA_LINK_SECRET_KEY, e.g.:
#   python -c "import secrets; print(secrets.token_urlsafe(32))"

# Seed Chennai synthetic demo data + public Tamil Nadu hospital locations (idempotent)
python demo_seed.py
python -c "from tn_hospitals_seed import seed_tamil_nadu_hospitals; seed_tamil_nadu_hospitals('Chennai')"

# Run the backend test suite (31 tests)
pytest -q

# Start the FastAPI server
uvicorn main:app --reload
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### 2. Frontend Setup

```powershell
cd frontend
npm ci

# Run Vite dev server (connects to http://127.0.0.1:8000)
npm run dev

# Or build production bundle into frontend/dist (served automatically by main.py)
npm run build
```

---

## Hosting (Vercel / Render)

This hosted deployment is for **prototype demonstration using synthetic/public-directory data**. Do not enter real patient information or rely on it for live clinical dispatch.

* **Vercel (Single-Origin SPA + FastAPI):**
  * `pyproject.toml` installs the backend Python dependencies and builds `frontend/dist` (`main.py` serves both the API and the built SPA).
  * Set `TRAUMA_LINK_SECRET_KEY` in Vercel Environment Variables.
  * For persistent storage, set `TRAUMA_LINK_DATABASE_URL` to a managed PostgreSQL database (e.g., Supabase). If `TRAUMA_LINK_DATABASE_URL` is omitted on Vercel, `config.py` falls back to ephemeral `/tmp/trauma_link.db` and `main.py` auto-seeds the Chennai demo + public directory records on cold start.
* **Render (`render.yaml`):**
  * Runs `demo_seed.py` and `tn_hospitals_seed.py` at startup and connects to your configured PostgreSQL `TRAUMA_LINK_DATABASE_URL`.

### Safe Database Migrations
`init_db()` runs `run_migrations()` idempotently on startup for both SQLite and PostgreSQL, tracking versions in `schema_migrations`:
- `001_initial_schema`: creates base tables if missing.
- `002_recommendation_routing_columns`: non-destructively adds `road_distance_km`, `straight_line_distance_km`, and `routing_source` to `recommendations`.
- `003_incident_status_timeline`: adds incident status and audit timeline table/columns (dialect-aware `SERIAL` on Postgres, `INTEGER PRIMARY KEY` on SQLite).

---

## API Endpoints & RBAC

| Method | Endpoint | Access | Notes |
|---|---|---|---|
| `GET` | `/health` | Public | DB status, ML model status, freshness mode |
| `GET` | `/evaluation` | Public | System counts, thresholds, routing config, ML metadata/metrics |
| `POST` | `/auth/register` | Public (`viewer` only) / `admin` (privileged) | Blocks unauthenticated privilege escalation (`403`) |
| `POST` | `/auth/token` | Public | OAuth2 password login returning Bearer JWT |
| `GET` | `/auth/me` | Authenticated | Current user profile |
| `POST` | `/hospitals` | `admin` only | Register hospital + optional capabilities/specialists |
| `GET` | `/hospitals` | Public | List hospitals with `city`, `near_lat`/`near_lon`/`radius_km`, `limit`, `offset` |
| `GET` | `/hospitals/{id}` | Public | Full hospital detail with `self-reported` labels |
| `GET` | `/freshness/{hospital_id}` | Public | Per-capability freshness + batched advisory ML prediction |
| `POST` | `/checkins` | `hospital_staff` / `admin` | Records updater, source, timestamp, rolling 24h frequency |
| `GET` | `/checkins` | `hospital_staff` / `dispatcher` / `admin` | Audit history (staff scoped to their assigned hospital) |
| `POST` | `/incidents` | Optional auth | Create trauma incident (per-IP sliding-window rate limited) |
| `GET` | `/incidents`, `/{id}` | `dispatcher` / `admin` | Retrieve incidents |
| `PATCH` | `/incidents/{id}/status` | `dispatcher` / `admin` | Record an allowed manual status transition |
| `GET` | `/incidents/{id}/timeline` | `dispatcher` / `admin` | Read the status audit timeline |
| `POST` | `/recommend` | Public | OSRM-backed ranking (`max_distance_km`, `max_results`) or safe `108/112` refusal |

### Demo Accounts (`demo_seed.py`)

| Username | Password | Role | Hospital |
|---|---|---|---|
| `demo_admin` | `admin123` | `admin` | All |
| `demo_dispatcher` | `dispatch123` | `dispatcher` | Read/Dispatch |
| `demo_staff_central` | `staff123` | `hospital_staff` | `[SYNTHETIC DEMO] Chennai Central Trauma Center` |
| `demo_staff_marina` | `staff123` | `hospital_staff` | `[SYNTHETIC DEMO] Marina Emergency Hospital` |
| `demo_viewer` | `viewer123` | `viewer` | None |

*(Note: Running the legacy [`seed.py`](seed.py) instead creates `admin_demo`, `staff_alpha`, `staff_beta`, and `dispatcher_demo` for the MetroDemo dataset.)*
