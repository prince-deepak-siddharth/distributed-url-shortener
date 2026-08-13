import logging
import socket
import time

from redis.exceptions import ResponseError

from app.db.cache import cache
from app.db.repository import db

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)
GROUP = "url_deletion_workers"
CONSUMER = socket.gethostname()


def ensure_group():
    try:
        cache.client.xgroup_create(cache.DELETIONS, GROUP, id="0", mkstream=True)
    except ResponseError as error:
        if "BUSYGROUP" not in str(error):
            raise


def process_deletion(message_id, fields):
    alias = fields["alias"]
    user_id = fields["user_id"]
    cache.ensure_deleted(alias)
    db.delete_for_user(alias, user_id)
    cache.finish_deletion(alias, message_id, GROUP)


def process_deletions():
    recovered = cache.client.xautoclaim(
        cache.DELETIONS, GROUP, CONSUMER, min_idle_time=30000,
        start_id="0-0", count=100,
    )[1]
    for message_id, fields in recovered:
        process_deletion(message_id, fields)
    fresh = cache.client.xreadgroup(
        GROUP, CONSUMER, {cache.DELETIONS: ">"}, count=100, block=1000,
    )
    for _, messages in fresh:
        for message_id, fields in messages:
            process_deletion(message_id, fields)


def flush_clicks():
    aliases = cache.dirty_clicks()
    if not aliases:
        return
    counts = cache.pending_clicks(aliases)
    db.flush_clicks(counts)
    for alias, value in counts.items():
        cache.mark_flushed(alias, value)


def main():
    db.initialize()
    ensure_group()
    log.info("Background worker ready")
    while True:
        try:
            process_deletions()
            flush_clicks()
        except Exception as error:
            log.error("Background worker retrying after %s", type(error).__name__)
            time.sleep(1)


if __name__ == "__main__":
    main()
