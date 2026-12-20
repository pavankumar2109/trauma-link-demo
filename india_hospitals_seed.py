"""
Idempotent, non-destructive seed script adding real major public tertiary and
trauma hospital locations across India (names, addresses, cities, states, and
approximate public WGS84 coordinates).

CRITICAL SAFETY & HONESTY INVARIANT:
- Only public facility identity and location metadata are seeded here.
- NO live bed, CT, ICU, OT, or blood-bank availability is fabricated.
- Every capability record is intentionally seeded as status="unknown" with
  last_updated_at=None and source="public_directory_unverified" so the
  deterministic freshness engine NEVER counts them as confirmed availability
  until authorized hospital staff submit a live check-in.
"""

from __future__ import annotations

from typing import Dict, List

from database import SessionLocal, init_db
from models import Capability, Hospital

INDIA_PUBLIC_HOSPITALS: List[Dict] = [
    # Delhi / NCR (national apex trauma centers)
    {
        "code": "IN-DL-AIIMS",
        "name": "AIIMS Jai Prakash Narayan Apex Trauma Centre",
        "address": "Raj Nagar, Ring Road",
        "city": "New Delhi",
        "state": "Delhi",
        "latitude": 28.5679,
        "longitude": 77.1856,
        "phone": "011-26731166",
    },
    {
        "code": "IN-DL-SFDJ",
        "name": "Vardhman Mahavir Medical College & Safdarjung Hospital",
        "address": "Ansari Nagar East",
        "city": "New Delhi",
        "state": "Delhi",
        "latitude": 28.5686,
        "longitude": 77.2066,
        "phone": "011-26707444",
    },
    # Maharashtra
    {
        "code": "IN-MH-KEM",
        "name": "KEM Hospital (King Edward Memorial)",
        "address": "Acharya Donde Marg, Parel",
        "city": "Mumbai",
        "state": "Maharashtra",
        "latitude": 19.0021,
        "longitude": 72.8419,
        "phone": "022-24107000",
    },
    {
        "code": "IN-MH-LTMG",
        "name": "Lokmanya Tilak Municipal General Hospital (Sion)",
        "address": "Dr. Babasaheb Ambedkar Road, Sion West",
        "city": "Mumbai",
        "state": "Maharashtra",
        "latitude": 19.0365,
        "longitude": 72.8594,
        "phone": "022-24063000",
    },
    {
        "code": "IN-MH-SASSOON",
        "name": "Sassoon General Hospital",
        "address": "Near Pune Railway Station, Jayprakash Narayan Road",
        "city": "Pune",
        "state": "Maharashtra",
        "latitude": 18.5284,
        "longitude": 73.8744,
        "phone": "020-26128000",
    },
    {
        "code": "IN-MH-GMC-NGP",
        "name": "Government Medical College & Hospital, Nagpur",
        "address": "Medical Square, Hanuman Nagar",
        "city": "Nagpur",
        "state": "Maharashtra",
        "latitude": 21.1257,
        "longitude": 79.0958,
        "phone": "0712-2701642",
    },
    # Karnataka
    {
        "code": "IN-KA-VICTORIA",
        "name": "Victoria Hospital (BMCRI)",
        "address": "Fort Road, Near City Market",
        "city": "Bengaluru",
        "state": "Karnataka",
        "latitude": 12.9634,
        "longitude": 77.5740,
        "phone": "080-26701150",
    },
    {
        "code": "IN-KA-NIMHANS",
        "name": "NIMHANS Emergency & Neurosciences",
        "address": "Hosur Road, Lakkasandra",
        "city": "Bengaluru",
        "state": "Karnataka",
        "latitude": 12.9430,
        "longitude": 77.5963,
        "phone": "080-26995000",
    },
    # Telangana & Andhra Pradesh
    {
        "code": "IN-TS-OSMANIA",
        "name": "Osmania General Hospital",
        "address": "Afzal Gunj",
        "city": "Hyderabad",
        "state": "Telangana",
        "latitude": 17.3753,
        "longitude": 78.4744,
        "phone": "040-24600121",
    },
    {
        "code": "IN-TS-NIMS",
        "name": "Nizam's Institute of Medical Sciences (NIMS)",
        "address": "Punjagutta",
        "city": "Hyderabad",
        "state": "Telangana",
        "latitude": 17.4229,
        "longitude": 78.4517,
        "phone": "040-23489000",
    },
    {
        "code": "IN-AP-KGH",
        "name": "King George Hospital (KGH)",
        "address": "Maharanipeta",
        "city": "Visakhapatnam",
        "state": "Andhra Pradesh",
        "latitude": 17.7099,
        "longitude": 83.3065,
        "phone": "0891-2564891",
    },
    # Kerala
    {
        "code": "IN-KL-TVM-MCH",
        "name": "Government Medical College Hospital, Thiruvananthapuram",
        "address": "Ulloor – Akkulam Road, Chalakkuzhi",
        "city": "Thiruvananthapuram",
        "state": "Kerala",
        "latitude": 8.5227,
        "longitude": 76.9277,
        "phone": "0471-2528300",
    },
    {
        "code": "IN-KL-AMRITA",
        "name": "Amrita Institute of Medical Sciences",
        "address": "Ponekkara, Edappally",
        "city": "Kochi",
        "state": "Kerala",
        "latitude": 10.0329,
        "longitude": 76.2925,
        "phone": "0484-2851234",
    },
    # West Bengal
    {
        "code": "IN-WB-SSKM",
        "name": "IPGME&R and SSKM Hospital",
        "address": "244 AJC Bose Road",
        "city": "Kolkata",
        "state": "West Bengal",
        "latitude": 22.5396,
        "longitude": 88.3426,
        "phone": "033-22041100",
    },
    # Gujarat
    {
        "code": "IN-GJ-CIVIL-AMD",
        "name": "Civil Hospital Ahmedabad",
        "address": "Asarwa",
        "city": "Ahmedabad",
        "state": "Gujarat",
        "latitude": 23.0525,
        "longitude": 72.6029,
        "phone": "079-22683721",
    },
    # Rajasthan
    {
        "code": "IN-RJ-SMS",
        "name": "Sawai Man Singh (SMS) Hospital",
        "address": "JLN Marg, Ashok Nagar",
        "city": "Jaipur",
        "state": "Rajasthan",
        "latitude": 26.9061,
        "longitude": 75.8165,
        "phone": "0141-2518222",
    },
    # Uttar Pradesh
    {
        "code": "IN-UP-KGMU",
        "name": "King George's Medical University (KGMU) Trauma Centre",
        "address": "Shah Mina Road, Chowk",
        "city": "Lucknow",
        "state": "Uttar Pradesh",
        "latitude": 26.8693,
        "longitude": 80.9163,
        "phone": "0522-2257540",
    },
    # Chandigarh / North
    {
        "code": "IN-CH-PGIMER",
        "name": "PGIMER Advanced Trauma Centre",
        "address": "Sector 12",
        "city": "Chandigarh",
        "state": "Chandigarh",
        "latitude": 30.7647,
        "longitude": 76.7751,
        "phone": "0172-2747585",
    },
    # Madhya Pradesh
    {
        "code": "IN-MP-AIIMS-BPL",
        "name": "AIIMS Bhopal",
        "address": "Saket Nagar",
        "city": "Bhopal",
        "state": "Madhya Pradesh",
        "latitude": 23.2066,
        "longitude": 77.4622,
        "phone": "0755-2982607",
    },
    # Odisha & Assam & Bihar
    {
        "code": "IN-OD-AIIMS-BBS",
        "name": "AIIMS Bhubaneswar",
        "address": "Sijua, Patrapada",
        "city": "Bhubaneswar",
        "state": "Odisha",
        "latitude": 20.2314,
        "longitude": 85.7754,
        "phone": "0674-2476789",
    },
    {
        "code": "IN-AS-GMCH",
        "name": "Gauhati Medical College & Hospital (GMCH)",
        "address": "Bhangagarh",
        "city": "Guwahati",
        "state": "Assam",
        "latitude": 26.1542,
        "longitude": 91.7707,
        "phone": "0361-2529457",
    },
    {
        "code": "IN-BR-PMCH",
        "name": "Patna Medical College & Hospital (PMCH)",
        "address": "Ashok Rajpath",
        "city": "Patna",
        "state": "Bihar",
        "latitude": 25.6213,
        "longitude": 85.1583,
        "phone": "0612-2300080",
    },
]

TRACKED_CAPABILITIES = ["trauma_bay", "ct_scan", "icu", "blood_bank", "operating_theater"]


def seed_india_hospitals() -> Dict[str, int]:
    """Idempotently seed real Indian public hospital locations with Unknown live status."""
    init_db()
    db = SessionLocal()
    created_hospitals = 0
    created_caps = 0

    try:
        for h_data in INDIA_PUBLIC_HOSPITALS:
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
                    "PUBLIC DIRECTORY LOCATION ONLY — Approximate Indian hospital coordinates "
                    "for map display. Live capability availability is NOT connected or verified."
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
        print("India public hospitals seed complete:", summary)
        return summary
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_india_hospitals()
