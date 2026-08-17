import unittest
from unittest.mock import patch

from fastapi import HTTPException
from starlette.requests import Request

from app.core import auth
from app.api.endpoints import current_user


class FakeRedis:
    def __init__(self):
        self.data = {}

    def set(self, key, value, ex):
        self.data[key] = value

    def get(self, key):
        return self.data.get(key)

    def getdel(self, key):
        return self.data.pop(key, None)

    def delete(self, key):
        self.data.pop(key, None)


def request(token=None):
    headers = [(b"authorization", f"Bearer {token}".encode())] if token else []
    return Request({"type": "http", "method": "GET", "path": "/auth/me",
                    "headers": headers, "session": {}})


class AuthTests(unittest.TestCase):
    def test_exchange_is_one_time_and_bearer_session_can_be_revoked(self):
        redis = FakeRedis()
        with patch.object(auth.cache, "client", redis):
            code = auth.create_login_code("google-user")
            token = auth.exchange_login_code(code)
            self.assertEqual(auth.user_id_from_request(request(token)), "google-user")
            with self.assertRaises(HTTPException) as used:
                auth.exchange_login_code(code)
            self.assertEqual(used.exception.status_code, 401)
            auth.revoke_request_session(request(token))
            self.assertIsNone(auth.user_id_from_request(request(token)))

    def test_protected_route_accepts_bearer_session(self):
        redis = FakeRedis()
        user = {"_id": "google-user"}
        with patch.object(auth.cache, "client", redis), \
             patch("app.api.endpoints.db.get_user", return_value=user):
            token = auth.exchange_login_code(auth.create_login_code("google-user"))
            self.assertEqual(current_user(request(token)), user)
            auth.revoke_request_session(request(token))
            with self.assertRaises(HTTPException) as revoked:
                current_user(request(token))
            self.assertEqual(revoked.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
