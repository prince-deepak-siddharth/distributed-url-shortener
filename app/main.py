from fastapi import FastAPI
from app.api.endpoints import router as api_router

app = FastAPI(title="Distributed URL Shortener")

app.include_router(api_router)
