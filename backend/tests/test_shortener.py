import unittest
from unittest.mock import patch

from pymongo.errors import DuplicateKeyError, OperationFailure
from fastapi import HTTPException

from app.services import shortener
from app.api.endpoints import shorten_url
from app.schemas.url import URLCreate


class CreateShortUrlTests(unittest.TestCase):
    def test_duplicate_code_gets_a_new_snowflake_id(self):
        saved = {"_id": "2", "original_url": "https://example.com/"}
        with patch.object(shortener.id_gen, "generate", side_effect=[1, 2]) as generate, \
             patch.object(shortener.db, "create", side_effect=[DuplicateKeyError("duplicate"), saved]) as create, \
             patch.object(shortener.cache, "set") as cache_set:
            self.assertEqual(shortener.create_short_url("https://example.com/", "owner"), saved)
            self.assertEqual(generate.call_count, 2)
            self.assertEqual([call.args[0] for call in create.call_args_list], ["1", "2"])
            cache_set.assert_called_once_with("2", "https://example.com/")

    def test_retries_are_bounded(self):
        with patch.object(shortener.id_gen, "generate", side_effect=range(1, 10)) as generate, \
             patch.object(shortener.db, "create", side_effect=DuplicateKeyError("duplicate")), \
             patch.object(shortener.cache, "set") as cache_set:
            with self.assertRaises(shortener.ShortCodeCollisionError):
                shortener.create_short_url("https://example.com/", "owner")
            self.assertEqual(generate.call_count, shortener.MAX_ID_ATTEMPTS)
            cache_set.assert_not_called()

    def test_other_database_errors_are_not_retried(self):
        with patch.object(shortener.id_gen, "generate", side_effect=[1, 2]) as generate, \
             patch.object(shortener.db, "create", side_effect=OperationFailure("database unavailable")):
            with self.assertRaises(OperationFailure):
                shortener.create_short_url("https://example.com/", "owner")
            self.assertEqual(generate.call_count, 1)

    def test_exhausted_collisions_return_retryable_api_error(self):
        with patch.object(shortener, "create_short_url", side_effect=shortener.ShortCodeCollisionError()):
            with self.assertRaises(HTTPException) as result:
                shorten_url(URLCreate(original_url="https://example.com/"), user={"_id": "owner"})
            self.assertEqual(result.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
