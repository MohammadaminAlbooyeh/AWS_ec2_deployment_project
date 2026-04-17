import os
from sqlmodel import SQLModel, create_engine, Session

# Use DATABASE_URL env var; default to a local SQLite file for development.
from .config import settings

# Use DATABASE_URL from settings (env/.env); default in Settings is SQLite dev.db
DATABASE_URL = settings.DATABASE_URL

# For PostgreSQL, set: DATABASE_URL=postgresql+psycopg://user:pass@host:port/dbname
engine = create_engine(DATABASE_URL, echo=False)


def init_db():
	SQLModel.metadata.create_all(engine)


def get_session():
	with Session(engine) as session:
		yield session


def get_session_engine():
	"""Get the database engine for direct access (e.g., in cleanup scripts)."""
	return engine
