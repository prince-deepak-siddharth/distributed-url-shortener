from app.core.id_generator import SnowflakeGenerator
from app.core.config import settings
from app.db.cache import cache
from app.db.repository import db

# Base62 alphabet
ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
BASE = len(ALPHABET)

# Initialize ID Generator
id_gen = SnowflakeGenerator(datacenter_id=settings.datacenter_id, machine_id=settings.machine_id)

def encode_base62(num: int) -> str:
    """Encode an integer to a Base62 string."""
    if num == 0:
        return ALPHABET[0]
    
    encoding = ""
    while num > 0:
        num, rem = divmod(num, BASE)
        encoding = ALPHABET[rem] + encoding
    return encoding

def create_short_url(original_url: str) -> str:
    """
    Generate a short alias and store the mapping in DB and Cache.
    """
    # 1. Generate unique 64-bit ID
    unique_id = id_gen.generate()
    
    # 2. Encode to Base62
    alias = encode_base62(unique_id)
    
    # 3. Save to database shard
    db.set(alias, original_url)
    
    # 4. Proactively save to cache
    cache.set(alias, original_url)
    
    return alias

def get_original_url(alias: str) -> str | None:
    """
    Retrieve original URL by alias with read-through caching.
    """
    # 1. Check Redis Cache
    cached_url = cache.get(alias)
    if cached_url:
        return cached_url
    
    # 2. On Cache Miss, fetch from database shard
    db_url = db.get(alias)
    
    if db_url:
        # 3. Populate cache
        cache.set(alias, db_url)
        return db_url
        
    return None
