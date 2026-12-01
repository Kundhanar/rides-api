import asyncio

from sqlalchemy import text

from app.db import SessionLocal, engine
from app.services.reservations import expire_reservations
from tests.conftest import auth_headers, get_station, make_station


async def test_reserve_and_cancel_moves_inventory(client, admin, rider):
    s = await make_station(client, admin, capacity=10, bikes=2)

    r = await client.post("/reservations", json={"station_id": s["id"]}, headers=rider)
    assert r.status_code == 201
    res = r.json()
    st = await get_station(client, s["id"])
    assert (st["bikes_available"], st["bikes_reserved"], st["docks_available"]) == (1, 1, 8)

    r = await client.delete(f"/reservations/{res['id']}", headers=rider)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    st = await get_station(client, s["id"])
    assert (st["bikes_available"], st["bikes_reserved"]) == (2, 0)

    # Cancelling twice is a conflict, not a second release of the bike.
    assert (await client.delete(f"/reservations/{res['id']}", headers=rider)).status_code == 409


async def test_one_active_reservation_per_user(client, admin, rider):
    s = await make_station(client, admin, bikes=5)
    body = {"station_id": s["id"]}
    assert (await client.post("/reservations", json=body, headers=rider)).status_code == 201
    r = await client.post("/reservations", json=body, headers=rider)
    assert r.status_code == 409
    # The failed attempt must not have taken a second bike.
    assert (await get_station(client, s["id"]))["bikes_available"] == 4


async def test_empty_station_cannot_be_reserved(client, admin, rider):
    s = await make_station(client, admin, bikes=0)
    r = await client.post("/reservations", json={"station_id": s["id"]}, headers=rider)
    assert r.status_code == 409


async def test_concurrent_reservations_never_overbook(client, admin):
    """10 riders race for 3 bikes: exactly 3 win, and inventory stays consistent."""
    s = await make_station(client, admin, capacity=10, bikes=3)
    riders = [await auth_headers(client, f"racer{i}@ridesapi.dev") for i in range(10)]

    responses = await asyncio.gather(
        *(client.post("/reservations", json={"station_id": s["id"]}, headers=h) for h in riders)
    )
    codes = [r.status_code for r in responses]
    assert codes.count(201) == 3
    assert codes.count(409) == 7

    st = await get_station(client, s["id"])
    assert (st["bikes_available"], st["bikes_reserved"]) == (0, 3)


async def test_expiry_job_returns_bikes(client, admin, rider):
    s = await make_station(client, admin, bikes=3)
    await client.post("/reservations", json={"station_id": s["id"]}, headers=rider)

    async with engine.begin() as conn:
        await conn.execute(text("UPDATE reservations SET expires_at = now() - interval '1 minute'"))

    async with SessionLocal() as session:
        assert await expire_reservations(session) == 1
        await session.commit()
        assert await expire_reservations(session) == 0  # nothing left to expire

    st = await get_station(client, s["id"])
    assert (st["bikes_available"], st["bikes_reserved"]) == (3, 0)
    assert (await client.get("/reservations/active", headers=rider)).json() is None
