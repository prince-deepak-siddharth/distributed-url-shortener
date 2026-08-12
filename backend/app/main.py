from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from app.api.endpoints import router as api_router
from app.api.auth import router as auth_router
from app.core.config import settings
from app.db.repository import db

app = FastAPI(title="Distributed URL Shortener")

if not settings.session_secret:
    raise RuntimeError("SESSION_SECRET must be set")

app.add_middleware(SessionMiddleware, secret_key=settings.session_secret,
                   same_site="lax", https_only=settings.cookie_secure)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
app.include_router(auth_router)


@app.on_event("startup")
def initialize_database():
    db.initialize()
