# TRAUMA-LINK — 2-Minute Hackathon Demo Guide

> **Safety Notice:** All seeded hospitals are clearly labelled **SYNTHETIC DEMO DATA**. TRAUMA-LINK is a decision-support prototype and must **never** delay emergency calls to **108 / 112**.

## Demo Setup (One-Time)
```powershell
# Terminal 1 — Backend
.\.venv\Scripts\Activate.ps1
python demo_seed.py          # Repeatable, non-destructive (adds 10 Indian SYNTHETIC DEMO hospitals)
uvicorn main:app --reload    # Runs on http://127.0.0.1:8000

# Terminal 2 — Frontend
cd frontend
npm run dev                  # Runs on http://127.0.0.1:5173
```

### Demo Accounts
| Username | Password | Role | Assigned Hospital |
|---|---|---|---|
| `demo_dispatcher` | `dispatch123` | `dispatcher` | Read/Dispatch overview |
| `demo_staff_indraprastha` | `staff123` | `hospital_staff` | `[SYNTHETIC DEMO] Indraprastha Trauma Care` (`SYNTH-IN-01`) |
| `demo_staff_yamuna` | `staff123` | `hospital_staff` | `[SYNTHETIC DEMO] Yamuna Central Medical` (`SYNTH-IN-02` — Stale `trauma_bay`) |
| `demo_admin` | `admin123` | `admin` | All hospitals |

---

## Workflow 1 — Successful Hospital Recommendation (~45 sec)
1. Open `http://127.0.0.1:5173/` → confirm **Online**, freshness KPIs, and Leaflet map show the NCR demo hospitals.
2. Click **New Emergency Incident**.
3. Keep:
   - **Incident Type:** `Road Traffic Accident` (`trauma_bay`, `ct_scan`, `blood_bank`)
   - **Severity:** `Critical`
   - **Coordinates:** `28.6139`, `77.2090` (Central Delhi demo origin)
4. Click **Create Incident & Recommend Hospitals**.
5. **Expected Result:**
   - Eligible hospitals ranked by **OSRM road-network distance** (with straight-line shown separately) + freshness:
     - `[SYNTHETIC DEMO] Indraprastha Trauma Care` (Scenario A)
     - `[SYNTHETIC DEMO] Saket Emergency Institute`, `Noida Metro Trauma Hub`, `Gurugram Care Center` (Scenario E)
   - Excluded hospitals clearly show reasons:
     - `[SYNTHETIC DEMO] Yamuna Central Medical` → **Stale** `trauma_bay` (Scenario B)
     - `[SYNTHETIC DEMO] Shakti Nagar General` → **Expired** records (Scenario C)
     - `[SYNTHETIC DEMO] Dwarka Lifeline Hospital` → **Unknown** `blood_bank` (Scenario D)
   - Advisory ML card shows `P(changed)` and explicitly states `SYNTHETIC_SIMULATED` training data.

---

## Workflow 2 — Staff Updates Stale Capability → Dispatcher Sees Change (~45 sec)
1. Click **Staff Check-In** → sign in with `demo_staff_yamuna` / `staff123`.
2. Notice `[SYNTHETIC DEMO] Yamuna Central Medical` shows **`Trauma Bay` = Stale**.
3. Submit a check-in: `Trauma Bay` → **`Available`** → note `"Fresh bay ready for demo"`.
4. Confirm **`Check-in saved (self-reported)`** appears and `Trauma Bay` becomes **`Current` / `Just now`**.
5. Return to the `Road Traffic Accident` recommendation page and click **Re-evaluate**.
6. **Expected Result:** `[SYNTHETIC DEMO] Yamuna Central Medical` now qualifies and appears in the ranked eligible list!

---

## Workflow 3 — No Trustworthy Match & Safe 108/112 Refusal (~30 sec)
1. Click **New Emergency Incident**.
2. Select **Incident Type:** `Burn Injury` (`burn_unit`, `icu`).
3. Keep coordinates `28.6139`, `77.2090` and submit.
4. **Expected Result:**
   - Red refusal banner displays:
     **"No trustworthy hospital match available. Contact emergency services immediately through 108/112."**
   - `0` hospitals recommended; all hospitals listed under **Excluded Hospitals** with clear reasons (`missing` or `unavailable` `burn_unit`).
