# TRAUMA-LINK — Proof of Concept (PoC)

**Safety-first trauma hospital capability freshness & road-network routing prototype** for post-crash emergency coordination in Chennai & Tamil Nadu.

> **Safety Disclaimer:** PROTOTYPE ONLY — NEVER delay emergency calls or replace **108/112** dispatcher or qualified clinical judgment. All seeded demo records are clearly labelled **DEMO** data, public-directory hospital locations are intentionally marked **Unknown** (`public_directory_unverified`) until authorized staff check in, and all ML training data in `ml_artifacts/training_dataset.csv` is **SYNTHETIC_SIMULATED**.

---

## 1. Theme and Problem

* **Theme:** Post-Crash Response & Emergency Trauma Care Coordination
* **Problem Definition:** In severe road traffic crashes, patient survival depends on reaching a hospital within the golden hour that actually has working trauma bays, CT scanners, blood banks, and ICU beds ready. Today, responders rely on static hospital directories or unverified assumptions, causing ambulances to arrive at unprepared hospitals and lose critical minutes in secondary transfers. Naive routing tools also hide stale capacity data or present straight-line distances as driving times, creating false confidence during life-critical dispatch.

---

## 2. Solution Overview

**TRAUMA-LINK** tracks real-time hospital capability freshness (`Current`, `Stale`, `Expired`, `Unknown`) and routes emergency incidents only to hospitals with confirmed `Current` and `available` resources.

* **Who Uses It:**
  * **108 / 112 Dispatchers & Ambulance Crews:** Log incidents, filter by search range (`max_distance_km`) and top hospital count (`max_results`), view OSRM road travel times, and track incident status timelines (`open` → `contacted` → `en_route` → `arrived` → `closed`).
  * **Authorized Hospital Staff:** Sign in via JWT RBAC to submit 10-second, hospital-scoped capability check-ins (`POST /checkins`).
  * **Public / Viewers:** Inspect hospital directory, map freshness states, and system evaluation metrics (`/evaluation`).
* **Safety Invariant:** Any hospital with missing, `Stale`, `Expired`, `Unknown`, or non-`available` required capabilities is **strictly excluded**. If no hospital qualifies, TRAUMA-LINK **honestly refuses** to recommend and directs the user to call **108 / 112** immediately.

---

## 3. How It Works

![TRAUMA-LINK Architecture Flowchart](docs/traumalink_architecture_flowchart.jpg)

### Architecture & Components
1. **Frontend (`frontend/`):** React 19 + Vite + Tailwind CSS + Leaflet (OpenStreetMap) SPA with route-level code splitting (`React.lazy`) and refresh-safe recommendation caching.
2. **Backend API (`main.py`, `routes/`):** FastAPI + SQLAlchemy (SQLite WAL locally / PostgreSQL in production) with idempotent schema migrations (`database.py`), JWT + bcrypt RBAC (`auth.py`), and per-IP sliding-window rate limiting on `POST /incidents`.
3. **Deterministic Freshness Engine (`services/freshness.py`):** Evaluates capability age against configurable thresholds (`CAPABILITY_FRESHNESS_THRESHOLDS` in `config.py`).
4. **OSRM Matrix Routing (`services/routing.py`):** Uses single-request **OSRM `/table/v1/driving/`** matrix routing (with concurrent `/route` fallback) and transparent straight-line fallback—never mislabelling straight-line distance as road distance.
5. **Batched Advisory ML Model (`services/predictor.py`, `ml_artifacts/`):** Loads `freshness_model.joblib` (Gradient Boosting Classifier) once at startup and runs vectorized batch inference (`predict_for_capabilities_batch`) to warn dispatchers of likely staleness without ever overriding deterministic safety rules.

### API Endpoints & RBAC

