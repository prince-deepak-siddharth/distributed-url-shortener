# Execution Flow

## 1. Entrypoint
The application entrypoint is defined in `app/main.py`, which is launched via Uvicorn in the Docker container. It includes the routing layer `app/api/endpoints.py`.

## 2. Shorten URL Lifecycle (`POST /shorten`)
1. **Client** sends `POST /shorten` with `original_url`.
2. **`endpoints.py`**: Router receives request, validates with Pydantic (`URLCreate`), and calls `shortener.create_short_url()`.
3. **`shortener.py`**: Calls `id_gen.generate()` to get a 64-bit Snowflake ID.
4. **`id_generator.py`**: Generates a lock-safe ID using current timestamp and configured machine/datacenter IDs.
5. **`shortener.py`**: Encodes the 64-bit ID to a Base62 string using `encode_base62()`.
6. **`shortener.py`**: Calls `db.set(alias, original_url)` to persist the mapping.
7. **`repository.py`**: Hashes the alias to find the appropriate shard and saves it.
8. **`shortener.py`**: Calls `cache.set(alias, original_url)` to proactively update Redis.
9. **`endpoints.py`**: Returns the constructed `short_url` to the client.

## 3. Redirect URL Lifecycle (`GET /{alias}`)
1. **Client** navigates to the short URL alias.
2. **`endpoints.py`**: Router receives request and calls `shortener.get_original_url(alias)`.
3. **`shortener.py`**: Attempts `cache.get(alias)`.
4. **`cache.py`**: Checks Redis. If a hit occurs, returns immediately.
5. **`shortener.py`**: On cache miss, attempts `db.get(alias)`.
6. **`repository.py`**: Hashes the alias, finds the shard, and fetches the URL.
7. **`shortener.py`**: If found in DB, calls `cache.set(alias, url)` to populate the cache.
8. **`endpoints.py`**: Receives the original URL and returns a HTTP 307 Redirect. (If None, throws 404).

## AI Generation Log
- Created `/requirements.txt` for dependencies.
- Created `/docker-compose.yml` defining the Nginx, Redis, and FastAPI replica infrastructure.
- Created `/nginx.conf` for round-robin load balancing.
- Created `/Dockerfile` for containerization.
- Created `/locustfile.py` to benchmark 90% reads / 10% writes.
- Created `app/core/config.py` for settings management.
- Created `app/core/id_generator.py` implementing the Twitter Snowflake ID algorithm.
- Created `app/schemas/url.py` for Pydantic validation.
- Created `app/db/cache.py` to interface with Redis.
- Created `app/db/repository.py` to simulate a sharded NoSQL database.
- Created `app/services/shortener.py` incorporating the Base62 encoding and business logic.
- Created `app/api/endpoints.py` maintaining a lightweight routing layer.
- Created `app/main.py` assembling the application.
