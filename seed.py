"""
Idempotent seed script with CLEARLY LABELLED DEMO DATA for TRAUMA-LINK.

WARNING: All hospitals, specialists, and staff accounts created here are
fictional prototype records for local testing only — NOT real clinical data.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from auth import hash_password
from database import SessionLocal, init_db
from models import Capability, Hospital, Specialist, StaffCheckIn, User


def seed_demo_data() -> None:
    """Populate the database with clearly labelled demo hospitals, capabilities, and users."""
    init_db()
    db = SessionLocal()
    now = datetime.now(timezone.utc)

    try:
        if db.query(Hospital).count() > 0:
            print("Database already contains hospital records; skipping demo seed.")
            return

        # ------------------------------------------------------------------
        # 1. DEMO Hospitals (clearly labelled prototype coordinates)
        # ------------------------------------------------------------------
        h_alpha = Hospital(
            code="DEMO-TL-01",
            name="[DEMO] Apex Trauma Center",
            address="100 Prototype Ring Road",
            city="MetroDemo",
            state="DemoState",
            latitude=28.6139,
            longitude=77.2090,
            phone="000-000-0001",
            is_demo=True,
            data_source_note="DEMO DATA — Self-reported fictional trauma center for testing only",
        )
        h_beta = Hospital(
            code="DEMO-TL-02",
            name="[DEMO] City General Hospital",
            address="200 Prototype Avenue",
            city="MetroDemo",
            state="DemoState",
            latitude=28.6350,
            longitude=77.2250,
            phone="000-000-0002",
            is_demo=True,
            data_source_note="DEMO DATA — Self-reported fictional hospital with mixed freshness",
        )
        h_gamma = Hospital(
            code="DEMO-TL-03",
            name="[DEMO] Northside Medical Institute",
            address="300 Prototype Boulevard",
            city="MetroDemo",
            state="DemoState",
            latitude=28.6600,
            longitude=77.2000,
            phone="000-000-0003",
            is_demo=True,
            data_source_note="DEMO DATA — Fictional hospital with expired/stale records",
        )
        h_delta = Hospital(
            code="DEMO-TL-04",
            name="[DEMO] Southview Specialty Clinic",
            address="400 Prototype Lane",
            city="MetroDemo",
            state="DemoState",
            latitude=28.5900,
            longitude=77.2300,
            phone="000-000-0004",
            is_demo=True,
            data_source_note="DEMO DATA — Fictional hospital with current trauma/CT/blood bank",
        )
        db.add_all([h_alpha, h_beta, h_gamma, h_delta])
        db.flush()

        # ------------------------------------------------------------------
        # 2. DEMO Users (admin, hospital_staff, dispatcher, viewer)
        # ------------------------------------------------------------------
        admin_user = User(
            username="admin_demo",
            email="admin@demo.trauma-link.local",
            full_name="Demo System Admin",
            hashed_password=hash_password("admin123"),
            role="admin",
            hospital_id=None,
        )
        staff_alpha = User(
            username="staff_alpha",
            email="staff.alpha@demo.trauma-link.local",
            full_name="Demo Staff — Apex Trauma",
            hashed_password=hash_password("staff123"),
            role="hospital_staff",
            hospital_id=h_alpha.id,
        )
        staff_beta = User(
            username="staff_beta",
            email="staff.beta@demo.trauma-link.local",
            full_name="Demo Staff — City General",
            hashed_password=hash_password("staff123"),
            role="hospital_staff",
            hospital_id=h_beta.id,
        )
        dispatcher_user = User(
            username="dispatcher_demo",
            email="dispatcher@demo.trauma-link.local",
            full_name="Demo 108/112 Dispatcher",
            hashed_password=hash_password("dispatch123"),
            role="dispatcher",
            hospital_id=None,
        )
        db.add_all([admin_user, staff_alpha, staff_beta, dispatcher_user])
        db.flush()

        # ------------------------------------------------------------------
        # 3. DEMO Capabilities showing Current, Stale, Expired, and Unknown
        # ------------------------------------------------------------------
        capabilities = [
            # Apex Trauma: ALL Current & available for road_traffic_accident / major_trauma
            Capability(
                hospital_id=h_alpha.id,
                capability_type="trauma_bay",
                status="available",
                source="staff_self_reported",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=8),
                last_updated_by_id=staff_alpha.id,
                previous_status="available",
                previous_status_changes=1,
                historical_checkin_frequency=3.5,
                notes="[DEMO] 2 bays reported open",
            ),
            Capability(
                hospital_id=h_alpha.id,
                capability_type="ct_scan",
                status="available",
                source="staff_self_reported",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=12),
                last_updated_by_id=staff_alpha.id,
                previous_status="available",
                previous_status_changes=0,
                historical_checkin_frequency=2.8,
                notes="[DEMO] Scanner operational",
            ),
            Capability(
                hospital_id=h_alpha.id,
                capability_type="blood_bank",
                status="available",
                source="staff_self_reported",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=25),
                last_updated_by_id=staff_alpha.id,
                previous_status="available",
                previous_status_changes=1,
                historical_checkin_frequency=2.2,
                notes="[DEMO] O-negative stock reported available",
            ),
            Capability(
                hospital_id=h_alpha.id,
                capability_type="operating_theater",
                status="available",
                source="staff_self_reported",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=15),
                last_updated_by_id=staff_alpha.id,
                previous_status="limited",
                previous_status_changes=2,
                historical_checkin_frequency=3.0,
                notes="[DEMO] 1 OT ready",
            ),
            # City General: trauma_bay is STALE (65 min old), ct_scan is Current
            Capability(
                hospital_id=h_beta.id,
                capability_type="trauma_bay",
                status="available",
                source="staff_self_reported",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=65),
                last_updated_by_id=staff_beta.id,
                previous_status="available",
                previous_status_changes=2,
                historical_checkin_frequency=1.8,
                notes="[DEMO] Needs fresh check-in",
            ),
            Capability(
                hospital_id=h_beta.id,
                capability_type="ct_scan",
                status="available",
                source="staff_self_reported",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=20),
                last_updated_by_id=staff_beta.id,
                previous_status="available",
                previous_status_changes=1,
                historical_checkin_frequency=2.4,
            ),
            Capability(
                hospital_id=h_beta.id,
                capability_type="blood_bank",
                status="unknown",
                source="unknown",
                is_self_reported=True,
                last_updated_at=None,  # Unknown freshness
                previous_status="unknown",
                previous_status_changes=0,
                historical_checkin_frequency=0.5,
            ),
            # Northside Medical: EXPIRED records (> 3 hours old)
            Capability(
                hospital_id=h_gamma.id,
                capability_type="trauma_bay",
                status="available",
                source="staff_self_reported",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=240),
                previous_status="limited",
                previous_status_changes=3,
                historical_checkin_frequency=0.8,
                notes="[DEMO] Expired report — must NOT qualify",
            ),
            Capability(
                hospital_id=h_gamma.id,
                capability_type="ct_scan",
                status="available",
                source="staff_self_reported",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=300),
                previous_status="available",
                previous_status_changes=1,
                historical_checkin_frequency=0.6,
            ),
            # Southview Specialty: Current but slightly farther away (for ranking demo)
            Capability(
                hospital_id=h_delta.id,
                capability_type="trauma_bay",
                status="available",
                source="staff_self_reported",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=5),
                previous_status="available",
                previous_status_changes=0,
                historical_checkin_frequency=4.0,
            ),
            Capability(
                hospital_id=h_delta.id,
                capability_type="ct_scan",
                status="available",
                source="staff_self_reported",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=10),
                previous_status="available",
                previous_status_changes=0,
                historical_checkin_frequency=3.1,
            ),
            Capability(
                hospital_id=h_delta.id,
                capability_type="blood_bank",
                status="available",
                source="staff_self_reported",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=18),
                previous_status="available",
                previous_status_changes=1,
                historical_checkin_frequency=2.5,
            ),
        ]
        db.add_all(capabilities)
        db.flush()

        # ------------------------------------------------------------------
        # 4. DEMO Specialists
        # ------------------------------------------------------------------
        specialists = [
            Specialist(
                hospital_id=h_alpha.id,
                specialty="trauma_surgery",
                name="[DEMO] Dr. A. Verma",
                on_call_status="on_call",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=15),
                last_updated_by_id=staff_alpha.id,
            ),
            Specialist(
                hospital_id=h_beta.id,
                specialty="orthopedics",
                name="[DEMO] Dr. R. Nair",
                on_call_status="available",
                is_self_reported=True,
                last_updated_at=now - timedelta(minutes=45),
                last_updated_by_id=staff_beta.id,
            ),
        ]
        db.add_all(specialists)

        # ------------------------------------------------------------------
        # 5. Initial DEMO StaffCheckIn audit entry
        # ------------------------------------------------------------------
        db.add(
            StaffCheckIn(
                hospital_id=h_alpha.id,
                capability_id=capabilities[0].id,
                capability_type="trauma_bay",
                reported_by_id=staff_alpha.id,
                reported_by_name=staff_alpha.full_name,
                previous_status="available",
                reported_status="available",
                source="staff_self_reported",
                is_self_reported=True,
                notes="[DEMO] Seed check-in record",
            )
        )

        db.commit()
        print("DEMO seed data inserted successfully.")
        print("Demo accounts:")
        print("  admin_demo      / admin123    (role: admin)")
        print("  staff_alpha     / staff123    (role: hospital_staff, hospital: Apex Trauma)")
        print("  staff_beta      / staff123    (role: hospital_staff, hospital: City General)")
        print("  dispatcher_demo / dispatch123 (role: dispatcher)")
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo_data()
