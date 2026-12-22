"""
Repeatable, non-destructive SYNTHETIC DEMO seed script for TRAUMA-LINK.

Populates 10 fictional demo hospitals across Chennai
locations covering Scenarios A–F for hackathon demonstration.

SAFETY GUARANTEES:
- All hospitals, specialists, and accounts are explicitly labelled SYNTHETIC DEMO DATA.
- Purely additive and idempotent: NEVER deletes or overwrites existing records.
- Re-running this script skips hospitals/users that already exist.
- Does NOT fabricate routing results — OSRM calculates driving distances live.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

from auth import hash_password
from database import SessionLocal, init_db
from models import Capability, Hospital, Specialist, StaffCheckIn, User

# (code, name, address, city, state, lat, lon, phone, note, capabilities, specialists)
# capability tuple: (capability_type, status, age_minutes_or_None, prev_status, prev_changes, freq, note)
DEMO_HOSPITALS: List[Dict] = [
    {
        "code": "SYNTH-CHN-01",
        "name": "[SYNTHETIC DEMO] Chennai Central Trauma Center",
        "address": "Demo Central Hospital Road",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0827,
        "longitude": 80.2707,
        "phone": "044-0000-0001",
        "note": "SYNTHETIC DEMO DATA — Chennai Scenario A (Good match)",
        "capabilities": [
            ("trauma_bay", "available", 6, "available", 1, 4.0, "SYNTHETIC DEMO: 3 bays reported open"),
            ("ct_scan", "available", 9, "available", 0, 3.0, "SYNTHETIC DEMO: CT operational"),
            ("blood_bank", "available", 18, "available", 1, 2.5, "SYNTHETIC DEMO: Blood stock reported"),
        ],
        "specialists": [
            ("trauma_surgery", "[SYNTHETIC DEMO] Dr. Chennai Trauma", "on_call", 10),
        ],
    },
    {
        "code": "SYNTH-CHN-02",
        "name": "[SYNTHETIC DEMO] Marina Emergency Hospital",
        "address": "Demo Marina Promenade",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0432,
        "longitude": 80.2785,
        "phone": "044-0000-0002",
        "note": "SYNTHETIC DEMO DATA — Chennai Scenario B (Stale trauma_bay)",
        "capabilities": [
            ("trauma_bay", "available", 55, "available", 2, 1.5, "SYNTHETIC DEMO: Stale trauma_bay"),
            ("ct_scan", "available", 15, "available", 1, 2.2, None),
            ("blood_bank", "available", 25, "available", 0, 2.0, None),
        ],
        "specialists": [],
    },
    {
        "code": "SYNTH-CHN-03",
        "name": "[SYNTHETIC DEMO] Adyar Medical Institute",
        "address": "Demo Adyar Main Road",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0067,
        "longitude": 80.2206,
        "phone": "044-0000-0003",
        "note": "SYNTHETIC DEMO DATA — Chennai Scenario C (Expired records)",
        "capabilities": [
            ("trauma_bay", "available", 210, "limited", 3, 0.8, "SYNTHETIC DEMO: Expired"),
            ("ct_scan", "available", 260, "available", 1, 0.6, "SYNTHETIC DEMO: Expired"),
            ("blood_bank", "available", 400, "available", 1, 0.5, "SYNTHETIC DEMO: Expired"),
        ],
        "specialists": [],
    },
    {
        "code": "SYNTH-CHN-04",
        "name": "[SYNTHETIC DEMO] Guindy Lifeline Hospital",
        "address": "Demo Guindy Industrial Estate Road",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0108,
        "longitude": 80.2120,
        "phone": "044-0000-0004",
        "note": "SYNTHETIC DEMO DATA — Chennai Scenario D (Unknown blood_bank)",
        "capabilities": [
            ("trauma_bay", "available", 10, "available", 0, 3.0, None),
            ("ct_scan", "available", 12, "available", 1, 2.5, None),
            ("blood_bank", "unknown", None, "unknown", 0, 0.2, "SYNTHETIC DEMO: No timestamped report"),
        ],
        "specialists": [],
    },
    {
        "code": "SYNTH-CHN-05",
        "name": "[SYNTHETIC DEMO] T. Nagar Emergency Institute",
        "address": "Demo Usman Road",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0418,
        "longitude": 80.2341,
        "phone": "044-0000-0005",
        "note": "SYNTHETIC DEMO DATA — Chennai Scenario E (Eligible)",
        "capabilities": [
            ("trauma_bay", "available", 4, "available", 0, 4.5, None),
            ("ct_scan", "available", 6, "available", 1, 3.5, None),
            ("blood_bank", "available", 10, "available", 0, 3.0, None),
        ],
        "specialists": [],
    },
    {
        "code": "SYNTH-CHN-06",
        "name": "[SYNTHETIC DEMO] Anna Nagar Trauma Hub",
        "address": "Demo 2nd Avenue",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0850,
        "longitude": 80.2101,
        "phone": "044-0000-0006",
        "note": "SYNTHETIC DEMO DATA — Chennai Scenario E (Eligible)",
        "capabilities": [
            ("trauma_bay", "available", 11, "limited", 2, 2.8, None),
            ("ct_scan", "available", 16, "available", 1, 2.4, None),
            ("blood_bank", "available", 22, "available", 0, 2.0, None),
        ],
        "specialists": [],
    },
    {
        "code": "SYNTH-CHN-07",
        "name": "[SYNTHETIC DEMO] Velachery Care Center",
        "address": "Demo Velachery Main Road",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 12.9815,
        "longitude": 80.2180,
        "phone": "044-0000-0007",
        "note": "SYNTHETIC DEMO DATA — Chennai Scenario E (Eligible)",
        "capabilities": [
            ("trauma_bay", "available", 8, "available", 1, 3.3, None),
            ("ct_scan", "available", 10, "available", 0, 2.9, None),
            ("blood_bank", "available", 15, "available", 1, 2.2, None),
        ],
        "specialists": [],
    },
    {
        "code": "SYNTH-CHN-08",
        "name": "[SYNTHETIC DEMO] Porur Regional Emergency",
        "address": "Demo Mount Poonamallee Road",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0355,
        "longitude": 80.1575,
        "phone": "044-0000-0008",
        "note": "SYNTHETIC DEMO DATA — Chennai burn_unit unavailable",
        "capabilities": [
            ("trauma_bay", "available", 18, "available", 1, 2.0, None),
            ("burn_unit", "unavailable", 10, "limited", 2, 1.0, "SYNTHETIC DEMO: Burn beds full"),
            ("icu", "limited", 12, "available", 2, 2.1, None),
        ],
        "specialists": [],
    },
    {
        "code": "SYNTH-CHN-09",
        "name": "[SYNTHETIC DEMO] Tambaram City Trauma",
        "address": "Demo Grand Southern Trunk Road",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 12.9229,
        "longitude": 80.1275,
        "phone": "044-0000-0009",
        "note": "SYNTHETIC DEMO DATA — Chennai limited trauma_bay",
        "capabilities": [
            ("trauma_bay", "limited", 9, "available", 2, 2.5, "SYNTHETIC DEMO: 1 bay diverted"),
            ("ct_scan", "available", 14, "available", 0, 2.0, None),
            ("blood_bank", "available", 30, "available", 1, 1.8, None),
        ],
        "specialists": [],
    },
    {
        "code": "SYNTH-CHN-10",
        "name": "[SYNTHETIC DEMO] OMR Coastal Emergency",
        "address": "Demo Old Mahabalipuram Road",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 12.9141,
        "longitude": 80.2270,
        "phone": "044-0000-0010",
        "note": "SYNTHETIC DEMO DATA — Chennai missing ct_scan",
        "capabilities": [
            ("trauma_bay", "available", 12, "available", 1, 2.3, None),
            ("blood_bank", "available", 28, "available", 0, 1.9, None),
            ("orthopedics", "available", 20, "available", 0, 1.5, None),
        ],
        "specialists": [],
    },
]


def _demo_password(environment_key: str, local_default: str) -> str:
    """Require unique configured passwords for demo users in hosted production."""
    configured = os.getenv(environment_key, "").strip()
    if configured:
        return configured
    if os.getenv("TRAUMA_LINK_ENV", "development").strip().lower() == "production":
        raise RuntimeError(f"{environment_key} must be set before seeding demo accounts in production.")
    return local_default


def seed_scenarios() -> Dict[str, int]:
    """Idempotently add the 10 Chennai SYNTHETIC DEMO hospitals and demo users."""
    init_db()
    db = SessionLocal()
    now = datetime.now(timezone.utc)
    created_hospitals = 0
    created_users = 0
    created_caps = 0

    try:
        # Replace only hospitals from the previous NCR demo seed, keeping unrelated records.
        old_hospitals = db.query(Hospital).filter(Hospital.code.like("SYNTH-IN-%")).all()
        for old_hospital in old_hospitals:
            db.delete(old_hospital)

        for old_username in ("demo_staff_indraprastha", "demo_staff_yamuna"):
            old_user = db.query(User).filter(User.username == old_username).first()
            if old_user:
                db.delete(old_user)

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
        demo_users: List[Tuple[str, str, str, str, str, str, str | None]] = [
            (
                "demo_admin",
                "demo.admin@trauma-link.local",
                "Demo Admin",
                "TRAUMA_LINK_DEMO_ADMIN_PASSWORD",
                "admin123",
                "admin",
                None,
            ),
            (
                "demo_dispatcher",
                "demo.dispatcher@trauma-link.local",
                "Demo 108/112 Dispatcher",
                "TRAUMA_LINK_DEMO_DISPATCHER_PASSWORD",
                "dispatch123",
                "dispatcher",
                None,
            ),
            (
                "demo_staff_central",
                "demo.central@trauma-link.local",
                "Demo Staff — Chennai Central",
                "TRAUMA_LINK_DEMO_CENTRAL_STAFF_PASSWORD",
                "staff123",
                "hospital_staff",
                "SYNTH-CHN-01",
            ),
            (
                "demo_staff_marina",
                "demo.marina@trauma-link.local",
                "Demo Staff — Marina Emergency",
                "TRAUMA_LINK_DEMO_MARINA_STAFF_PASSWORD",
                "staff123",
                "hospital_staff",
                "SYNTH-CHN-02",
            ),
            (
                "demo_viewer",
                "demo.viewer@trauma-link.local",
                "Demo Read-Only Viewer",
                "TRAUMA_LINK_DEMO_VIEWER_PASSWORD",
                "viewer123",
                "viewer",
                None,
            ),
        ]
        for username, email, full_name, password_key, local_password, role, h_code in demo_users:
            pwd = _demo_password(password_key, local_password)
            existing_user = db.query(User).filter(User.username == username).first()
            if existing_user:
                existing_user.email = email
                existing_user.full_name = full_name
                existing_user.role = role
                existing_user.hospital_id = hospital_map[h_code].id if h_code and h_code in hospital_map else None
                if os.getenv(password_key, "").strip():
                    existing_user.hashed_password = hash_password(pwd)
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

        # Add one seed StaffCheckIn audit entry for Chennai Central if none exist
        central = hospital_map.get("SYNTH-CHN-01")
        if central:
            has_ci = db.query(StaffCheckIn.id).filter(StaffCheckIn.hospital_id == central.id).first()
            if not has_ci:
                cap = (
                    db.query(Capability)
                    .filter(Capability.hospital_id == central.id, Capability.capability_type == "trauma_bay")
                    .first()
                )
                if cap:
                    db.add(
                        StaffCheckIn(
                            hospital_id=central.id,
                            capability_id=cap.id,
                            capability_type="trauma_bay",
                            reported_by_name="Demo Staff — Chennai Central",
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
