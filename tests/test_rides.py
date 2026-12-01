from sqlalchemy import text

from app.db import engine
from tests.conftest import get_station, make_station


async def test_full_ride_without_reservation(client, admin, rider):
    a = await make_station(client, admin, capacity=10, bikes=5, name="A")
    b = await make_station(client, admin, capacity=10, bikes=5, name="B")

    r = await client.post("/rides", json={"station_id": a["id"]}, headers=rider)
    assert r.status_code == 201
    ride = r.json()
    assert ride["status"] == "in_progress"
    assert (await get_station(client, a["id"]))["bikes_available"] == 4

    # Pretend the ride took 10.5 minutes.
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE rides SET started_at = now() - interval '630 seconds' WHERE id = :id"),
            {"id": ride["id"]},
        )

    r = await client.post(f"/rides/{ride['id']}/end", json={"station_id": b["id"]}, headers=rider)
    assert r.status_code == 200
    done = r.json()
    assert done["status"] == "completed"
    assert 630 <= done["duration_seconds"] < 640
    assert done["cost_cents"] == 100 + 11 * 25  # unlock + 11 started minutes
    assert (await get_station(client, b["id"]))["bikes_available"] == 6


async def test_ride_uses_active_reservation(client, admin, rider):
    s = await make_station(client, admin, bikes=2)
    res = (await client.post("/reservations", json={"station_id": s["id"]}, headers=rider)).json()

    r = await client.post("/rides", json={}, headers=rider)
    assert r.status_code == 201
    assert r.json()["reservation_id"] == res["id"]
    st = await get_station(client, s["id"])
    assert (st["bikes_available"], st["bikes_reserved"]) == (1, 0)
    assert (await client.get("/reservations/active", headers=rider)).json() is None


async def test_station_required_without_reservation(client, rider):
    r = await client.post("/rides", json={}, headers=rider)
    assert r.status_code == 400


async def test_only_one_ride_at_a_time(client, admin, rider):
    s = await make_station(client, admin, bikes=5)
    assert (await client.post("/rides", json={"station_id": s["id"]}, headers=rider)).status_code == 201
    assert (await client.post("/rides", json={"station_id": s["id"]}, headers=rider)).status_code == 409
    assert (await get_station(client, s["id"]))["bikes_available"] == 4


async def test_cannot_dock_at_full_station(client, admin, rider):
    a = await make_station(client, admin, capacity=5, bikes=5, name="A")
    full = await make_station(client, admin, capacity=2, bikes=2, name="Full")
    ride = (await client.post("/rides", json={"station_id": a["id"]}, headers=rider)).json()

    r = await client.post(f"/rides/{ride['id']}/end", json={"station_id": full["id"]}, headers=rider)
    assert r.status_code == 409
    r = await client.post(f"/rides/{ride['id']}/end", json={"station_id": a["id"]}, headers=rider)
    assert r.status_code == 200


async def test_ending_a_ride_is_idempotent(client, admin, rider):
    s = await make_station(client, admin, capacity=10, bikes=5)
    ride = (await client.post("/rides", json={"station_id": s["id"]}, headers=rider)).json()
    url = f"/rides/{ride['id']}/end"

    first = await client.post(url, json={"station_id": s["id"]}, headers=rider)
    retry = await client.post(url, json={"station_id": s["id"]}, headers=rider)
    assert first.status_code == retry.status_code == 200
    assert first.json() == retry.json()
    assert (await get_station(client, s["id"]))["bikes_available"] == 5  # docked once, not twice

    other = await client.post(url, json={"station_id": 999}, headers=rider)
    assert other.status_code == 409


async def test_riders_cannot_see_each_others_rides(client, admin, rider):
    from tests.conftest import auth_headers

    s = await make_station(client, admin, bikes=5)
    ride = (await client.post("/rides", json={"station_id": s["id"]}, headers=rider)).json()
    other = await auth_headers(client, "other@ridesapi.dev")
    assert (await client.get(f"/rides/{ride['id']}", headers=other)).status_code == 404
    assert (await client.get("/rides", headers=other)).json()["total"] == 0
    assert (await client.get("/rides", headers=rider)).json()["total"] == 1
