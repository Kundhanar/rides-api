from tests.conftest import auth_headers


async def test_register_login_and_me(client):
    headers = await auth_headers(client, "Kim@RidesAPI.dev")
    r = await client.get("/users/me", headers=headers)
    assert r.status_code == 200
    assert r.json()["email"] == "kim@ridesapi.dev"  # normalized to lowercase
    assert r.json()["is_admin"] is False


async def test_duplicate_email_rejected(client):
    body = {"email": "dup@ridesapi.dev", "password": "password-123"}
    assert (await client.post("/auth/register", json=body)).status_code == 201
    r = await client.post("/auth/register", json=body)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "conflict"


async def test_short_password_rejected(client):
    r = await client.post("/auth/register", json={"email": "a@ridesapi.dev", "password": "short"})
    assert r.status_code == 422


async def test_wrong_password_and_unknown_user_look_the_same(client):
    await client.post("/auth/register", json={"email": "b@ridesapi.dev", "password": "password-123"})
    wrong = await client.post("/auth/token", data={"username": "b@ridesapi.dev", "password": "nope-nope"})
    unknown = await client.post("/auth/token", data={"username": "x@ridesapi.dev", "password": "nope-nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_protected_route_requires_token(client):
    assert (await client.get("/users/me")).status_code == 401
    r = await client.get("/users/me", headers={"Authorization": "Bearer garbage"})
    assert r.status_code == 401


async def test_request_id_header_echoed(client):
    r = await client.get("/healthz", headers={"X-Request-ID": "abc123"})
    assert r.headers["X-Request-ID"] == "abc123"
