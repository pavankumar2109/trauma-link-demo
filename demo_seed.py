"""
Repeatable, non-destructive SYNTHETIC DEMO seed script for TRAUMA-LINK.

Populates 10 fictional demo hospitals across plausible New Delhi / NCR
locations covering Scenarios A–F for hackathon demonstration.

SAFETY GUARANTEES:
- All hospitals, specialists, and accounts are explicitly labelled SYNTHETIC DEMO DATA.
- Purely additive and idempotent: NEVER deletes or overwrites existing records.
- Re-running this script skips hospitals/users that already exist.
- Does NOT fabricate routing results — OSRM calculates driving distances live.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

from auth import hash_password
from database import SessionLocal, init_db
from models import Capability, Hospital, Specialist, StaffCheckIn, User

# (code, name, address, city, state, lat, lon, phone, note, capabilities, specialists)
# capability tuple: (capability_type, status, age_minutes_or_None, prev_status, prev_changes, freq, note)
DEMO_HOSPITALS: List[Dict] = [
    # Scenario A & E — Eligible #1 (Close, Current, Available)
    {
        "code": "SYNTH-IN-01",
        "name": "[SYNTHETIC DEMO] Indraprastha Trauma Care",
        "address": "12 Demo Ring Road, Central Delhi",
        "city": "New Delhi",
        "state": "Delhi",
        "latitude": 28.6155,
        "longitude": 77.2110,
        "phone": "000-100-0001",
        "note": "SYNTHETIC DEMO DATA — Scenario A (Good match) & Scenario E (Eligible)",
        "capabilities": [
            ("trauma_bay", "available", 6, "available", 1, 4.0, "SYNTHETIC DEMO: 3 bays reported open"),
            ("ct_scan", "available", 9, "available", 0, 3.0, "SYNTHETIC DEMO: CT-1 operational"),
            ("blood_bank", "available", 18, "available", 1, 2.5, "SYNTHETIC DEMO: O-neg stock reported"),
            ("operating_theater", "available", 10, "limited", 2, 3.0, "SYNTHETIC DEMO: 1 OT ready"),
            ("icu", "available", 14, "available", 1, 3.2, "SYNTHETIC DEMO: 2 ICU beds reported open"),
        ],
        "specialists": [
            ("trauma_surgery", "[SYNTHETIC DEMO] Dr. K. Menon", "on_call", 10),
            ("neurosurgery", "[SYNTHETIC DEMO] Dr. S. Iyer", "available", 15),
        ],
    },
    # Scenario B — Stale required capability (MUST be excluded)
    {
        "code": "SYNTH-IN-02",
        "name": "[SYNTHETIC DEMO] Yamuna Central Medical",
        "address": "45 Demo Vikas Marg, East Delhi",
        "city": "New Delhi",
        "state": "Delhi",
        "latitude": 28.6285,
        "longitude": 77.2780,
        "phone": "000-100-0002",
        "note": "SYNTHETIC DEMO DATA — Scenario B (Stale trauma_bay, excluded)",
        "capabilities": [
            ("trauma_bay", "available", 55, "available", 2, 1.5, "SYNTHETIC DEMO: Stale (>30m threshold)"),
            ("ct_scan", "available", 15, "available", 1, 2.2, None),
            ("blood_bank", "available", 25, "available", 0, 2.0, None),
            ("icu", "available", 20, "available", 1, 2.1, None),
        ],
        "specialists": [
            ("orthopedics", "[SYNTHETIC DEMO] Dr. P. Kulkarni", "on_call", 50),
        ],
    },
    # Scenario C — Expired capability information (MUST be excluded)
    {
        "code": "SYNTH-IN-03",
        "name": "[SYNTHETIC DEMO] Shakti Nagar General",
        "address": "88 Demo GT Karnal Road, North Delhi",
        "city": "New Delhi",
        "state": "Delhi",
        "latitude": 28.6810,
        "longitude": 77.1930,
        "phone": "000-100-0003",
        "note": "SYNTHETIC DEMO DATA — Scenario C (Expired records, excluded)",
        "capabilities": [
            ("trauma_bay", "available", 210, "limited", 3, 0.8, "SYNTHETIC DEMO: Expired (>90m)"),
            ("ct_scan", "available", 260, "available", 1, 0.6, "SYNTHETIC DEMO: Expired (>180m)"),
            ("blood_bank", "available", 400, "available", 1, 0.5, "SYNTHETIC DEMO: Expired (>360m)"),
        ],
        "specialists": [],
    },
    # Scenario D — Missing / Unknown required capability (MUST be excluded)
    {
        "code": "SYNTH-IN-04",
        "name": "[SYNTHETIC DEMO] Dwarka Lifeline Hospital",
        "address": "19 Demo Sector 10, Dwarka",
        "city": "New Delhi",
        "state": "Delhi",
        "latitude": 28.5823,
        "longitude": 77.0500,
        "phone": "000-100-0004",
        "note": "SYNTHETIC DEMO DATA — Scenario D (Unknown blood_bank, excluded)",
        "capabilities": [
            ("trauma_bay", "available", 10, "available", 0, 3.0, None),
            ("ct_scan", "available", 12, "available", 1, 2.5, None),
            ("blood_bank", "unknown", None, "unknown", 0, 0.2, "SYNTHETIC DEMO: No timestamped report"),
        ],
        "specialists": [
            ("trauma_surgery", "[SYNTHETIC DEMO] Dr. R. Deshmukh", "available", 12),
        ],
    },
    # Scenario E — Eligible #2 (South Delhi, Current, Available)
    {
        "code": "SYNTH-IN-05",
        "name": "[SYNTHETIC DEMO] Saket Emergency Institute",
        "address": "3 Demo Press Enclave Road, Saket",
        "city": "New Delhi",
        "state": "Delhi",
        "latitude": 28.5245,
        "longitude": 77.2066,
        "phone": "000-100-0005",
        "note": "SYNTHETIC DEMO DATA — Scenario E (Multiple eligible, South Delhi)",
        "capabilities": [
            ("trauma_bay", "available", 4, "available", 0, 4.5, "SYNTHETIC DEMO: Very fresh update"),
            ("ct_scan", "available", 6, "available", 1, 3.5, None),
            ("blood_bank", "available", 10, "available", 0, 3.0, None),
            ("icu", "available", 8, "available", 1, 3.8, None),
        ],
        "specialists": [
            ("neurosurgery", "[SYNTHETIC DEMO] Dr. N. Kapoor", "on_call", 5),
        ],
    },
    # Scenario E — Eligible #3 (Noida, Current, Available)
    {
        "code": "SYNTH-IN-06",
        "name": "[SYNTHETIC DEMO] Noida Metro Trauma Hub",
        "address": "62 Demo Sector 62 Road",
        "city": "Noida",
        "state": "Uttar Pradesh",
        "latitude": 28.6279,
        "longitude": 77.3649,
        "phone": "000-100-0006",
        "note": "SYNTHETIC DEMO DATA — Scenario E (Multiple eligible, Noida)",
        "capabilities": [
            ("trauma_bay", "available", 11, "limited", 2, 2.8, None),
            ("ct_scan", "available", 16, "available", 1, 2.4, None),
            ("blood_bank", "available", 22, "available", 0, 2.0, None),
            ("operating_theater", "available", 14, "available", 1, 2.5, None),
        ],
        "specialists": [
            ("trauma_surgery", "[SYNTHETIC DEMO] Dr. V. Joshi", "on_call", 14),
        ],
    },
    # Scenario E — Eligible #4 (Gurugram, Current, Available)
    {
        "code": "SYNTH-IN-07",
        "name": "[SYNTHETIC DEMO] Gurugram Care Center",
        "address": "24 Demo MG Road, Sector 28",
        "city": "Gurugram",
        "state": "Haryana",
        "latitude": 28.4795,
        "longitude": 77.0802,
        "phone": "000-100-0007",
        "note": "SYNTHETIC DEMO DATA — Scenario E (Multiple eligible, Gurugram)",
        "capabilities": [
            ("trauma_bay", "available", 8, "available", 1, 3.3, None),
            ("ct_scan", "available", 10, "available", 0, 2.9, None),
            ("blood_bank", "available", 15, "available", 1, 2.2, None),
            ("cath_lab", "available", 12, "available", 1, 2.0, "SYNTHETIC DEMO: Unsupported by ML model"),
            ("icu", "available", 10, "available", 0, 3.0, None),
        ],
        "specialists": [],
    },
    # Regional hospital with unavailable burn_unit (supports Scenario F refusal)
    {
        "code": "SYNTH-IN-08",
        "name": "[SYNTHETIC DEMO] Rohini Multispecialty",
        "address": "101 Demo Outer Ring Road, Rohini",
        "city": "New Delhi",
        "state": "Delhi",
        "latitude": 28.7041,
        "longitude": 77.1025,
        "phone": "000-100-0008",
        "note": "SYNTHETIC DEMO DATA — Current trauma, burn_unit UNAVAILABLE (Scenario F)",
        "capabilities": [
            ("trauma_bay", "available", 18, "available", 1, 2.0, None),
            ("burn_unit", "unavailable", 10, "limited", 2, 1.0, "SYNTHETIC DEMO: Burn beds full"),
            ("icu", "limited", 12, "available", 2, 2.1, "SYNTHETIC DEMO: Limited capacity"),
        ],
        "specialists": [],
    },
    # Regional hospital — limited status (excluded because not 'available')
    {
        "code": "SYNTH-IN-09",
        "name": "[SYNTHETIC DEMO] Faridabad City Trauma",
        "address": "5 Demo Mathura Road",
        "city": "Faridabad",
        "state": "Haryana",
        "latitude": 28.4089,
        "longitude": 77.3178,
        "phone": "000-100-0009",
        "note": "SYNTHETIC DEMO DATA — Reported 'limited' trauma_bay (excluded)",
        "capabilities": [
            ("trauma_bay", "limited", 9, "available", 2, 2.5, "SYNTHETIC DEMO: 1 bay diverted"),
            ("ct_scan", "available", 14, "available", 0, 2.0, None),
            ("blood_bank", "available", 30, "available", 1, 1.8, None),
        ],
        "specialists": [],
    },
    # Regional hospital — missing CT scan
    {
        "code": "SYNTH-IN-10",
        "name": "[SYNTHETIC DEMO] Ghaziabad East Emergency",
        "address": "77 Demo GT Road, Indirapuram",
        "city": "Ghaziabad",
        "state": "Uttar Pradesh",
        "latitude": 28.6415,
        "longitude": 77.3714,
        "phone": "000-100-0010",
        "note": "SYNTHETIC DEMO DATA — Missing ct_scan record (excluded for RTA)",
        "capabilities": [
            ("trauma_bay", "available", 12, "available", 1, 2.3, None),
            ("blood_bank", "available", 28, "available", 0, 1.9, None),
            ("orthopedics", "available", 20, "available", 0, 1.5, None),
        ],
        "specialists": [
            ("orthopedics", "[SYNTHETIC DEMO] Dr. M. Verma", "available", 20),
        ],
    },
]


def seed_scenarios() -> Dict[str, int]:
    """Idempotently add the 10 SYNTHETIC DEMO hospitals and demo users without deleting data."""
    init_db()
    db = SessionLocal()
    now = datetime.now(timezone.utc)
    created_hospitals = 0
    created_users = 0
    created_caps = 0

    try:
        hospital_map: Dict[str, Hospital] = {}
        for h_data in DEMO_HOSPITALS:
            existing = db.query(Hospital).filter(Hospital.code == h_data["code"]).first()
            if existing:
                hospital_map[h_data["code"]] = existing
                continue

            hosp = Hospital(
                code=h_data["code"],
                name=h_data["name"],
                address=h_data["address"],
                city=h_data["city"],
                state=h_data["state"],
                latitude=h_data["latitude"],
                longitude=h_data["longitude"],
                phone=h_data["phone"],
                is_demo=True,
                data_source_note=h_data["note"],
            )
            db.add(hosp)
            db.flush()
            hospital_map[h_data["code"]] = hosp
            created_hospitals += 1

            for cap_type, status, age_min, prev_status, prev_changes, freq, note in h_data["capabilities"]:
                db.add(
                    Capability(
                        hospital_id=hosp.id,
                        capability_type=cap_type,
                        status=status,
                        source="staff_self_reported" if age_min is not None else "unknown",
                        is_self_reported=True,
                        last_updated_at=now - timedelta(minutes=age_min) if age_min is not None else None,
                        previous_status=prev_status,
                        previous_status_changes=prev_changes,
                        historical_checkin_frequency=freq,
                        notes=note,
                    )
                )
                created_caps += 1

            for specialty, name, on_call_status, age_min in h_data["specialists"]:
                db.add(
                    Specialist(
                        hospital_id=hosp.id,
                        specialty=specialty,
                        name=name,
                        on_call_status=on_call_status,
                        source="staff_self_reported",
                        is_self_reported=True,
                        last_updated_at=now - timedelta(minutes=age_min),
                    )
                )

        # Idempotent demo users for the 3 hackathon walkthroughs
        demo_users: List[Tuple[str, str, str, str, str, str | None]] = [
            ("demo_admin", "demo.admin@trauma-link.local", "Demo Admin", "admin123", "admin", None),
            ("demo_dispatcher", "demo.dispatcher@trauma-link.local", "Demo 108/112 Dispatcher", "dispatch123", "dispatcher", None),
            ("demo_staff_indraprastha", "demo.indra@trauma-link.local", "Demo Staff — Indraprastha", "staff123", "hospital_staff", "SYNTH-IN-01"),
            ("demo_staff_yamuna", "demo.yamuna@trauma-link.local", "Demo Staff — Yamuna Central", "staff123", "hospital_staff", "SYNTH-IN-02"),
            ("demo_viewer", "demo.viewer@trauma-link.local", "Demo Read-Only Viewer", "viewer123", "viewer", None),
        ]
        for username, email, full_name, pwd, role, h_code in demo_users:
            if db.query(User).filter(User.username == username).first():
                continue
            hosp_id = hospital_map[h_code].id if h_code and h_code in hospital_map else None
            db.add(
                User(
                    username=username,
                    email=email,
                    full_name=full_name,
                    hashed_password=hash_password(pwd),
                    role=role,
                    hospital_id=hosp_id,
                )
            )
            created_users += 1

        # Add one seed StaffCheckIn audit entry for Indraprastha if none exist
        indra = hospital_map.get("SYNTH-IN-01")
        if indra:
            has_ci = db.query(StaffCheckIn.id).filter(StaffCheckIn.hospital_id == indra.id).first()
            if not has_ci:
                cap = (
                    db.query(Capability)
                    .filter(Capability.hospital_id == indra.id, Capability.capability_type == "trauma_bay")
                    .first()
                )
                if cap:
                    db.add(
                        StaffCheckIn(
                            hospital_id=indra.id,
                            capability_id=cap.id,
                            capability_type="trauma_bay",
                            reported_by_name="Demo Staff — Indraprastha",
                            previous_status="available",
                            reported_status="available",
                            source="staff_self_reported",
                            is_self_reported=True,
                            notes="SYNTHETIC DEMO seed check-in",
                        )
                    )

        db.commit()
        summary = {
            "created_hospitals": created_hospitals,
            "created_capabilities": created_caps,
            "created_users": created_users,
            "total_hospitals": db.query(Hospital).count(),
            "total_users": db.query(User).count(),
        }
        print("SYNTHETIC DEMO seed complete:", summary)
        return summary
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_scenarios()
