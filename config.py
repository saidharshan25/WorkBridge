"""
config.py — WorkBridge configuration loader.

All settings are read from environment variables (loaded from .env via python-dotenv).
Never hardcode secrets here.
"""

import os
from dotenv import load_dotenv

# Load .env file into environment
load_dotenv()


class Config:
    """Base configuration."""

    # Flask secret key — required for sessions and CSRF
    SECRET_KEY: str = os.environ.get("SECRET_KEY", "fallback-insecure-key-set-env")

    # MongoDB
    MONGODB_URI: str = os.environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017/")
    MONGODB_DATABASE: str = os.environ.get("MONGODB_DATABASE", "workbridge")

    # Session security
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"

    # WTF CSRF
    WTF_CSRF_ENABLED: bool = True

    # Maximum file upload size: 16 MB
    MAX_CONTENT_LENGTH: int = 16 * 1024 * 1024

    # Disable debug by default — override via DevelopmentConfig
    DEBUG: bool = False
    TESTING: bool = False

    @classmethod
    def validate(cls) -> None:
        """Validate configuration settings at startup."""
        pass


class DevelopmentConfig(Config):
    """Development — debug on, relaxed cookie security."""

    DEBUG: bool = True
    SESSION_COOKIE_SECURE: bool = False   # HTTPS not required in dev


class ProductionConfig(Config):
    """Production — strict security settings."""

    DEBUG: bool = False
    SESSION_COOKIE_SECURE: bool = True    # Require HTTPS in production

    @classmethod
    def validate(cls) -> None:
        """Enforce strict production checks."""
        if not cls.SECRET_KEY or cls.SECRET_KEY == "fallback-insecure-key-set-env":
            raise RuntimeError(
                "CRITICAL SECURITY CONFIGURATION ERROR: SECRET_KEY must be set to a secure, random value in production!"
            )


class TestingConfig(Config):
    """Testing — CSRF off for easier test requests."""

    TESTING: bool = True
    WTF_CSRF_ENABLED: bool = False
    # In testing, use dedicated test db; allow custom test db override (e.g. workbridge_e2e_test)
    MONGODB_DATABASE: str = (
        os.environ.get("TEST_MONGODB_DATABASE")
        or (os.environ.get("MONGODB_DATABASE") if os.environ.get("MONGODB_DATABASE") not in (None, "", "workbridge") else "workbridge_test")
    )


# Map environment name → config class
config_map = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}


def get_config() -> type[Config]:
    """Return the correct config class based on FLASK_ENV."""
    env = os.environ.get("FLASK_ENV", "development").lower()
    cfg_class = config_map.get(env, DevelopmentConfig)
    cfg_class.validate()
    return cfg_class
