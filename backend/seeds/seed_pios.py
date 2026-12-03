"""Idempotent seeder for the curated PIO directory across Central & 7 State regions."""

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import AsyncSessionLocal
from app.models.pio import PIODirectory

SEED_PIOS: list[dict[str, str | None]] = [
    # Central Ministries
    {
        "tier": "central",
        "state_code": None,
        "district": "New Delhi",
        "ministry_or_dept": "Ministry of Personnel, Public Grievances and Pensions (DoPT)",
        "public_authority": "Department of Personnel and Training",
        "pio_designation": "Central Public Information Officer (RTI Cell)",
        "pio_address": "North Block, Central Secretariat, New Delhi - 110001",
        "pio_email": None,
        "faa_designation": "Deputy Secretary (RTI), DoPT",
        "faa_address": "North Block, Central Secretariat, New Delhi - 110001",
        "portal_url": "https://rtionline.gov.in",
        "keywords": "dopt rti act central government service rules appointment",
    },
    {
        "tier": "central",
        "state_code": None,
        "district": "New Delhi",
        "ministry_or_dept": "Ministry of Road Transport and Highways (MoRTH)",
        "public_authority": "National Highways Authority of India (NHAI)",
        "pio_designation": "CPIO, NHAI Headquarters",
        "pio_address": "G-5 & 6, Sector 10, Dwarka, New Delhi - 110075",
        "pio_email": None,
        "faa_designation": "Chief General Manager (Admin), NHAI",
        "faa_address": "G-5 & 6, Sector 10, Dwarka, New Delhi - 110075",
        "portal_url": "https://rtionline.gov.in",
        "keywords": "highway nhai road toll construction tender",
    },
    {
        "tier": "central",
        "state_code": None,
        "district": "New Delhi",
        "ministry_or_dept": "Ministry of Railways",
        "public_authority": "Railway Board",
        "pio_designation": "CPIO (RTI Cell), Railway Board",
        "pio_address": "Rail Bhavan, Raisina Road, New Delhi - 110001",
        "pio_email": None,
        "faa_designation": "Executive Director (PG), Railway Board",
        "faa_address": "Rail Bhavan, Raisina Road, New Delhi - 110001",
        "portal_url": "https://rtionline.gov.in",
        "keywords": "railways train ticket refund station recruitment rrb",
    },
    # Hindi (hi) — Uttar Pradesh / Delhi
    {
        "tier": "state",
        "state_code": "UP",
        "district": "Lucknow",
        "ministry_or_dept": "Public Works Department (PWD), Uttar Pradesh",
        "public_authority": "Office of Engineer-in-Chief, UP PWD",
        "pio_designation": "Public Information Officer, UP PWD HQ",
        "pio_address": "Nirman Bhawan, 96 Mahatma Gandhi Marg, Lucknow - 226001",
        "pio_email": None,
        "faa_designation": "Chief Engineer (HQ), UP PWD",
        "faa_address": "Nirman Bhawan, 96 Mahatma Gandhi Marg, Lucknow - 226001",
        "portal_url": "https://rtionline.up.gov.in",
        "keywords": "sadak road pothole pwd uttar pradesh lucknow",
    },
    {
        "tier": "state",
        "state_code": "DL",
        "district": "New Delhi",
        "ministry_or_dept": "Department of Food, Supplies and Consumer Affairs, Delhi",
        "public_authority": "GNCTD Food & Civil Supplies",
        "pio_designation": "PIO (HQ), Food & Supplies Department",
        "pio_address": "K-Block, Vikas Bhawan, I.P. Estate, New Delhi - 110002",
        "pio_email": None,
        "faa_designation": "Additional Commissioner (F&S), GNCTD",
        "faa_address": "K-Block, Vikas Bhawan, I.P. Estate, New Delhi - 110002",
        "portal_url": "https://rtionline.delhi.gov.in",
        "keywords": "ration card pds food supply delhi",
    },
    # Marathi (mr) — Maharashtra
    {
        "tier": "municipal",
        "state_code": "MH",
        "district": "Mumbai",
        "ministry_or_dept": "Brihanmumbai Municipal Corporation (BMC)",
        "public_authority": "BMC Roads & Traffic Department",
        "pio_designation": "PIO, Chief Engineer (Roads & Traffic), BMC",
        "pio_address": "BMC Head Office, Mahapalika Marg, Fort, Mumbai - 400001",
        "pio_email": None,
        "faa_designation": "Deputy Municipal Commissioner (Infra), BMC",
        "faa_address": "BMC Head Office, Mahapalika Marg, Fort, Mumbai - 400001",
        "portal_url": "https://rtionline.maharashtra.gov.in",
        "keywords": "bmc mumbai road water drainage municipal",
    },
    # Tamil (ta) — Tamil Nadu
    {
        "tier": "state",
        "state_code": "TN",
        "district": "Chennai",
        "ministry_or_dept": "Revenue and Disaster Management Department, Tamil Nadu",
        "public_authority": "Commissionerate of Revenue Administration",
        "pio_designation": "PIO, Revenue Administration",
        "pio_address": "Ezhilagam, Chepauk, Chennai - 600005",
        "pio_email": None,
        "faa_designation": "Joint Commissioner (Revenue), Chepauk",
        "faa_address": "Ezhilagam, Chepauk, Chennai - 600005",
        "portal_url": "https://rtionline.tn.gov.in",
        "keywords": "patta chitta land revenue chennai tamil nadu",
    },
    # Telugu (te) — Telangana
    {
        "tier": "municipal",
        "state_code": "TS",
        "district": "Hyderabad",
        "ministry_or_dept": "Greater Hyderabad Municipal Corporation (GHMC)",
        "public_authority": "GHMC Head Office",
        "pio_designation": "PIO, GHMC Central Office",
        "pio_address": "CC Complex, Tank Bund Road, Lower Tank Bund, Hyderabad - 500029",
        "pio_email": None,
        "faa_designation": "Additional Commissioner (Admin), GHMC",
        "faa_address": "CC Complex, Tank Bund Road, Lower Tank Bund, Hyderabad - 500029",
        "portal_url": None,
        "keywords": "ghmc hyderabad municipal property tax road sanitation",
    },
    # Bengali (bn) — West Bengal
    {
        "tier": "municipal",
        "state_code": "WB",
        "district": "Kolkata",
        "ministry_or_dept": "Kolkata Municipal Corporation (KMC)",
        "public_authority": "KMC Central Municipal Office",
        "pio_designation": "PIO, Kolkata Municipal Corporation",
        "pio_address": "5, S.N. Banerjee Road, Kolkata - 700013",
        "pio_email": None,
        "faa_designation": "Municipal Secretary, KMC",
        "faa_address": "5, S.N. Banerjee Road, Kolkata - 700013",
        "portal_url": None,
        "keywords": "kmc kolkata water supply mutation municipal",
    },
    # Kannada (kn) — Karnataka
    {
        "tier": "municipal",
        "state_code": "KA",
        "district": "Bengaluru",
        "ministry_or_dept": "Bruhat Bengaluru Mahanagara Palike (BBMP)",
        "public_authority": "BBMP Head Office",
        "pio_designation": "PIO, BBMP Central Office",
        "pio_address": "N.R. Square, Hudson Circle, Bengaluru - 560002",
        "pio_email": None,
        "faa_designation": "Special Commissioner (Admin), BBMP",
        "faa_address": "N.R. Square, Hudson Circle, Bengaluru - 560002",
        "portal_url": "https://rtionline.karnataka.gov.in",
        "keywords": "bbmp bengaluru khata road garbage municipal",
    },
]


async def seed_pios(session: AsyncSession) -> int:
    """Insert or update curated PIO records idempotently. Returns count of newly inserted rows."""
    inserted = 0
    now = datetime.now(timezone.utc)
    for item in SEED_PIOS:
        stmt = select(PIODirectory).where(
            PIODirectory.tier == item["tier"],
            PIODirectory.state_code == item["state_code"],
            PIODirectory.ministry_or_dept == item["ministry_or_dept"],
            PIODirectory.public_authority == item["public_authority"],
        )
        existing = (await session.execute(stmt)).scalar_one_or_none()
        if existing is None:
            session.add(PIODirectory(**item, verified_at=now))
            inserted += 1
        else:
            for key, value in item.items():
                setattr(existing, key, value)
            existing.verified_at = now
    await session.commit()
    return inserted


async def main() -> None:
    """CLI entrypoint for seeding PIOs."""
    async with AsyncSessionLocal() as session:
        inserted = await seed_pios(session)
        print(f"PIO seed complete: {inserted} inserted, {len(SEED_PIOS)} total curated.")


if __name__ == "__main__":
    asyncio.run(main())
