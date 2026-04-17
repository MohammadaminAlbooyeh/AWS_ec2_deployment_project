# Deployment & Production Setup Guide

This guide covers deploying the User Authentication API to production environments.

## Table of Contents
1. [Database Setup](#database-setup)
2. [SMTP Configuration](#smtp-configuration)
3. [Secrets Management](#secrets-management)
4. [Docker Deployment](#docker-deployment)
5. [Security Hardening](#security-hardening)
6. [Monitoring & Logging](#monitoring--logging)
7. [Token Cleanup](#token-cleanup)

## Database Setup

### PostgreSQL Production Database

For production, use PostgreSQL instead of SQLite:

```bash
# 1. Create PostgreSQL database
createdb -U postgres auth_production

# 2. Create dedicated user
psql -U postgres -c "CREATE USER auth_app WITH PASSWORD 'secure_password_here';"
psql -U postgres -c "GRANT ALL PRIVILEGES ON DATABASE auth_production TO auth_app;"

# 3. Set DATABASE_URL environment variable
export DATABASE_URL=postgresql+psycopg://auth_app:secure_password_here@localhost:5432/auth_production
```

### Running Alembic Migrations

```bash
# Upgrade to latest schema
alembic upgrade head

# Create a new migration after model changes
alembic revision --autogenerate -m "describe_change"

# Check migration history
alembic history
```

### Backup Strategy

```bash
# Backup PostgreSQL database
pg_dump -U auth_app -h localhost auth_production > backup.sql

# Restore from backup
psql -U auth_app -h localhost auth_production < backup.sql
```

## SMTP Configuration

### Gmail Configuration (Development/Small-scale)

```bash
# .env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASS=your-app-password  # Use app password, not regular password
EMAIL_FROM=noreply@yourdomain.com
```

**Note:** Use [Google App Passwords](https://support.google.com/accounts/answer/185833) for Gmail.

### SendGrid Configuration (Production-recommended)

```bash
# .env
SMTP_HOST=smtp.sendgrid.net
SMTP_PORT=587
SMTP_USER=apikey
SMTP_PASS=SG.your-sendgrid-api-key
EMAIL_FROM=noreply@yourdomain.com
```

### AWS SES Configuration

```bash
# .env
SMTP_HOST=email-smtp.region.amazonaws.com
SMTP_PORT=587
SMTP_USER=your-iam-user
SMTP_PASS=your-iam-password
EMAIL_FROM=verified-sender@yourdomain.com
```

### Testing Email Configuration

```bash
# Run the email test script
python scripts/test_email_flow.py
```

## Secrets Management

### Using Environment Variables

**Never commit `.env` files to version control.** Use one of these approaches:

#### Option 1: GitHub Secrets (for CI/CD)

Add secrets to GitHub repository:
- `SECRET_KEY` - JWT secret key
- `DATABASE_URL` - Database connection string
- `SMTP_HOST`, `SMTP_USER`, `SMTP_PASS` - Email configuration
- `EMAIL_FROM` - Sender email address

```yaml
# In GitHub Actions workflow
env:
  SECRET_KEY: ${{ secrets.SECRET_KEY }}
  DATABASE_URL: ${{ secrets.DATABASE_URL }}
  SMTP_HOST: ${{ secrets.SMTP_HOST }}
```

#### Option 2: HashiCorp Vault

For enterprise deployments:

```bash
# Configure Vault integration in your deployment
vault kv put secret/auth-api \
  SECRET_KEY=your-secret-key \
  DATABASE_URL=postgresql+psycopg://... \
  SMTP_HOST=smtp.example.com
```

#### Option 3: AWS Secrets Manager

```bash
# Store secrets
aws secretsmanager create-secret \
  --name auth-api/production \
  --secret-string '{"SECRET_KEY":"...","DATABASE_URL":"..."}'

# Retrieve in application
import json
import boto3
secrets_client = boto3.client('secretsmanager')
secret = secrets_client.get_secret_value(SecretId='auth-api/production')
config = json.loads(secret['SecretString'])
```

### Generating Secure Keys

```bash
# Generate SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(32))"

# Generate API keys
openssl rand -hex 32
```

## Docker Deployment

### Build and Push to Registry

```bash
# Build image
docker build -t auth-api:latest .

# Tag for registry
docker tag auth-api:latest your-registry/auth-api:latest

# Push to Docker Hub or private registry
docker push your-registry/auth-api:latest
```

### Run with Docker Compose

```bash
# Start all services (backend, PostgreSQL, pgAdmin)
docker-compose up -d

# View logs
docker-compose logs -f backend

# Stop services
docker-compose down

# Remove volumes (careful: deletes database)
docker-compose down -v
```

### Production Docker Compose

```yaml
# Add to docker-compose.yml for production
services:
  backend:
    image: your-registry/auth-api:latest
    environment:
      SECRET_KEY: ${SECRET_KEY}
      DATABASE_URL: ${DATABASE_URL}
      SECURE_COOKIES: 'True'
      DEBUG: 'False'
    restart: always
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/"]
      interval: 30s
      timeout: 10s
      retries: 3
```

## Security Hardening

### HTTPS/TLS Configuration

```bash
# Generate self-signed certificate (development)
openssl req -x509 -newkey rsa:4096 -nodes -out cert.pem -keyout key.pem -days 365

# Use with uvicorn
uvicorn app.main:app --ssl-keyfile=key.pem --ssl-certfile=cert.pem --host 0.0.0.0 --port 443
```

For production, use Let's Encrypt with Certbot.

### Set Secure Cookies

```bash
# .env (production only)
SECURE_COOKIES=True
```

This enables:
- `Secure` flag (HTTPS only)
- `HttpOnly` flag (JavaScript cannot access)
- `SameSite=Lax` (CSRF protection)

### Rate Limiting Configuration

Adjust in `.env`:

```bash
RATE_LIMIT_REQUESTS=100
RATE_LIMIT_PERIOD_SECONDS=60
```

### Password Policy

Update in `app/middleware.py`:

```python
class InputValidator:
    @staticmethod
    def validate_password(password: str, min_length: int = 12) -> bool:  # Increase for production
        return len(password) >= min_length
```

## Monitoring & Logging

### Configure Structured Logging

```python
# app/main.py - Add at startup
import logging
from logging.handlers import RotatingFileHandler

handler = RotatingFileHandler('app.log', maxBytes=10485760, backupCount=10)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[handler]
)
```

### Prometheus Metrics (Optional)

```bash
# Install Prometheus integration
pip install prometheus-client

# Add to requirements.txt
prometheus-client
```

### CloudWatch Logs (AWS)

```python
# Send logs to CloudWatch
import watchtower
import logging

cloudwatch_handler = watchtower.CloudWatchLogHandler()
logging.getLogger().addHandler(cloudwatch_handler)
```

### Error Tracking (Sentry)

```bash
# Install Sentry
pip install sentry-sdk

# Initialize in app/main.py
import sentry_sdk
sentry_sdk.init(
    dsn="your-sentry-dsn",
    traces_sample_rate=0.1
)
```

## Token Cleanup

### Manual Cleanup

```bash
# Clean up expired tokens manually
python -m app.cleanup
```

### Scheduled Cleanup (Cron)

```bash
# Add to crontab for daily cleanup at 2 AM
0 2 * * * cd /path/to/auth-api && python -m app.cleanup >> /var/log/auth-cleanup.log 2>&1
```

### Automated Cleanup with APScheduler

```bash
# Install APScheduler
pip install apscheduler

# Add to app/main.py
from apscheduler.schedulers.background import BackgroundScheduler
from app.cleanup import run_full_cleanup

scheduler = BackgroundScheduler()
scheduler.add_job(run_full_cleanup, 'cron', hour=2)
scheduler.start()
```

## Performance Optimization

### Database Connection Pooling

```python
# app/database.py
from sqlmodel import create_engine

engine = create_engine(
    DATABASE_URL,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,  # Test connections before use
)
```

### Caching Access Tokens

Consider caching validated tokens to reduce database queries:

```python
from functools import lru_cache
import hashlib

@lru_cache(maxsize=1000)
def validate_token_cached(token_hash: str):
    # Cache token validation for 1 minute
    pass
```

## Rollback Procedure

If a deployment fails:

```bash
# Rollback to previous Docker image
docker-compose down
docker pull your-registry/auth-api:previous-tag
docker-compose up -d

# Or rollback database with Alembic
alembic downgrade -1
```

## Monitoring Checklist

- [ ] Database connection and backups
- [ ] HTTPS/TLS certificates expiration
- [ ] Failed login attempts / rate limiting
- [ ] Email delivery failures
- [ ] Token cleanup job execution
- [ ] Application error logs
- [ ] Server resource usage (CPU, memory, disk)
- [ ] Token expiration and refresh rates
