# Request flow

1. The user signs in with Google OAuth. The API verifies the OpenID Connect response, upserts a user keyed by Google's `sub`, and sets a signed session cookie.
2. `POST /shorten` requires that session. A replica generates a Snowflake ID, Base62 encodes it, inserts a MongoDB `urls` document with the code as `_id`, and caches the destination in Redis.
3. `GET /{code}` checks Redis for a deletion tombstone and an active destination. On a cache miss, it reads MongoDB and repopulates Redis only if no tombstone exists. A Redis script increments the click counter atomically with the cached read.
4. The background worker batches Redis click counters into MongoDB. Each document stores the highest applied Redis count, so a retried batch cannot count clicks twice.
5. `GET /api/links` lists the signed-in user's active documents and adds unflushed Redis counts to MongoDB counts. The dashboard sums clicks across current links.
6. `DELETE /api/links/{code}` checks ownership and atomically queues a Redis Stream job, writes a permanent Redis tombstone, and removes the cached destination. The worker later deletes the MongoDB document and acknowledges the job. Later redirect attempts return 404 from Redis without querying MongoDB.
