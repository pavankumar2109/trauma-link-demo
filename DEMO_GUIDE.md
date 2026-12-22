# TRAUMA-LINK — 2-Minute Hackathon Demo Guide

> **Safety Notice:** All seeded hospitals are clearly labelled **SYNTHETIC DEMO DATA**. TRAUMA-LINK is a decision-support prototype and must **never** delay emergency calls to **108 / 112**.

## Demo Setup (One-Time)
```powershell
# Terminal 1 — Backend
.\.venv\Scripts\Activate.ps1
python demo_seed.py          # Idempotently seeds 10 Chennai SYNTHETIC DEMO hospitals
python -c "from tn_hospitals_seed import seed_tamil_nadu_hospitals; seed_tamil_nadu_hospitals('Chennai')" # Optional public locations; availability stays Unknown
uvicorn main:app --reload    # Runs on http://127.0.0.1:8000

# Terminal 2 — Frontend
cd frontend
npm run dev                  # Runs on http://127.0.0.1:5173
```

### Demo Accounts
| Username | Password | Role | Assigned Hospital |
|---|---|---|---|
| `demo_dispatcher` | `dispatch123` | `dispatcher` | Read/Dispatch overview |
| `demo_staff_central` | `staff123` | `hospital_staff` | `[SYNTHETIC DEMO] Chennai Central Trauma Center` (`SYNTH-CHN-01`) |
| `demo_staff_marina` | `staff123` | `hospital_staff` | `[SYNTHETIC DEMO] Marina Emergency Hospital` (`SYNTH-CHN-02` — Stale `trauma_bay`) |
| `demo_admin` | `admin123` | `admin` | All hospitals |

---

## Workflow 1 — Successful Hospital Recommendation (~45 sec)
1. Open `http://127.0.0.1:5173/` → confirm **Online**, freshness KPIs, and Leaflet map show the Chennai demo hospitals.
2. Click **New Emergency Incident**.
3. Keep:
   - **Incident Type:** `Road Traffic Accident` (`trauma_bay`, `ct_scan`, `blood_bank`)
   - **Severity:** `Critical`
   - **Coordinates:** `13.0827`, `80.2707` (Central Chennai demo origin)
4. Click **Create Incident & Recommend Hospitals**.
5. **Expected Result:**
   - Eligible hospitals ranked by **OSRM road-network distance** (with straight-line shown separately) + freshness:
     - `[SYNTHETIC DEMO] Chennai Central Trauma Center` (Scenario A)
     - `[SYNTHETIC DEMO] T. Nagar Emergency Institute`, `Anna Nagar Trauma Hub`, `Velachery Care Center` (Scenario E)
   - Excluded hospitals clearly show reasons:
     - `[SYNTHETIC DEMO] Marina Emergency Hospital` → **Stale** `trauma_bay` (Scenario B)
     - `[SYNTHETIC DEMO] Adyar Medical Institute` → **Expired** records (Scenario C)
     - `[SYNTHETIC DEMO] Guindy Lifeline Hospital` → **Unknown** `blood_bank` (Scenario D)
   - Advisory ML card shows `P(changed)` and explicitly states `SYNTHETIC_SIMULATED` training data.

---

## Workflow 2 — Staff Updates Stale Capability → Dispatcher Sees Change (~45 sec)
1. Click **Staff Check-In** → sign in with `demo_staff_marina` / `staff123`.
2. Notice `[SYNTHETIC DEMO] Marina Emergency Hospital` shows **`Trauma Bay` = Stale**.
3. Submit a check-in: `Trauma Bay` → **`Available`** → note `"Fresh bay ready for demo"`.
4. Confirm **`Check-in saved (self-reported)`** appears and `Trauma Bay` becomes **`Current` / `Just now`**.
5. Return to the `Road Traffic Accident` recommendation page and click **Re-evaluate**.
6. **Expected Result:** `[SYNTHETIC DEMO] Marina Emergency Hospital` now qualifies and appears in the ranked eligible list!

---

## Workflow 3 — No Trustworthy Match & Safe 108/112 Refusal (~30 sec)
1. Click **New Emergency Incident**.
2. Select **Incident Type:** `Burn Injury` (`burn_unit`, `icu`).
3. Keep coordinates `13.0827`, `80.2707` and submit.
4. **Expected Result:**
   - Red refusal banner displays:
     **"No trustworthy hospital match available. Contact emergency services immediately through 108/112."**
   - `0` hospitals recommended; all hospitals listed under **Excluded Hospitals** with clear reasons (`missing` or `unavailable` `burn_unit`).
