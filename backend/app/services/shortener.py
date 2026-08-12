import random
import time

from app.core.id_generator import SnowflakeGenerator
from app.core.config import settings
from app.db.cache import cache
from app.db.repository import db
from pymongo.errors import DuplicateKeyError

ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
BASE = len(ALPHABET)
MAX_ID_ATTEMPTS = 5
id_gen = SnowflakeGenerator(datacenter_id=settings.datacenter_id, machine_id=settings.machine_id)


class ShortCodeCollisionError(Exception):
    """No unique short code could be saved after bounded retries."""


def encode_base62(num: int) -> str:
    if num == 0:
        return ALPHABET[0]
    result = ""
    while num:
        num, remainder = divmod(num, BASE)
        result = ALPHABET[remainder] + result
    return result


def create_short_url(original_url: str, user_id: str):
    for attempt in range(MAX_ID_ATTEMPTS):
        alias = encode_base62(id_gen.generate())
        try:
            document = db.create(alias, original_url, user_id)
        except DuplicateKeyError:
            if attempt < MAX_ID_ATTEMPTS - 1:
                time.sleep(random.uniform(0.001, 0.005))
            continue
        cache.set(alias, original_url)
        return document
    raise ShortCodeCollisionError("Could not generate a unique short code")


def get_original_url(alias: str):
    cached = cache.get_and_count(alias)
    if cached == "__deleted__":
        return None
    if cached:
        return cached
    document = db.get(alias)
    if document and cache.set(alias, document["original_url"]):
        cached = cache.get_and_count(alias)
        return None if cached == "__deleted__" else cached
    return None


def delete_short_url(alias: str, user_id: str):
    if not db.get_for_user(alias, user_id):
        return False
    return cache.queue_delete(alias, user_id)
