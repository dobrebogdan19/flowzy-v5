"""
FlowzyAI v5.0 - Configuration
Centralized configuration with validation and environment variables
"""

import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator
from functools import lru_cache


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    All secrets come from .env file - NEVER hardcode!
    """
    
    # ==========================================================================
    # APP CONFIG
    # ==========================================================================
    APP_NAME: str = "FlowzyAI"
    APP_VERSION: str = "5.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "production"  # development, staging, production
    
    # ==========================================================================
    # DATABASE
    # ==========================================================================
    # PostgreSQL for production, SQLite for local testing
    DATABASE_URL: str = "sqlite:///./data/flowzy.db"
    
    # For PostgreSQL on Railway/Render:
    # DATABASE_URL: str = "postgresql://user:pass@host:5432/dbname"
    
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    
    # ==========================================================================
    # OPENAI
    # ==========================================================================
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_TIMEOUT: int = 30
    OPENAI_MAX_RETRIES: int = 3
    
    # ==========================================================================
    # GOOGLE CALENDAR
    # ==========================================================================
    GOOGLE_CREDENTIALS_PATH: str = "credentials/credentials.json"
    GOOGLE_TOKEN_PATH: str = "credentials/"  # tokens stored as token_{client_id}.pickle
    
    # ==========================================================================
    # EMAIL (SMTP)
    # ==========================================================================
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASS: str = ""
    EMAIL_MAX_RETRIES: int = 3
    
    # ==========================================================================
    # RATE LIMITING
    # ==========================================================================
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 30
    RATE_LIMIT_REQUESTS_PER_HOUR: int = 500
    SPAM_DETECTION_THRESHOLD: int = 5  # Same message repeated X times = spam
    
    # ==========================================================================
    # PLANS CONFIGURATION
    # ==========================================================================
    PLAN_STARTER_MESSAGES: int = 2000
    PLAN_STARTER_TOKENS: int = 500
    PLAN_STARTER_PRICE: int = 69

    PLAN_PROFESSIONAL_MESSAGES: int = 5000
    PLAN_PROFESSIONAL_TOKENS: int = 700
    PLAN_PROFESSIONAL_PRICE: int = 129
    
    PLAN_BUSINESS_MESSAGES: int = 10000
    PLAN_BUSINESS_TOKENS: int = 1000
    PLAN_BUSINESS_PRICE: int = 199
    
    # ==========================================================================
    # PATHS
    # ==========================================================================
    BASE_PATH: Path = Path(__file__).parent.parent
    CLIENTS_PATH: Path = Path("clients")
    STATIC_PATH: Path = Path("static")
    DATA_PATH: Path = Path("data")
    LOGS_PATH: Path = Path("logs")
    BACKUP_PATH: Path = Path("backups")
    
    # ==========================================================================
    # LOGGING
    # ==========================================================================
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    LOG_FILE: str = "logs/flowzy.log"
    LOG_MAX_SIZE: int = 10 * 1024 * 1024  # 10MB
    LOG_BACKUP_COUNT: int = 5
    
    # ==========================================================================
    # BACKUP
    # ==========================================================================
    BACKUP_ENABLED: bool = True
    BACKUP_HOUR: int = 3  # 3 AM
    BACKUP_KEEP_DAYS: int = 7
    
    # ==========================================================================
    # SECURITY
    # ==========================================================================
    CORS_ORIGINS: str = ""  # Comma-separated list or "*" for all
    ADMIN_API_KEY: str = ""  # Required for GDPR and admin endpoints

    # T8 (D50): encrypts Client.google_token / Client.email_config at rest.
    # Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    CREDENTIAL_ENCRYPTION_KEY: str = ""

    @field_validator('OPENAI_API_KEY')
    @classmethod
    def validate_openai_key(cls, v):
        if not v:
            raise ValueError("OPENAI_API_KEY is required!")
        if not v.startswith('sk-'):
            raise ValueError("Invalid OPENAI_API_KEY format")
        return v

    @field_validator('CREDENTIAL_ENCRYPTION_KEY')
    @classmethod
    def validate_credential_encryption_key(cls, v):
        # T8 (D50): fail at startup, not lazily at the first decryption. A
        # missing or malformed key crashes here, before any request is
        # served or any DB row is touched - a service that boots fine and
        # then can't read a single credential is worse than one that
        # refuses to boot. A well-formed but WRONG key (rotated/rolled
        # back) can't be caught by format alone - see main.py's
        # _verify_credential_encryption(), which checks it against real
        # stored data at startup.
        if not v:
            raise ValueError("CREDENTIAL_ENCRYPTION_KEY is required!")
        from cryptography.fernet import Fernet
        try:
            Fernet(v.encode())
        except Exception as e:
            raise ValueError(f"CREDENTIAL_ENCRYPTION_KEY is not a valid Fernet key: {e}")
        return v
    
    @property
    def plans(self) -> dict:
        """Returns plan configurations"""
        return {
            "starter": {
                "msgs": self.PLAN_STARTER_MESSAGES,
                "tokens": self.PLAN_STARTER_TOKENS,
                "features": ["chatbot"],
                "price": self.PLAN_STARTER_PRICE
            },
            "professional": {
                "msgs": self.PLAN_PROFESSIONAL_MESSAGES,
                "tokens": self.PLAN_PROFESSIONAL_TOKENS,
                "features": ["chatbot", "calendar", "email"],
                "price": self.PLAN_PROFESSIONAL_PRICE
            },
            "business": {
                "msgs": self.PLAN_BUSINESS_MESSAGES,
                "tokens": self.PLAN_BUSINESS_TOKENS,
                "features": ["chatbot", "calendar", "email", "whatsapp", "api"],
                "price": self.PLAN_BUSINESS_PRICE
            }
        }
    
    @property
    def cors_origins_list(self) -> list:
        if not self.CORS_ORIGINS or self.CORS_ORIGINS.strip() == "":
            return []
        if self.CORS_ORIGINS == "*":
            return ["*"]
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )


@lru_cache()
def get_settings() -> Settings:
    """
    Cached settings instance.
    Use this function to get settings throughout the app.
    """
    return Settings()


# Create directories on import
settings = get_settings()
for path in [settings.DATA_PATH, settings.LOGS_PATH, settings.BACKUP_PATH, 
             settings.CLIENTS_PATH, settings.STATIC_PATH]:
    path.mkdir(exist_ok=True)
