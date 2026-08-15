# Design decisions

- **Identifiers:** Snowflake provides unique IDs across replicas with distinct machine IDs. Base62 turns each ID into the URL code, which is also the MongoDB primary key (`_id`). Duplicate-key insert errors trigger up to five new-ID attempts; other database errors are not retried.
- **Ownership:** `users._id` is Google's stable subject ID. Each URL has a `user_id`; list, detail, and delete queries include it.
- **Analytics:** Redis counts successful redirects. A worker batches increments to MongoDB, using a per-link checkpoint to make retries idempotent. The dashboard includes both persisted and pending clicks. Existing `views` values are migrated to `clicks` during startup.
- **Deletion:** A Redis Stream holds durable deletion jobs. The API writes a permanent tombstone and invalidates the cached URL before responding; a worker removes the MongoDB document. Checking a tombstone before MongoDB avoids stale cache re-creation after deletion. A Redis restore must include tombstones and outstanding jobs before traffic resumes.
- **Sessions:** A signed, HTTP-only cookie shared across replicas identifies the authenticated user. Production deployments must use HTTPS and `COOKIE_SECURE=true`.