| Method | Endpoint | Access | Notes |
|---|---|---|---|
| `GET` | `/health` | Public | DB status, ML model status, freshness mode |
| `GET` | `/evaluation` | Public | System counts, thresholds, routing config, ML metadata/metrics |
| `POST` | `/auth/register` | Public (`viewer` only) / `admin` (privileged) | Blocks unauthenticated privilege escalation (`403`) |
| `POST` | `/auth/token` | Public | OAuth2 password login returning Bearer JWT |
| `GET` | `/auth/me` | Authenticated | Current user profile |
| `POST` | `/hospitals` | `admin` only | Register hospital + optional capabilities/specialists |
| `GET` | `/hospitals` | Public | List hospitals (`city`, `near_lat`/`near_lon`/`radius_km`, `limit`, `offset`) |
| `GET` | `/hospitals/{id}` | Public | Full hospital detail with `self-reported` labels |
| `GET` | `/freshness/{hospital_id}` | Public | Per-capability freshness + batched advisory ML prediction |
| `POST` | `/checkins` | `hospital_staff` / `admin` | Records updater, source, timestamp, rolling 24h frequency |
| `GET` | `/checkins` | `hospital_staff` / `dispatcher` / `admin` | Audit history (staff scoped to their assigned hospital) |
| `POST` | `/incidents` | Optional auth | Create trauma incident (per-IP sliding-window rate limited) |
| `GET` | `/incidents`, `/{id}` | `dispatcher` / `admin` | Retrieve incidents |
| `PATCH` | `/incidents/{id}/status` | `dispatcher` / `admin` | Record an allowed manual status transition |
| `GET` | `/incidents/{id}/timeline` | `dispatcher` / `admin` | Read the status audit timeline |
| `POST` | `/recommend` | Public | OSRM-backed ranking (`max_distance_km`, `max_results`) or safe `108/112` refusal |

---

## 4. Setup and Run

### Backend Setup

```powershell
# 1. Activate virtual environment (or create with: python -m venv .venv)
.\.venv\Scripts\Activate.ps1

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Configure environment variables (TRAUMA_LINK_SECRET_KEY is mandatory)
Copy-Item .env.example .env
# Edit .env and set a strong random TRAUMA_LINK_SECRET_KEY, e.g.:
#   python -c "import secrets; print(secrets.token_urlsafe(32))"

# 4. Seed Chennai synthetic demo data + public Tamil Nadu hospital locations (idempotent)
python demo_seed.py
python -c "from tn_hospitals_seed import seed_tamil_nadu_hospitals; seed_tamil_nadu_hospitals('Chennai')"

# 5. Run the backend test suite
pytest -q

# 6. Start the FastAPI server
uvicorn main:app --reload
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### Frontend Setup

```powershell
cd frontend
npm ci

# Run Vite dev server (connects to http://127.0.0.1:8000)
npm run dev

