import redis
from app.core.config import settings


class RedisCache:
    DELETIONS = "url_deletions"
    DIRTY_CLICKS = "dirty_url_clicks"

    # A redirect reads the destination and records its click in one Redis operation.
    GET_AND_COUNT = """
    if redis.call('EXISTS', KEYS[2]) == 1 then return '__deleted__' end
    local url = redis.call('GET', KEYS[1])
    if url then
        redis.call('INCR', KEYS[3])
        redis.call('SADD', KEYS[4], ARGV[1])
    end
    return url
    """
    SET_URL = """
    if redis.call('EXISTS', KEYS[2]) == 1 then return 0 end
    redis.call('SET', KEYS[1], ARGV[1], 'EX', 86400)
    return 1
    """
    # Queue first: if a later command fails, a worker can still complete deletion.
    QUEUE_DELETE = """
    if redis.call('EXISTS', KEYS[2]) == 1 then return 0 end
    redis.call('XADD', KEYS[3], '*', 'alias', ARGV[1], 'user_id', ARGV[2])
    redis.call('SET', KEYS[2], '1')
    redis.call('DEL', KEYS[1])
    return 1
    """
    CLEAR_DIRTY_IF_FLUSHED = """
    local current = redis.call('GET', KEYS[1])
    if not current or tonumber(current) <= tonumber(ARGV[2]) then
        redis.call('SREM', KEYS[2], ARGV[1])
    end
    """

    def __init__(self):
        self.client = redis.Redis.from_url(settings.redis_url, decode_responses=True)

    def get_and_count(self, alias):
        return self.client.eval(
            self.GET_AND_COUNT, 4, f"url:{alias}", f"deleted:{alias}",
            f"clicks:{alias}", self.DIRTY_CLICKS, alias,
        )

    def set(self, alias, url):
        return bool(self.client.eval(self.SET_URL, 2, f"url:{alias}", f"deleted:{alias}", url))

    def queue_delete(self, alias, user_id):
        return bool(self.client.eval(
            self.QUEUE_DELETE, 3, f"url:{alias}", f"deleted:{alias}",
            self.DELETIONS, alias, user_id,
        ))

    def is_deleted(self, alias):
        return bool(self.client.exists(f"deleted:{alias}"))

    def active_aliases(self, aliases):
        if not aliases:
            return set()
        markers = self.client.mget([f"deleted:{alias}" for alias in aliases])
        return {alias for alias, marker in zip(aliases, markers) if not marker}

    def pending_clicks(self, aliases):
        if not aliases:
            return {}
        counts = self.client.mget([f"clicks:{alias}" for alias in aliases])
        return {alias: int(count or 0) for alias, count in zip(aliases, counts)}

    def dirty_clicks(self, count=100):
        return self.client.srandmember(self.DIRTY_CLICKS, count) or []

    def mark_flushed(self, alias, value):
        self.client.eval(
            self.CLEAR_DIRTY_IF_FLUSHED, 2, f"clicks:{alias}",
            self.DIRTY_CLICKS, alias, value,
        )

    def ensure_deleted(self, alias):
        pipe = self.client.pipeline(transaction=True)
        pipe.set(f"deleted:{alias}", "1")
        pipe.delete(f"url:{alias}")
        pipe.execute()

    def finish_deletion(self, alias, message_id, group):
        pipe = self.client.pipeline(transaction=True)
        pipe.delete(f"clicks:{alias}", f"url:{alias}")
        pipe.srem(self.DIRTY_CLICKS, alias)
        pipe.xack(self.DELETIONS, group, message_id)
        pipe.xdel(self.DELETIONS, message_id)
        pipe.execute()


cache = RedisCache()
