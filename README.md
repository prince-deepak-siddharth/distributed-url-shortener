# Nano URL

A URL shortener with Google sign-in, per-user link management, click analytics, and immediate link deactivation. The frontend is built with React and Vite. FastAPI runs behind Nginx, MongoDB stores users and links, and Redis handles redirects, click counters, and deletion jobs.

## Features

- Create short links from HTTP or HTTPS URLs and manage multiple links per account.
- Sign in with Google; users can list and delete only their own links.
- See each link's creation date and total opens, plus the total across current links.
- Stop a deleted link immediately with a Redis tombstone while MongoDB cleanup runs in the background.
- Serve API requests through three FastAPI replicas with distinct Snowflake machine IDs.

**Click definition:** One click is one successful request to a short URL that returns a redirect. The server cannot distinguish a mouse click from a pasted URL, bookmark, or automated visit. This application does not track destination-page views.

## Contents

- [Architecture](#architecture)
- [Data model](#data-model)
- [Request flows](#request-flows)
- [Run locally with Docker Compose](#run-locally-with-docker-compose)
- [HTTP API](#http-api)
- [Development and verification](#development-and-verification)
- [Troubleshooting](#troubleshooting)
- [Operational notes](#operational-notes)

## Architecture

```mermaid
flowchart LR
    Browser["Browser"] -->|"Load app :3000"| Frontend["React app<br/>Static Nginx"]
    Browser -->|"API and short links :8000"| Proxy["Nginx load balancer"]
    Browser <-->|"Google sign-in"| Google["Google OAuth / OIDC"]

    subgraph API["FastAPI replicas"]
        Web1["web1<br/>machine ID 1"]
        Web2["web2<br/>machine ID 2"]
        Web3["web3<br/>machine ID 3"]
    end

    Proxy --> Web1
    Proxy --> Web2
    Proxy --> Web3
    Web1 <--> Redis[("Redis<br/>cache, counters, deletion stream")]
    Web2 <--> Redis
    Web3 <--> Redis
    Web1 <--> Mongo[("MongoDB<br/>users and URLs")]
    Web2 <--> Mongo
    Web3 <--> Mongo
    Web1 <-->|"Verify OAuth response"| Google
    Web2 <-->|"Verify OAuth response"| Google
    Web3 <-->|"Verify OAuth response"| Google
    Worker["Background worker"] <--> Redis
    Worker <--> Mongo
```

The browser loads the frontend on port **3000** and calls the API on port **8000**. Nginx distributes API requests across three backend replicas. The replicas share MongoDB, Redis, and a session-signing secret. The worker is a separate service, so it can flush clicks and complete deletions without doing that work in redirect requests.

### What happens on each request

| Action | Synchronous work | Background work |
| --- | --- | --- |
| Create link | Verify session, generate code, insert MongoDB document, cache destination in Redis | None |
| Open short link | Check Redis tombstone and cached destination; increment Redis click counter; read MongoDB only on a cache miss | Batch click counters into MongoDB |
| View dashboard | Read owned links from MongoDB and pending counts and tombstones from Redis | None |
| Delete link | Verify ownership in MongoDB; queue deletion and tombstone the code in Redis; return `204` | Delete MongoDB document and acknowledge the queued job |

## Data model

```mermaid
erDiagram
    USERS ||--o{ URLS : owns
    USERS {
        string _id PK "Google subject ID"
        string email
        string name
        string picture
    }
    URLS {
        string _id PK "Base62 short code"
        string user_id FK "Google subject ID"
        string original_url
        datetime created_at "UTC"
        int clicks
        int redis_clicks_flushed
    }
```

`user_id` is a logical reference to `users._id`; MongoDB does not enforce a foreign key. One user may own any number of URL documents.

| Collection | Field | Meaning |
| --- | --- | --- |
| `users` | `_id` | Google's stable OpenID Connect `sub` value; primary key. |
| `users` | `email`, `name`, `picture` | Profile fields updated at sign-in. |
| `urls` | `_id` | **Primary key:** the Base62 short code encoded from a Snowflake ID. This is the code in `/{code}`. |
| `urls` | `user_id` | Owner's `users._id`. Used in ownership checks and link listing. |
| `urls` | `original_url` | Destination URL. |
| `urls` | `created_at` | Creation timestamp stored as UTC. |
| `urls` | `clicks` | Clicks already applied to MongoDB. |
| `urls` | `redis_clicks_flushed` | Highest Redis click count applied to `clicks`; makes batch retries idempotent. New documents start at `0`. |

MongoDB automatically creates a unique index for each collection's `_id`. The API also creates an index on `urls(user_id ASC, created_at DESC)` for listing a user's links newest first. Older documents that still have a `views` field are migrated on startup: `views` becomes `clicks`.

Example URL document:

```json
{
  "_id": "abc123",
  "user_id": "google-sub-123",
  "original_url": "https://example.com/articles/long-path",
  "created_at": { "$date": "2026-11-29T10:00:00Z" },
  "clicks": 42,
  "redis_clicks_flushed": 42
}
```

### Redis data

| Key | Type | Purpose | Expiration |
| --- | --- | --- | --- |
| `url:{code}` | String | Cached destination for redirects. | 24 hours |
| `deleted:{code}` | String | Tombstone checked before a redirect or cache refill. | None |
| `clicks:{code}` | Integer string | Redis click count awaiting or already included in a batch. | None until link cleanup |
| `dirty_url_clicks` | Set | Codes with clicks for the worker to flush. | None |
| `url_deletions` | Stream | Deletion jobs consumed by the worker group. | Entries removed after acknowledgement |

The dashboard calculates a link's displayed total as:

```text
MongoDB clicks + max(0, Redis clicks - redis_clicks_flushed)
```

Its account total is the sum for **current, non-deleted links**. Deleting a link removes its clicks from that displayed total.

## Request flows

### 1. Google sign-in

The browser starts at `GET /auth/google`. Google sends it back to `GET /auth/google/callback`. Authlib validates the OAuth response and OpenID Connect user information. The API requires a verified email and upserts the user by Google's `sub`. It then creates a one-time code in Redis, valid for 60 seconds, and redirects the browser to the frontend with that code in the URL fragment. The frontend removes the fragment immediately and exchanges the code at `POST /auth/exchange` for an opaque Redis-backed bearer token, valid for seven days. It keeps the token in tab-scoped `sessionStorage` and sends it with protected API calls. Logout removes the Redis session. Redis stores only SHA-256 hashes of codes and tokens as key names. The signed cookie remains in use for Authlib's OAuth state and same-site API clients; cross-site dashboard calls use the bearer token.

### 2. Create a short link

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI
    participant ID as Snowflake generator
    participant Mongo as MongoDB
    participant Redis
    User->>API: POST /shorten {original_url}
    API->>API: Validate session and URL
    API->>ID: Generate ID
    ID-->>API: Timestamp + machine + sequence
    API->>API: Encode ID as Base62 code
    API->>Mongo: Insert urls document (_id = code)
    alt Duplicate _id
        Mongo-->>API: DuplicateKeyError
        API->>ID: Generate another ID (up to 5 attempts)
    end
    API->>Redis: Cache url:{code}
    API-->>User: 200 {short_url, original_url}
```

Snowflake uses a 41-bit timestamp, 5-bit datacenter ID, 5-bit machine ID, and 12-bit per-millisecond sequence, with a custom epoch of 1 January 2021. A lock inside each process assigns distinct sequence values to requests generated in the same millisecond. If all 4,096 sequence values are used, the generator waits for the next millisecond. Replicas must have different machine IDs within a datacenter. MongoDB's unique `_id` index is the final collision guard; the API retries a duplicate insert with a new ID up to five times, then returns `503`. A clock moving backwards causes ID generation to fail rather than risk reuse.

### 3. Redirect and count a click

```mermaid
sequenceDiagram
    actor Visitor
    participant API as FastAPI
    participant Redis
    participant Mongo as MongoDB
    participant Worker
    Visitor->>API: GET /{code}
    API->>Redis: Check tombstone, get cached URL, increment clicks
    alt Tombstone exists
        Redis-->>API: Deleted
        API-->>Visitor: 404 URL not found
    else Cache hit
        Redis-->>API: Destination and recorded click
        API-->>Visitor: 307 redirect
    else Cache miss
        Redis-->>API: No destination
        API->>Mongo: Find URL by _id
        Mongo-->>API: Destination or no record
        API->>Redis: Cache destination only if not tombstoned
        API->>Redis: Read destination and count click
        API-->>Visitor: 307 or 404
    end
    Worker->>Redis: Read dirty counters (up to 100 codes per batch)
    Worker->>Mongo: Apply only counts beyond saved checkpoint
    Worker->>Redis: Clear dirty marker if no newer clicks arrived
```

Redis runs the cached lookup and increment in one Lua script. MongoDB is not written for every popular-link redirect. The worker uses MongoDB bulk writes and a per-link checkpoint so replaying a batch cannot double-count clicks. The dashboard includes clicks that have not been flushed yet.

### 4. Delete a link

```mermaid
sequenceDiagram
    actor Owner
    participant API as FastAPI
    participant Mongo as MongoDB
    participant Redis
    participant Worker
    Owner->>API: DELETE /api/links/{code}
    API->>Mongo: Verify _id and user_id
    API->>Redis: Queue job, write tombstone, remove cached URL
    Redis-->>API: Accepted
    API-->>Owner: 204 No Content
    Note over Redis,Worker: New redirect requests now return 404
    Worker->>Redis: Read job (or reclaim unacknowledged job)
    Worker->>Mongo: Delete URL document for owner
    Worker->>Redis: Remove counter, acknowledge and remove job
```

The Redis operations run in one Lua script, so another request cannot interleave between queueing and tombstoning. The worker retries unacknowledged jobs after 30 seconds. MongoDB deletion is idempotent. While a job is pending, the dashboard hides the tombstoned link even if its MongoDB document is still present.

## Run locally with Docker Compose

### Prerequisites

- Docker Engine and Docker Compose.
- A Google Cloud OAuth **Web application** client and consent screen.

### Configure Google OAuth

In Google Cloud Console, set:

- **Authorized redirect URI:** `http://localhost:8000/auth/google/callback`
- **Authorized JavaScript origin:** `http://localhost:3000`
- If the consent screen is in testing mode, add your Google account as a test user.

### Configure and start

```bash
cp .env.example .env
openssl rand -hex 32  # Put the output in SESSION_SECRET in .env
```

Edit the root `.env` file and set `SESSION_SECRET`, `GOOGLE_CLIENT_ID`, and `GOOGLE_CLIENT_SECRET`. The example file points to the MongoDB and Redis containers included in Compose. Do not commit `.env` or share connection strings and passwords.

```bash
docker compose up --build -d
docker compose ps
```

Open the frontend at **http://localhost:3000**. The API and short links use **http://localhost:8000**; FastAPI's interactive API documentation is at **http://localhost:8000/docs**.

```bash
docker compose logs -f web1 web2 web3 worker
docker compose down
```

`docker compose down` stops the stack and preserves the MongoDB and Redis volumes. `docker compose down -v` removes those volumes and their local data.

### Environment variables

| Variable | Purpose | Local example |
| --- | --- | --- |
| `MONGODB_URI` | MongoDB connection URI; Atlas URIs are supported. | `mongodb://mongo:27017` |
| `MONGODB_DATABASE` | MongoDB database name. | `url_shortener` |
| `REDIS_URL` | Redis URI; use `rediss://` for hosted TLS endpoints. | `redis://redis:6379/0` |
| `SESSION_SECRET` | Shared key used to sign session cookies; required by Compose. | Generate with `openssl rand -hex 32` |
| `GOOGLE_CLIENT_ID` | Google OAuth web client ID. | From Google Cloud Console |
| `GOOGLE_CLIENT_SECRET` | Google OAuth web client secret. | From Google Cloud Console |
| `GOOGLE_REDIRECT_URI` | Callback registered with Google. | `http://localhost:8000/auth/google/callback` |
| `FRONTEND_URL` | Frontend origin for CORS and post-login redirect. | `http://localhost:3000` |
| `VITE_API_BASE` | API origin embedded in the built frontend. | `http://localhost:8000` |
| `BASE_URL` | Prefix returned for short links; include the trailing slash. | `http://localhost:8000/` |
| `COOKIE_SECURE` | Set `true` when the API is served over HTTPS. | `false` locally |
| `DATACENTER_ID`, `MACHINE_ID` | Snowflake IDs from `0` to `31`. Compose hardcodes machine IDs `1`, `2`, and `3` and uses datacenter ID `1` by default; change Compose to use other values. | `1` |

To use MongoDB Atlas, replace `MONGODB_URI` with its connection string and configure Atlas network access for the machine running Compose. The Atlas database username and password belong in that URI; URL-encode special characters in the password. `SESSION_SECRET` is unrelated to the MongoDB password. To use a hosted Redis service, replace `REDIS_URL` with its `redis://` or `rediss://` URI. Compose still starts its local MongoDB and Redis containers when external services are configured, but the API and worker use the URIs from `.env`.

For a public deployment, set `BASE_URL`, `FRONTEND_URL`, `VITE_API_BASE`, and `GOOGLE_REDIRECT_URI` to your public addresses, register the public callback with Google, and set `COOKIE_SECURE=true`. The current session cookie uses `SameSite=Lax`; serve the frontend and API on the same site for browser sessions to work as configured.

## HTTP API

Protected routes accept either the signed session cookie or a Redis-backed bearer token. Public redirects need neither.

| Method and route | Access | Behavior |
| --- | --- | --- |
| `GET /auth/google` | Public | Start Google sign-in. |
| `GET /auth/google/callback` | OAuth callback | Verify Google response, save user, create one-time login code, redirect to frontend. |
| `POST /auth/exchange` | One-time code | Consume login code and return a bearer token. |
| `GET /auth/me` | Signed in | Return current user profile. |
| `POST /auth/logout` | Any session | Revoke bearer token and clear session cookie. |
| `POST /shorten` | Signed in | Create a link from `{"original_url":"https://example.com"}`. Returns `200` with `short_url` and `original_url`. |
| `GET /api/links` | Signed in | List active links owned by the user, including `alias`, `short_url`, `original_url`, `created_at`, and current `clicks`. |
| `GET /api/links/{code}` | Owner | Return one owned link and its analytics. |
| `DELETE /api/links/{code}` | Owner | Deactivate link and queue database deletion; returns `204`. |
| `GET /{code}` | Public | Redirect with `307`; return `404` for unknown or deleted codes. |

Protected routes return `401` without a valid session. Link detail and deletion return `404` for an unknown, deleted, or unowned code. Invalid URLs return `422`. If five generated codes collide with existing primary keys, creation returns `503` so the client can retry later.

## Development and verification

```bash
# Frontend
cd frontend
npm ci
npm run build
npm run lint
```

```bash
# Backend tests (from the repository root)
python -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt
PYTHONPATH=backend python -m unittest discover -s backend/tests -v
```

The backend tests cover collision retries, retry exhaustion, non-duplicate database errors, one-time login exchange, bearer authentication, and logout revocation. The frontend has build and lint checks. For load testing, `backend/locustfile.py` uses a 90% redirect / 10% create task mix. It requires `LOCUST_SESSION_COOKIE` from a signed-in test account; run it against a test environment because it creates real links and click counts.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Google shows `redirect_uri_mismatch` | Register the exact `GOOGLE_REDIRECT_URI` in the Google OAuth web client. The local callback is `http://localhost:8000/auth/google/callback`. |
| Sign-in returns `503` | Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, then recreate the API containers. |
| Protected API returns `401` | Sign in again. For a public deployment, verify `FRONTEND_URL` exactly matches the frontend origin, `VITE_API_BASE` points to the API, Redis is shared by API instances, and the browser sends an `Authorization: Bearer` header. |
| API replicas do not start because MongoDB cannot be reached | Check `MONGODB_URI`, database credentials, Atlas network access, and `docker compose logs web1`. |
| Redirects fail because Redis cannot be reached | Check `REDIS_URL` and TLS scheme (`rediss://` for TLS). The Redis service must support Lua scripts, Streams, and `GETDEL` (Redis 6.2 or newer). |
| API returns `502` after rebuilding backend containers | Restart Nginx with `docker compose restart nginx` so it resolves the new backend container addresses. |
| A deleted short code returns `404` | This is expected: the Redis tombstone blocks redirects immediately. |
| Click totals stop persisting or MongoDB documents remain after deletion | Check that the `worker` service is running and inspect `docker compose logs worker`. |

## Operational notes

- **Redis durability matters.** The local container uses append-only persistence and a Docker volume. Hosted Redis must preserve tombstones, deletion-stream entries, and click counters. If Redis loses those records, unflushed clicks can be lost and a queued deletion may need manual recovery. Restore Redis before serving traffic after a data loss.
- **MongoDB is the durable record store.** Cache hits avoid MongoDB reads on redirects, but cache misses, authentication, ownership checks, and dashboard reads still access MongoDB.
- **The worker must be running.** Links deactivate immediately through Redis, but MongoDB deletion and count flushing wait for the worker. Check `docker compose logs worker` if counts stop persisting or deleted documents remain.
- **Scaling needs unique Snowflake IDs.** Every simultaneously running backend process in a datacenter needs a distinct machine ID. Merely duplicating a Compose web service without assigning a new ID can cause collisions; MongoDB will reject duplicates and the API will retry only five times.
- **Requests can be counted without a human click.** Browsers, previews, bots, and repeated requests to `/{code}` all count if the redirect succeeds. No rate limiting or bot filtering is implemented.

## Project layout

```text
backend/app/api/             Authentication, link API, and redirects
backend/app/core/            Configuration and Snowflake generator
backend/app/db/              MongoDB repository and Redis operations
backend/app/services/        Short-code creation and lookup
backend/app/workers/         Click flushing and deletion worker
backend/tests/               Backend tests
frontend/src/                React dashboard
docker-compose.yml           Local services and deployment wiring
```
