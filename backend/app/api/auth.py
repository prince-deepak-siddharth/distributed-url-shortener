from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from app.core.config import settings
from app.db.repository import db

router = APIRouter(prefix="/auth")
oauth = OAuth()
if settings.google_client_id and settings.google_client_secret:
    oauth.register(
        name="google", client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )


@router.get("/google")
async def login(request: Request):
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(status_code=503, detail="Google OAuth is not configured")
    return await oauth.google.authorize_redirect(request, settings.google_redirect_uri)


@router.get("/google/callback")
async def callback(request: Request):
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(status_code=503, detail="Google OAuth is not configured")
    token = await oauth.google.authorize_access_token(request)
    user = token.get("userinfo")
    if not user or not user.get("sub") or not user.get("email_verified"):
        raise HTTPException(status_code=401, detail="Google account could not be verified")
    db.save_user(user)
    request.session.clear()
    request.session["user_id"] = user["sub"]
    return RedirectResponse(settings.frontend_url)


@router.get("/me")
def me(request: Request):
    user_id = request.session.get("user_id")
    user = db.get_user(user_id) if user_id else None
    if not user:
        raise HTTPException(status_code=401, detail="Sign in with Google first")
    return {"id": user["_id"], "name": user.get("name"), "email": user.get("email"),
            "picture": user.get("picture")}


@router.post("/logout", status_code=204)
def logout(request: Request):
    request.session.clear()
