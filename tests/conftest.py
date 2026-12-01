"""Test setup: a real Postgres test database, migrated with Alembic once per session.

Tests hit Postgres (not SQLite) on purpose: row locks, partial unique indexes
and CHECK constraints are part of the behavior being tested.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Must be set before the app is imported.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://rides:rides@localhost:5434/rides_test")
os.environ["DB_NULL_POOL"] = "true"
os.environ["RUN_BACKGROUND_JOBS"] = "false"
os.environ["BCRYPT_ROUNDS"] = "4"  # fast hashing in tests

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def migrated_db():
    """Rebuild the schema from migrations, which also tests the migrations."""
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.attributes["configure_logger"] = False

    def migrate():
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")

    # Alembic's async env uses asyncio.run(); a separate thread keeps it away
    # from pytest-asyncio's event loop.
    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(migrate).result()


@pytest.fixture
async def client(migrated_db):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE rides, reservations, stations, users RESTART IDENTITY CASCADE"))


async def auth_headers(client: AsyncClient, email: str, *, admin: bool = False) -> dict:
    password = "password-123"
    r = await client.post("/auth/register", json={"email": email, "password": password})
    assert r.status_code == 201, r.text
    if admin:
        async with engine.begin() as conn:
            await conn.execute(text("UPDATE users SET is_admin = true WHERE email = :e"), {"e": email})
    r = await client.post("/auth/token", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
async def admin(client):
    return await auth_headers(client, "admin@ridesapi.dev", admin=True)


@pytest.fixture
async def rider(client):
    return await auth_headers(client, "rider@ridesapi.dev")


async def make_station(client, admin_headers, *, capacity=10, bikes=5, name="Test Station") -> dict:
    r = await client.post(
        "/stations",
        json={"name": name, "lat": 40.7, "lon": -73.9, "capacity": capacity, "bikes_available": bikes},
        headers=admin_headers,
    )
    assert r.status_code == 201, r.text
    return r.json()


async def get_station(client, station_id: int) -> dict:
    r = await client.get(f"/stations/{station_id}")
    assert r.status_code == 200
    return r.json()
