from typing import Optional
from sqlmodel import SQLModel, Field


class User(SQLModel, table=True):
	id: Optional[int] = Field(default=None, primary_key=True)
	username: str = Field(index=True, nullable=False, unique=True)
	email: Optional[str] = None
	full_name: Optional[str] = None
	disabled: Optional[bool] = False
	is_verified: bool = False
	hashed_password: str


from datetime import datetime


class RefreshToken(SQLModel, table=True):
	id: Optional[int] = Field(default=None, primary_key=True)
	user_id: int = Field(foreign_key="user.id")
	token_hash: str
	expires_at: datetime
	revoked: bool = False
	created_at: datetime = Field(default_factory=datetime.utcnow)


class EmailToken(SQLModel, table=True):
	"""Tokens for email verification and password reset. Stored hashed."""
	id: Optional[int] = Field(default=None, primary_key=True)
	user_id: int = Field(foreign_key="user.id")
	token_hash: str
	purpose: str  # 'verify' or 'reset'
	expires_at: datetime
	used: bool = False
	created_at: datetime = Field(default_factory=datetime.utcnow)
