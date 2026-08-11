import redis
from app.core.config import settings

class RedisCache:
    def __init__(self):
        self.client = redis.Redis.from_url(settings.redis_url, decode_responses=True)

    def get(self, key: str) -> str | None:
        return self.client.get(key)

    def set(self, key: str, value: str, ex: int = 86400) -> None:
        # Default expiration 24 hours to keep cache fresh
        self.client.set(key, value, ex=ex)

cache = RedisCache()
