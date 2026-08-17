import hashlib
import secrets

from fastapi import HTTPException, Request
from app.db.cache import cache


def _key(prefix: str, value: str) -> str:
    return f"auth:{prefix}:{hashlib.sha256(value.encode()).hexdigest()}"


def create_login_code(user_id: str) -> str:
    code = secrets.token_urlsafe(32)
    cache.client.set(_key("exchange", code), user_id, ex=60)
    return code


def exchange_login_code(code: str) -> str:
    user_id = cache.client.getdel(_key("exchange", code))
    if not user_id:
        raise HTTPException(status_code=401, detail="Sign-in link expired. Please sign in again.")
    token = secrets.token_urlsafe(32)
    cache.client.set(_key("session", token), user_id, ex=60 * 60 * 24 * 7)
    return token


def user_id_from_request(request: Request) -> str | None:
    authorization = request.headers.get("Authorization", "")
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token or " " in token:
            raise HTTPException(status_code=401, detail="Invalid authorization token")
        return cache.client.get(_key("session", token))
    return request.session.get("user_id")


def revoke_request_session(request: Request) -> None:
    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() == "bearer" and token and " " not in token:
        cache.client.delete(_key("session", token))
    request.session.clear()
