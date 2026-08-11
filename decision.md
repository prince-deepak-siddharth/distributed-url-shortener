# Architectural Decision Record

## 1. ID Generation: Snowflake vs UUID
**Decision:** Selected Twitter Snowflake over UUID for ID generation.
**Reasoning:** UUIDs (128-bit) are long and not strictly time-ordered, leading to longer shortened URLs and potential index fragmentation in databases. Snowflake IDs are 64-bit, time-ordered, and sortable, making them more database-friendly and resulting in shorter Base62 strings (up to 11 characters vs 22 for UUID). 

## 2. Base62 Encoding
**Decision:** Used Base62 encoding (A-Z, a-z, 0-9) to translate the 64-bit ID into a short alias.
**Reasoning:** Base62 is standard for URL shorteners because it is URL-safe and avoids ambiguous characters compared to Base64 (which includes `+` and `/`). A 64-bit ID encoded in Base62 produces a string of a predictable short length, maximizing the URL space while staying compact.

## 3. Database Layer: Sharded NoSQL Simulation
**Decision:** Simulated a sharded NoSQL database environment using in-memory dictionaries and MD5 hashing of the alias for shard routing.
**Reasoning:** In a real highly scalable URL shortener, a single relational DB would become a bottleneck for heavy read/write operations. Sharding by the shortened alias ensures horizontal scalability. A NoSQL approach (like Cassandra or DynamoDB) is typically preferred for simple key-value lookups.

## 4. Caching Strategy: Read-Through Cache with Redis
**Decision:** Implemented a read-through cache mechanism. Redis is proactively populated on writes and checked on reads. On cache miss, the data is fetched from the DB and pushed to the cache.
**Reasoning:** URL shorteners are incredibly read-heavy (as simulated by our 90/10 load test). Hitting the database on every redirect would destroy performance. Redis provides microsecond response times for in-memory key-value lookups. The read-through approach ensures high cache-hit ratios.

## 5. Load Balancing and Containerization
**Decision:** Docker-compose with Nginx round-robin load balancing in front of 3 FastAPI replicas.
**Reasoning:** Containerization ensures consistent environments. Nginx allows us to horizontally scale the stateless FastAPI application instances. Round-robin evenly distributes the incoming traffic among the replicas.
