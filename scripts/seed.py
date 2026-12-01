"""Create an admin user and a few sample stations. Safe to run more than once.

Usage: python -m scripts.seed
"""

import asyncio

from sqlalchemy import func, select

from app.db import SessionLocal, engine
from app.models import Station, User
from app.security import hash_password

ADMIN_EMAIL = "admin@ridesapi.dev"
ADMIN_PASSWORD = "admin-password-123"

# name, lat, lon, capacity, bikes
SAMPLE_STATIONS = [
    ("W 21 St & 6 Ave", 40.7417, -73.9942, 30, 12),
    ("Broadway & E 14 St", 40.7345, -73.9907, 40, 25),
    ("Central Park S & 6 Ave", 40.7660, -73.9762, 45, 3),
    ("Pier 40 - Hudson River Park", 40.7277, -74.0112, 35, 30),
    ("E 17 St & Broadway", 40.7373, -73.9900, 27, 0),
    ("West St & Chambers St", 40.7175, -74.0132, 31, 18),
    ("Grand Army Plaza & Central Park S", 40.7644, -73.9737, 50, 41),
    ("1 Ave & E 68 St", 40.7650, -73.9584, 39, 9),
]


async def main() -> None:
    async with SessionLocal() as session:
        if not await session.scalar(select(User).where(User.email == ADMIN_EMAIL)):
            session.add(User(email=ADMIN_EMAIL, hashed_password=hash_password(ADMIN_PASSWORD), is_admin=True))
            print(f"Created admin {ADMIN_EMAIL} / {ADMIN_PASSWORD}")

        if not await session.scalar(select(func.count(Station.id))):
            session.add_all(
                Station(name=n, lat=la, lon=lo, capacity=c, bikes_available=b, bikes_reserved=0)
                for n, la, lo, c, b in SAMPLE_STATIONS
            )
            print(f"Created {len(SAMPLE_STATIONS)} stations")

        await session.commit()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
