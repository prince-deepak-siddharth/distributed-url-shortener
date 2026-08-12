from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    redis_url: str = "redis://localhost:6379/0"
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_database: str = "url_shortener"
    machine_id: int = 1
    datacenter_id: int = 1
    base_url: str = "http://localhost:8000/"
    frontend_url: str = "http://localhost:3000"
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/auth/google/callback"
    session_secret: str = ""
    cookie_secure: bool = False

    class Config:
        env_file = ".env"

settings = Settings()
