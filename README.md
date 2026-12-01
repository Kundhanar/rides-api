# Bike-share Rides API

A production-style REST API for a bike-share service, built with **FastAPI** and **PostgreSQL**.
Riders sign up, reserve a bike, unlock it, ride, and dock it at any station with free docks.
They're charged by the minute. The interesting part is correctness under concurrency: two
people can't get the last bike, a bike can't be docked at a full station, and retries
never double-charge.

**Stack:** Python 3.12 · FastAPI · SQLAlchemy 2.0 (async) · PostgreSQL · Alembic · Pydantic v2 ·
JWT auth · pytest · Docker · GitHub Actions

## Quick start

```bash
make up      # Postgres + API with live reload
make seed    # admin user + 8 sample stations
make test    # full test suite against a separate test database
```

Open **http://localhost:8000/docs** for interactive API docs. Click **Authorize** and log
in with `admin@ridesapi.dev` / `admin-password-123`, or register your own user.

### Try a ride from the terminal

```bash
# Register and log in
curl -s -X POST localhost:8000/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"me@ridesapi.dev","password":"password-123"}'
TOKEN=$(curl -s -X POST localhost:8000/auth/token \
  -d 'username=me@ridesapi.dev&password=password-123' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

# Find stations with bikes, reserve one, ride, and dock somewhere else
curl -s 'localhost:8000/stations?min_bikes=1' | python3 -m json.tool
curl -s -X POST localhost:8000/reservations -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"station_id":1}'
curl -s -X POST localhost:8000/rides -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{}'
curl -s -X POST localhost:8000/rides/1/end -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"station_id":2}'
```

## API

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/auth/register` | – | Create an account |
| POST | `/auth/token` | – | Log in (OAuth2 password flow) → JWT |
| GET | `/users/me` | user | Current user |
| GET | `/stations` | – | List stations (pagination, `min_bikes` filter) |
| GET | `/stations/{id}` | – | Station detail incl. free docks |
| POST / PATCH | `/stations`, `/stations/{id}` | admin | Manage stations |
| POST | `/reservations` | user | Hold a bike for 10 minutes |
| GET | `/reservations/active` | user | Your current reservation |
| DELETE | `/reservations/{id}` | user | Cancel and release the bike |
| POST | `/rides` | user | Unlock a bike (uses your reservation if any) |
| POST | `/rides/{id}/end` | user | Dock and get charged (safe to retry) |
| GET | `/rides`, `/rides/{id}` | user | Ride history |
| GET | `/healthz`, `/readyz` | – | Liveness and readiness (DB check) |

Errors share one shape: `{"error": {"code": "conflict", "detail": "No bikes available at this station"}}`.

## Project structure

```
app/
  main.py            app factory, lifespan (background job), middleware, error handler
  config.py          settings from environment variables
  db.py              async engine + session per request
  models.py          SQLAlchemy models, constraints and partial indexes
  schemas.py         Pydantic request/response models
  security.py        bcrypt hashing + JWT
  deps.py            auth dependencies (current user, admin)
  routers/           thin HTTP layer
  services/          business logic: inventory, reservations, rides, pricing
  jobs.py            reservation-expiry background loop
alembic/             database migrations
tests/               33 tests against real Postgres, including a concurrency race
```

## Design decisions (interview talking points)

**1. No overbooking, without application locks.** Every inventory change is one conditional
statement: `UPDATE stations SET bikes_available = bikes_available - 1 WHERE id = :id AND
bikes_available > 0 RETURNING id`. Postgres checks and changes the row under a row lock, so
concurrent requests are serialized and only one can take the last bike. The test
`test_concurrent_reservations_never_overbook` fires 10 simultaneous reservations at a
station with 3 bikes: exactly 3 succeed.

**2. Invariants live in the database.** A CHECK constraint guarantees
`bikes_available + bikes_reserved <= capacity`. Partial unique indexes guarantee one active
reservation and one ride in progress per user, even if application code has a bug.
Constraint violations are translated into clean `409 Conflict` responses.

**3. Reserved bikes still use docks.** Inventory tracks `bikes_available` and
`bikes_reserved` separately, so docking checks the real number of free docks.

**4. Idempotent ride ending.** If a phone loses signal after docking and the app retries
`POST /rides/{id}/end`, it gets the same response back. The bike isn't docked twice and the
rider isn't charged twice.

**5. Reservation expiry that's safe to scale.** A background loop expires overdue
reservations and returns their bikes in **one SQL statement** (data-modifying CTEs). Running
the API on several instances is safe because each row is updated once. A ride started just
as a reservation expires is handled with `SELECT ... FOR UPDATE`.

**6. Money as integers.** Prices are stored in cents with integer ceiling division, so
there are no floating-point rounding errors.

**7. Security basics done right.** bcrypt hashing; short-lived JWTs that require `exp` and
`sub`; the same error and similar timing for "unknown email" and "wrong password", so
logins don't reveal which emails exist; riders can only see their own rides (404, not 403).

**8. Layered code.** Routers handle HTTP only; services hold business rules; the database
enforces invariants. Business logic can be tested without HTTP.

**9. Real tests.** Tests run against real Postgres, because row locks, partial indexes and
constraints are the behavior under test. The schema is built by running the Alembic
migrations, so migrations are tested too. CI runs lint and tests on every push.

**10. Operability.** Every response carries an `X-Request-ID` (passed through or generated)
that appears in the access log. Separate liveness and readiness endpoints are ready for
Kubernetes or Cloud Run health checks.

## What I'd add next

- Rate limiting on login (e.g. Redis token bucket)
- Refresh tokens and logout (token revocation list)
- Payments via a provider webhook, with idempotency keys
- Feed live station data from the companion
  [bike-share data platform](https://github.com/kundhanar/bikeshare-data-platform) project
- Deploy to Cloud Run with Cloud SQL, plus OpenTelemetry tracing
