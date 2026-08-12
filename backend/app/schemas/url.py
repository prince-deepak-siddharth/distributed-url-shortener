from datetime import datetime
from pydantic import BaseModel, HttpUrl

class URLCreate(BaseModel):
    original_url: HttpUrl

class URLResponse(BaseModel):
    short_url: str
    original_url: HttpUrl

class LinkResponse(BaseModel):
    alias: str
    short_url: str
    original_url: HttpUrl
    created_at: datetime
    clicks: int