# Or build production bundle into frontend/dist (served automatically by main.py)
npm run build
```

### Demo Accounts (`demo_seed.py`)

| Username | Password | Role | Hospital |
|---|---|---|---|
| `demo_admin` | `admin123` | `admin` | All |
| `demo_dispatcher` | `dispatch123` | `dispatcher` | Read/Dispatch |
| `demo_staff_central` | `staff123` | `hospital_staff` | `[SYNTHETIC DEMO] Chennai Central Trauma Center` |
| `demo_staff_marina` | `staff123` | `hospital_staff` | `[SYNTHETIC DEMO] Marina Emergency Hospital` |
| `demo_viewer` | `viewer123` | `viewer` | None |

---

## 5. Data or Components

| Component / Dataset | File | Purpose & Provenance |
|---|---|---|
| Chennai Synthetic Demo | `demo_seed.py` | 10 fictional Chennai scenarios (`SYNTH-CHN-01`–`10`) covering Current, Stale, Expired, Unknown & Refusal cases |
| Tamil Nadu Public Directory | `tn_hospitals_seed.py` | Public TN hospital locations (RGGGH, Stanley, Kilpauk, Apollo, MIOT, CMC Vellore, Coimbatore, Madurai, Trichy, Salem) seeded as `status="unknown"` |
| Pan-India Trauma Directory | `india_hospitals_seed.py` | Major Indian apex trauma centers seeded as `status="unknown"` |
| ML Training Dataset & Model | `ml_artifacts/` | Synthetic dataset (`training_dataset.csv`), `freshness_model.joblib` (Gradient Boosting), `feature_definitions.json`, `model_metadata.json`, `model_metrics.json` |
| Infrastructure & Cost | Open-source stack | ₹0 software licensing; ~₹2,000–₹5,000/month (~$25–$60/mo) for managed PostgreSQL + API hosting + optional self-hosted OSRM instance for a regional pilot |

---

## 6. Results

* **Backend Test Suite:** `pytest -q` passes **31 / 31** tests (`tests/test_api.py` and `tests/test_seeds.py`), verifying:
  * Deterministic freshness boundary transitions (`Current` → `Stale` → `Expired` → `Unknown`)
  * Strict exclusion & `108/112` refusal when no hospital qualifies
  * RBAC enforcement, hospital-scoped check-ins, and rolling 24-hour check-in frequency
  * Range (`max_distance_km`) & result count (`max_results`) filtering and `GET /hospitals` radius/pagination
  * OSRM `/table` matrix routing, `/route` fallback, and straight-line distance honesty
  * Batched ML inference parity with single-row predictions and `unsupported` capability guards
  * Per-IP `POST /incidents` rate limiting (`429`) and idempotent DB migrations (`001`–`003`)
* **Frontend Build:** `npm run build` compiles cleanly with route-level code splitting (`index` bundle `348.94 kB`).
* **Where It Fails / Known Limitations:**
  * **No live traffic in public OSRM:** Travel times from `router.project-osrm.org` do not reflect live Chennai congestion or ambulance priority; a production pilot requires a self-hosted OSRM instance with calibrated urban speed buffers.
  * **Unsupported ML capability types:** `operating_theater`, `cath_lab`, `burn_unit`, and `emergency_ventilator` are not in the synthetic training schema and explicitly return `ml_mapping_status="unsupported"` (rule-based freshness still applies).
  * **Synthetic ML & demo data:** The ML model is trained on synthetic data (`ml_artifacts/training_dataset.csv`) and is strictly advisory.
  * **Ephemeral demo storage on Vercel:** Without an external PostgreSQL `TRAUMA_LINK_DATABASE_URL`, the Vercel demo uses `/tmp/trauma_link.db` (auto-seeded on cold start), so new submissions reset when serverless instances recycle.
  * **Human check-in dependency:** Real-world accuracy depends on ER staff submitting shift check-ins; unverified hospitals remain `Unknown` rather than assuming availability.

---

## 7. Demo and Pitch Links

* **Live Prototype:** [https://trauma-link-demo.vercel.app](https://trauma-link-demo.vercel.app)
* **2-Minute Demo Video:** (https://drive.google.com/file/d/1Ahz2F7YCCXf9y3vk2g4aV2UXHRN9UnBf/view?usp=sharing)
* **Pitch Deck:** (https://docs.google.com/presentation/d/1Obl16s0jw2yFOc7yEoo0wURvlX6G13XX/edit?usp=sharing&ouid=104579814099740630836&rtpof=true&sd=true)

---

## 8. Team

| Name | Role | Contributions |
|---|---|---|
| Pavan Kumar D | Backend & Safety Logic Lead | FastAPI, database, freshness engine, safety gate |
| Sharmila B | Frontend & Routing Lead | React screens, Leaflet maps, OSRM road routing |
| Krishna Pranitha D | Data & AI Lead | Hospital and demo data, staleness model, batch inference |
| Sakina Najmi | Security, Testing & Deployment Lead | Login and access roles, automated tests, live deployment |

Shared by all four: research, documentation and the pitch.
