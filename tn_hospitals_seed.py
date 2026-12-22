"""
Idempotent, non-destructive seed script adding real public hospital locations
in Tamil Nadu (names, cities, and approximate public coordinates).

CRITICAL SAFETY & HONESTY INVARIANT:
- Only public facility identity and location metadata are seeded here.
- NO live bed, CT, ICU, OT, or blood-bank availability is fabricated.
- Every capability record is intentionally seeded as status="unknown" with
  last_updated_at=None and source="public_directory_unverified" so the
  deterministic freshness engine NEVER treats these as confirmed availability
  until authorized hospital staff submit a real-time check-in.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from database import SessionLocal, init_db
from models import Capability, Hospital

# Public hospital directory entries across Tamil Nadu (approximate public WGS84 coordinates)
TN_PUBLIC_HOSPITALS: List[Dict] = [
    {
        "code": "TN-CHN-RGGGH",
        "name": "Rajiv Gandhi Government General Hospital (RGGGH)",
        "address": "EVR Periyar Salai, Park Town",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0818,
        "longitude": 80.2768,
        "phone": "044-25305000",
    },
    {
        "code": "TN-CHN-SMCH",
        "name": "Stanley Medical College Hospital",
        "address": "No. 1, Old Jail Road, Royapuram",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.1067,
        "longitude": 80.2856,
        "phone": "044-25281351",
    },
    {
        "code": "TN-CHN-KMCH",
        "name": "Kilpauk Medical College Hospital",
        "address": "Poonamallee High Road, Kilpauk",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0777,
        "longitude": 80.2426,
        "phone": "044-28364951",
    },
    {
        "code": "TN-CHN-APOLLO",
        "name": "Apollo Hospitals, Greams Road",
        "address": "21 Greams Lane, Off Greams Road",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0628,
        "longitude": 80.2512,
        "phone": "044-28290200",
    },
    {
        "code": "TN-CHN-MIOT",
        "name": "MIOT International",
        "address": "4/112 Mount Poonamallee Road, Manapakkam",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "latitude": 13.0211,
        "longitude": 80.1869,
        "phone": "044-42002288",
    },
    {
        "code": "TN-VLR-CMC",
        "name": "Christian Medical College (CMC) Hospital",
        "address": "Ida Scudder Road",
        "city": "Vellore",
        "state": "Tamil Nadu",
        "latitude": 12.9249,
        "longitude": 79.1353,
        "phone": "0416-2281000",
    },
    {
        "code": "TN-CBE-CMCH",
        "name": "Coimbatore Medical College Hospital",
        "address": "Trichy Road",
        "city": "Coimbatore",
        "state": "Tamil Nadu",
        "latitude": 10.9965,
        "longitude": 76.9685,
        "phone": "0422-2301393",
    },
    {
        "code": "TN-CBE-PSG",
        "name": "PSG Hospitals",
        "address": "Avinashi Road, Peelamedu",
        "city": "Coimbatore",
        "state": "Tamil Nadu",
        "latitude": 11.0183,
        "longitude": 77.0070,
        "phone": "0422-2570170",
    },
    {
        "code": "TN-MDU-GRH",
        "name": "Government Rajaji Hospital",
        "address": "Panagal Road, Alwarpuram",
        "city": "Madurai",
        "state": "Tamil Nadu",
        "latitude": 9.9277,
        "longitude": 78.1337,
        "phone": "0452-2532535",
    },
    {
        "code": "TN-TRY-MGMGH",
        "name": "Mahatma Gandhi Memorial Government Hospital",
        "address": "Puthur High Road",
        "city": "Tiruchirappalli",
        "state": "Tamil Nadu",
        "latitude": 10.8165,
        "longitude": 78.6869,
        "phone": "0431-2771485",
    },
    {
        "code": "TN-SLM-GMKMC",
        "name": "Government Mohan Kumaramangalam Medical College Hospital",
        "address": "Fort Main Road",
        "city": "Salem",
        "state": "Tamil Nadu",
        "latitude": 11.6524,
        "longitude": 78.1518,
        "phone": "0427-2211145",
    },
    {
        "code": "TN-TNJ-TMCH",
        "name": "Thanjavur Medical College Hospital",
        "address": "Medical College Road",
        "city": "Thanjavur",
        "state": "Tamil Nadu",
        "latitude": 10.7689,
        "longitude": 79.1045,
        "phone": "04362-240024",
    },
    {
        "code": "TN-TNV-TVMCH",
        "name": "Tirunelveli Medical College Hospital",
        "address": "High Ground, Palayamkottai",
        "city": "Tirunelveli",
        "state": "Tamil Nadu",
        "latitude": 8.7139,
        "longitude": 77.7495,
        "phone": "0462-2572733",
    },
]

TRACKED_CAPABILITIES = ["trauma_bay", "ct_scan", "icu", "blood_bank", "operating_theater"]


def seed_tamil_nadu_hospitals(city_filter: Optional[str] = None) -> Dict[str, int]:
    """Seed public facility locations with Unknown live status, optionally limited to a city."""
    init_db()
    db = SessionLocal()
    created_hospitals = 0
    created_caps = 0

    try:
        for h_data in TN_PUBLIC_HOSPITALS:
            if city_filter and h_data["city"].casefold() != city_filter.strip().casefold():
                continue
            existing = db.query(Hospital).filter(Hospital.code == h_data["code"]).first()
            if existing:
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
                is_demo=False,
                data_source_note=(
                    "PUBLIC DIRECTORY LOCATION ONLY — Approximate coordinates for map display. "
                    "Live capability availability is NOT connected or verified."
                ),
            )
            db.add(hosp)
            db.flush()
            created_hospitals += 1

            for cap_type in TRACKED_CAPABILITIES:
                db.add(
                    Capability(
                        hospital_id=hosp.id,
                        capability_type=cap_type,
                        status="unknown",
                        source="public_directory_unverified",
                        is_self_reported=False,
                        last_updated_at=None,
                        previous_status=None,
                        previous_status_changes=0,
                        historical_checkin_frequency=0.0,
                        notes=(
                            "No live status reported. Requires authorized hospital staff "
                            "check-in before counting as available."
                        ),
                    )
                )
                created_caps += 1

        db.commit()
        summary = {
            "created_hospitals": created_hospitals,
            "created_capabilities": created_caps,
            "total_hospitals": db.query(Hospital).count(),
        }
        print("Tamil Nadu public hospitals seed complete:", summary)
        return summary
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_tamil_nadu_hospitals()
