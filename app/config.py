from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import Optional


class Settings(BaseSettings):
	# JWT Configuration
	SECRET_KEY: str = "your-secret-key"
	ALGORITHM: str = "HS256"
	ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
	REFRESH_TOKEN_EXPIRE_DAYS: int = 7

	# Database
	DATABASE_URL: str = "sqlite:///./dev.db"

	# Email / SMTP settings (optional)
	SMTP_HOST: Optional[str] = None
	SMTP_PORT: int = 587
	SMTP_USER: Optional[str] = None
	SMTP_PASS: Optional[str] = None
	EMAIL_FROM: Optional[str] = None

	# URLs
	FRONTEND_URL: str = "http://localhost:5173"
	BACKEND_URL: str = "http://127.0.0.1:8000"

	# Security
	SECURE_COOKIES: bool = False

	# Rate Limiting
	RATE_LIMIT_REQUESTS: int = 100
	RATE_LIMIT_PERIOD_SECONDS: int = 60

	# Debug mode
	DEBUG: bool = True

	@field_validator("SECURE_COOKIES", "DEBUG", mode="before")
	@classmethod
	def parse_bool(cls, v):
		if isinstance(v, str):
			return v.lower() not in ("false", "0", "no", "off", "")
		return bool(v)

	class Config:
		env_file = ".env"
		case_sensitive = True


settings = Settings()
