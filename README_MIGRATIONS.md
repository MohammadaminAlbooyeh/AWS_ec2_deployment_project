Alembic migrations

Steps to use Alembic with this project:

1. Install dependencies:

```bash
pip install -r requirements.txt
```

2. Set `DATABASE_URL` in environment or `.env` (e.g. Postgres):

```bash
export DATABASE_URL=postgresql+psycopg://user:pass@host:5432/dbname
```

3. Create initial migration (autogenerate):

```bash
alembic revision --autogenerate -m "create user table"
```

4. Apply migrations:

```bash
alembic upgrade head
```

Notes:
- `alembic.ini` contains a placeholder URL; the migration environment uses `app.config.settings.DATABASE_URL` at runtime.
- If you use a virtualenv, run Alembic from the project root so `app` package is importable.
