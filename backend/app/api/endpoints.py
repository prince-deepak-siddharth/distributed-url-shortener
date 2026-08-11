from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse
from app.schemas.url import URLCreate, URLResponse
from app.services import shortener
from app.core.config import settings

router = APIRouter()

@router.post("/shorten", response_model=URLResponse)
def shorten_url(url_data: URLCreate):
    original_url_str = str(url_data.original_url)
    alias = shortener.create_short_url(original_url_str)
    
    return URLResponse(
        short_url=f"{settings.base_url}{alias}",
        original_url=url_data.original_url
    )

@router.get("/{alias}")
def redirect_to_original(alias: str):
    original_url = shortener.get_original_url(alias)
    if not original_url:
        raise HTTPException(status_code=404, detail="URL not found")
    
    return RedirectResponse(url=original_url, status_code=307)
