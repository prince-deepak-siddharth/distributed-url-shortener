from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from app.schemas.url import URLCreate, URLResponse, LinkResponse
from app.services import shortener
from app.core.config import settings
from app.core.auth import user_id_from_request
from app.db.cache import cache
from app.db.repository import db

router = APIRouter()


def current_user(request: Request):
    user_id = user_id_from_request(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Sign in with Google first")
    user = db.get_user(user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Sign in with Google first")
    return user


def link_response(document):
    alias = document["_id"]
    pending = cache.pending_clicks([alias])[alias]
    return LinkResponse(alias=document["_id"], short_url=f"{settings.base_url}{document['_id']}",
                        original_url=document["original_url"], created_at=document["created_at"],
                        clicks=document["clicks"] + max(0, pending - document.get("redis_clicks_flushed", 0)))


@router.post("/shorten", response_model=URLResponse)
def shorten_url(url_data: URLCreate, user=Depends(current_user)):
    try:
        document = shortener.create_short_url(str(url_data.original_url), user["_id"])
    except shortener.ShortCodeCollisionError as error:
        raise HTTPException(status_code=503, detail="Could not create a unique link. Please retry.") from error
    return URLResponse(short_url=f"{settings.base_url}{document['_id']}", original_url=url_data.original_url)


@router.get("/api/links", response_model=list[LinkResponse])
def list_links(user=Depends(current_user)):
    documents = db.list_for_user(user["_id"])
    aliases = [document["_id"] for document in documents]
    active = cache.active_aliases(aliases)
    pending = cache.pending_clicks(aliases)
    return [LinkResponse(
        alias=document["_id"], short_url=f"{settings.base_url}{document['_id']}",
        original_url=document["original_url"], created_at=document["created_at"],
        clicks=document["clicks"] + max(0, pending[document["_id"]] - document.get("redis_clicks_flushed", 0)),
    ) for document in documents if document["_id"] in active]


@router.get("/api/links/{alias}", response_model=LinkResponse)
def link_analytics(alias: str, user=Depends(current_user)):
    document = db.get_for_user(alias, user["_id"])
    if not document or cache.is_deleted(alias):
        raise HTTPException(status_code=404, detail="URL not found")
    return link_response(document)


@router.delete("/api/links/{alias}", status_code=204)
def delete_link(alias: str, user=Depends(current_user)):
    if not shortener.delete_short_url(alias, user["_id"]):
        raise HTTPException(status_code=404, detail="URL not found")


@router.get("/{alias}")
def redirect_to_original(alias: str):
    original_url = shortener.get_original_url(alias)
    if not original_url:
        raise HTTPException(status_code=404, detail="URL not found")
    return RedirectResponse(url=original_url, status_code=307)
