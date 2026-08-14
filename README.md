# Users API

A user management service built with FastAPI: registration, email verification, JWT authentication with refresh token rotation, roles, and a scheduled cleanup job for abandoned sign-ups.

## Running it

```bash
cp .env.example .env
docker compose up --build
```

That's it. The API is on http://localhost:8000, Swagger UI on http://localhost:8000/docs.

An administrator account is created on first startup from `FIRST_ADMIN_EMAIL` and `FIRST_ADMIN_PASSWORD`, so you can log in and try the admin-only endpoints straight away without touching the database. The defaults in `.env.example` are `admin@example.com` / `AdminPassw0rd!`.

Verification codes are not emailed anywhere in development. They are written to the application log, so after signing up run `docker compose logs api | grep notification` and you'll find the code.

### Working on it locally

Running the whole stack in Docker on every edit gets tedious. I usually keep the infrastructure in containers and the app on the host:

```bash
docker compose up -d db redis
python -m uvicorn app.main:app --reload
```

For this to work `POSTGRES_HOST` must be `localhost` in your `.env`. Inside Compose it gets overridden to `db` in the service definition, so the same file works for both.

Other useful commands:

```bash
python -m alembic upgrade head       # apply migrations
python -m alembic downgrade base     # roll everything back
python -m ruff check app/            # lint
python -m pytest                     # tests
```

## Configuration

| Variable | What it does | Default |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | Database credentials. No defaults on purpose: the app fails on startup if they're missing rather than silently connecting somewhere unexpected. | required |
| `POSTGRES_HOST` / `POSTGRES_PORT` | Where the database lives. | `db` / `5432` |
| `POSTGRES_EXTERNAL_PORT` | Host port for Postgres. Change it if 5432 is already taken on your machine. | `5432` |
| `DATABASE_URL` | Full connection string. If set, it wins over the parts above. Useful on platforms that hand you one. | unset |
| `JWT_SECRET` | Signing key. Generate with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. | required |
| `ACCESS_TOKEN_TTL` / `REFRESH_TOKEN_TTL` | Token lifetimes in seconds. | 900 / 604800 |
| `VERIFICATION_CODE_TTL` | How long a verification code stays valid, in seconds. | 900 |
| `UNVERIFIED_USER_TTL_DAYS` | How long an unverified account survives before cleanup removes it. | 2 |
| `REDIS_URL` | Celery broker and result backend. | `redis://redis:6379/0` |
| `NOTIFICATION_BACKEND` | Which sender to use. Only `console` is implemented. | `console` |
| `FIRST_ADMIN_EMAIL` / `FIRST_ADMIN_PASSWORD` | Bootstrap admin. Leave unset in production. | unset |
| `DEBUG` | Verbose logging. | `false` |

## Endpoints

Everything lives under `/api/v1`. The task description lists paths without a version prefix, but versioning an API costs nothing on day one and is painful to retrofit later, so I added it.

| Method | Path | Who | |
|---|---|---|---|
| POST | `/auth/signup` | anyone | Register. Returns the user, not tokens: you have to verify first. |
| POST | `/auth/verify` | anyone | Confirm an email with the code from signup. |
| POST | `/auth/login` | anyone | Exchange credentials for an access + refresh pair. |
| POST | `/auth/refresh` | anyone | Rotate a refresh token. |
| GET | `/me` | any logged-in user | Your own profile. |
| GET | `/users` | admin | Paginated list. Supports `limit`, `offset`, `role`, `is_verified`. |
| GET | `/users/{id}` | admin | One user. |
| PATCH | `/users/{id}` | self or admin | Partial update. See below. |
| DELETE | `/users/{id}` | admin | Deactivate a user and kill their sessions. |
| GET | `/health` | anyone | Liveness plus a database round trip. |

## How the main flows work

**Signing up.** The account is created unverified, and a six digit code is generated in the same transaction. Only a SHA-256 hash of the code goes into the database, never the code itself. The notification is sent after the commit, not before: if delivery fails you still have a recoverable account and can ask for a new code, whereas sending first could deliver a code for a user that was never saved.

**Verifying.** Every way this can fail (no such email, wrong code, expired code, too many attempts) returns exactly the same 400. Distinguishing them would turn the endpoint into a way to find out which addresses are registered. Failed attempts are counted and capped at five, and the counter increments even for expired codes, otherwise you could just wait one out and then brute force freely.

**Logging in.** Wrong password, unknown email, and a deactivated account all return the same 401. When the email doesn't exist we still run a password check against a dummy hash, because Argon2 takes tens of milliseconds and skipping it would make "no such user" measurably faster to answer. Only "your email isn't verified" gets its own response, since that one the user actually needs to act on.

**Refreshing.** Refresh tokens rotate: using one revokes it and issues a new pair. If a token that's already revoked shows up, that means it exists in two places at once, so every active token for that user gets revoked and they have to log in again. Only the token's `jti` is stored, not the token, which is enough to answer "is this revoked" without keeping anything sensitive around.

## Automatic cleanup

Accounts that never get verified are deleted after `UNVERIFIED_USER_TTL_DAYS`. A Celery beat schedule queues the job hourly, which is precise enough for a two day deadline. Verification codes and refresh tokens belonging to the deleted user go with it through `ON DELETE CASCADE`.

These are abandoned registrations with no history worth keeping, so unlike `DELETE /users/{id}` this is a real delete. It also frees the email address for someone who genuinely wants it.

To watch it work without waiting an hour:

```bash
# age an unverified user past the cutoff
docker compose exec db psql -U postgres -d users \
  -c "UPDATE users SET created_at = now() - interval '3 days' WHERE is_verified = false;"

# run the job now
docker compose exec worker python -c "
from app.workers.tasks import purge_unverified_users
print(purge_unverified_users.delay().get(timeout=15))
"
```

## Layout

```
app/
├── core/          config, security primitives, domain exceptions, enums
├── db/            engine and session, declarative base, migrations, admin bootstrap
├── api/           the versioned router everything hangs off
├── modules/
│   ├── auth/      signup, verification, login, token rotation, auth dependencies
│   └── users/     profile reads, listing, updates, deactivation
├── notifications/ sender interface plus the console implementation
└── workers/       Celery app and the cleanup task
```

Each module is the same five files: `router`, `service`, `repository`, `models`, `schemas`. Dependencies only ever point one way. The router talks to the service, the service talks to the repository, the repository talks to SQLAlchemy. Nothing points back up, which is why you won't find `HTTPException` anywhere below the router layer or a `select()` above the repository layer.

Where the two split matters most is error handling. `repository.get_by_id` returns `None` when there's no row, because that's a fact about the database. `service.get_by_id` raises `UserNotFound`, because deciding that a missing row is a 404 is a decision about the application. The exception carries its own status code and error code, and a single handler in `main.py` turns it into `{"error": {"code": ..., "message": ...}}`. That's how every error in the API comes out, including the ones raised deep in a service.

Repositories never commit, only flush. The service owns the transaction, which is what lets signup create a user and a verification code atomically, and lets `DELETE /users/{id}` deactivate an account and revoke its tokens without a window in between where the deleted user could still refresh their way back in.

`auth` imports from `users`, never the other way round, with one deliberate exception: `UserService` uses `AuthRepository` to revoke tokens on deletion. Splitting that across two services would have split the transaction too, which seemed like the worse trade.

