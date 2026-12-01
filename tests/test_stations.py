from tests.conftest import make_station


async def test_only_admins_can_create_stations(client, admin, rider):
    body = {"name": "X", "lat": 40.7, "lon": -73.9, "capacity": 10, "bikes_available": 5}
    assert (await client.post("/stations", json=body, headers=rider)).status_code == 403
    assert (await client.post("/stations", json=body)).status_code == 401
    r = await client.post("/stations", json=body, headers=admin)
    assert r.status_code == 201
    assert r.json()["docks_available"] == 5


async def test_bikes_cannot_exceed_capacity(client, admin):
    body = {"name": "X", "lat": 40.7, "lon": -73.9, "capacity": 5, "bikes_available": 6}
    assert (await client.post("/stations", json=body, headers=admin)).status_code == 422


async def test_list_pagination_and_filter(client, admin):
    for i in range(5):
        await make_station(client, admin, bikes=i, name=f"S{i}")
    r = await client.get("/stations", params={"limit": 2, "offset": 0})
    page = r.json()
    assert page["total"] == 5 and len(page["items"]) == 2

    r = await client.get("/stations", params={"min_bikes": 3})
    assert [s["name"] for s in r.json()["items"]] == ["S3", "S4"]


async def test_patch_respects_inventory_constraint(client, admin):
    s = await make_station(client, admin, capacity=10, bikes=5)
    r = await client.patch(f"/stations/{s['id']}", json={"capacity": 3}, headers=admin)
    assert r.status_code == 409  # 5 bikes won't fit in 3 docks
    r = await client.patch(f"/stations/{s['id']}", json={"capacity": 8}, headers=admin)
    assert r.status_code == 200 and r.json()["docks_available"] == 3


async def test_unknown_station_is_404(client):
    r = await client.get("/stations/999")
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "not_found", "detail": "Station 999 not found"}}
