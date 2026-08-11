# Distributed URL Shortener

A highly scalable, production-ready distributed URL shortener built with a **React (Vite) Frontend** and a **FastAPI, Redis, Nginx, and Docker Backend**. 

This project demonstrates advanced distributed system concepts including lock-free ID generation, read-through caching, horizontal scaling, and a seamless decoupled frontend-backend architecture.

## Key Features

- **Premium User Interface**: A lightning-fast, modern React SPA (Single Page Application) built with Vite, featuring dark-mode glassmorphism and smooth micro-animations.
- **Distributed ID Generation**: Implements a Twitter Snowflake algorithm (64-bit integers) to generate collision-free IDs across multiple backend replicas without relying on database auto-increment locks.
- **Base62 Encoding**: Compresses the 64-bit Snowflake ID into a highly compact, URL-safe string.
- **Application-Level Database Sharding**: Simulates a sharded NoSQL environment using in-memory dictionaries, demonstrating consistent hashing and modulo routing for massive scale.
- **Read-Through Caching**: Utilizes Redis to serve read-heavy redirect traffic (90% reads) with microsecond latency, protecting the underlying database.
- **Horizontal Scaling & Load Balancing**: Deployed via Docker Compose with an Nginx reverse proxy using a Round-Robin algorithm to balance traffic across multiple stateless FastAPI replicas.

---

## High-Level Design (HLD)

The architecture is designed to handle massive read traffic while ensuring write scalability and zero single-points-of-failure.

```mermaid
graph TD
    User([User Browser]) -->|Access UI| React[React Frontend / Vercel]
    React -->|POST /shorten| Nginx[Nginx Load Balancer]
    User -->|GET /short_url| Nginx
    
    Nginx -->|Round Robin| API1[FastAPI Node 1]
    Nginx -->|Round Robin| API2[FastAPI Node 2]
    Nginx -->|Round Robin| API3[FastAPI Node 3]
    
    API1 -.->|Read/Write| Cache[(Redis Cache)]
    API2 -.->|Read/Write| Cache
    API3 -.->|Read/Write| Cache
    
    API1 -.->|Hash Routing| DB[(Sharded DB)]
    API2 -.->|Hash Routing| DB
    API3 -.->|Hash Routing| DB
```

---

## Execution Workflows

### 1. Shortening a URL (`POST /shorten`)
When a user submits a long URL via the React UI, the system generates a unique ID, encodes it, and proactively caches it.

```mermaid
sequenceDiagram
    participant Client as React UI
    participant API as FastAPI App
    participant Snowflake as ID Generator
    participant DB as Sharded Database
    participant Redis as Redis Cache

    Client->>API: POST /shorten {original_url}
    API->>Snowflake: generate()
    Snowflake-->>API: 64-bit Unique ID
    API->>API: Base62 Encode ID -> Alias
    API->>DB: save(Alias, original_url)
    API->>Redis: cache.set(Alias, original_url)
    API-->>Client: 200 OK {short_url}
```

### 2. Redirecting a Short URL (`GET /{alias}`)
When a user clicks a short link, the request hits the FastAPI backend directly, utilizing a read-through cache strategy to ensure the lowest possible latency.

```mermaid
sequenceDiagram
    participant Client
    participant API as FastAPI App
    participant Redis as Redis Cache
    participant DB as Sharded Database

    Client->>API: GET /{alias}
    API->>Redis: cache.get(Alias)
    
    alt Cache Hit
        Redis-->>API: original_url
    else Cache Miss
        Redis-->>API: null
        API->>DB: get(Alias)
        DB-->>API: original_url
        API->>Redis: cache.set(Alias, original_url)
    end
    
    API-->>Client: 307 Redirect (original_url)
```

---

## Prerequisites & Local Installation

1. Make sure you have **Docker** and **Docker Compose** installed.
2. Clone this repository.
3. Start the entire Full-Stack cluster:
   ```bash
   docker-compose up --build -d
   ```
4. Access the application:
   - **Frontend UI**: `http://localhost:3000`
   - **Backend API**: `http://localhost:8000`

*Note: Environment variables are safely managed. A `.env.example` is provided if you wish to override the default configuration (e.g., connecting to Upstash Cloud Redis).*

## Load Testing

This project includes a Locust script to benchmark the backend system under a realistic `90% Read / 10% Write` load.

1. Ensure you have `uv` or `pip` installed.
2. Run the Locust test server:
   ```bash
   uvx locust -f backend/locustfile.py --host=http://localhost:8000
   ```
3. Open `http://localhost:8089` in your browser.

**Performance Results:**
- **Number of users (peak concurrency):** 1000
- **Ramp up (users started/sec):** 20

![Locust Statistics](photo/statitics.png)

Under these massive stress-test conditions, the cluster effortlessly handles the distributed traffic with **0% failure rates** and incredibly low median response times, showcasing the true power of the Redis Read-Through cache and Nginx load balancer!
