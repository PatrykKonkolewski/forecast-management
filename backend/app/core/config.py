from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # Logowanie przez Entra ID (OIDC). Puste = logowanie SSO wyłączone.
    AZURE_TENANT_ID: str = ""
    AZURE_CLIENT_ID: str = ""
    AZURE_CLIENT_SECRET: str = ""
    AZURE_REDIRECT_URI: str = ""
    AUTH_LOCAL_ENABLED: bool = True
    # Adresy e-mail kierowników, po przecinku. Rola przy logowaniu SSO wynika z tej listy.
    MANAGEMENT_EMAILS: str = ""
    MANAGEMENT_CAN_ADD_FORECASTS: bool = True

    class Config:
        env_file = ".env"


settings = Settings()