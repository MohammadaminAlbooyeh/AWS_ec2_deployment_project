# User Authentication API

A production-ready, secure user authentication API built with **FastAPI**, **JWT**, **SQLModel**, and **PostgreSQL**. Includes comprehensive features for user registration, login, email verification, password reset, and token management.

## ✨ Features

### Core Authentication
- ✅ User registration with email verification
- ✅ JWT-based access tokens (short-lived, 30 minutes)
- ✅ Refresh token rotation (7 days, HttpOnly cookies)
- ✅ Secure password hashing (Argon2)
- ✅ Protected routes with bearer token validation
- ✅ Automatic token refresh before expiration

### Security
- ✅ Rate limiting (configurable per endpoint)
- ✅ Input validation (username, email, password)
- ✅ HTTPS-ready (secure cookies in production)
- ✅ CSRF protection (SameSite cookies)
- ✅ Hashed token storage (server-side only)
- ✅ HttpOnly refresh token cookies
- ✅ Password reset with email tokens

### Email Features
- ✅ Email verification (24-hour tokens)
- ✅ Password reset (2-hour tokens)
- ✅ Async email sending (background tasks)
- ✅ Graceful fallback to console logging
- ✅ Support for SMTP, SendGrid, AWS SES, Gmail

### Database
- ✅ SQLModel ORM with type hints
- ✅ PostgreSQL with migrations (Alembic)
- ✅ User, RefreshToken, EmailToken models
- ✅ Automatic token cleanup scripts
- ✅ Support for SQLite (development)

### Testing & Deployment
- ✅ Comprehensive pytest test suite
- ✅ GitHub Actions CI/CD pipelines
- ✅ Docker & Docker Compose support
- ✅ pgAdmin for database management
- ✅ Production deployment guide
- ✅ Structured logging and monitoring ready

---

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- Docker & Docker Compose (optional)
- PostgreSQL 13+ (production) or SQLite (development)

### Development Setup

1. **Clone and install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment:**
   ```bash
   cp .env.example .env
   # Edit .env with your settings
   ```

3. **Run the server:**
   ```bash
   uvicorn app.main:app --reload
   ```

   Server runs at `http://127.0.0.1:8000`

4. **Explore API:**
   - Swagger docs: `http://127.0.0.1:8000/docs`
   - ReDoc: `http://127.0.0.1:8000/redoc`

---

## 🐳 Docker Deployment

### Using Docker Compose (Recommended)

```bash
# Start all services (backend, PostgreSQL, pgAdmin)
docker-compose up -d

# View logs
docker-compose logs -f backend

# Access services
# - API: http://localhost:8000
# - pgAdmin: http://localhost:5050 (admin@example.com / admin)
```

### Manual Docker Build

```bash
docker build -t auth-api:latest .
docker run -p 8000:8000 -e DATABASE_URL=postgresql+psycopg://... auth-api:latest
```

---

## 📚 API Endpoints

### Public Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/register` | Register new user with email |
| `POST` | `/token` | Login (OAuth2 password flow) |
| `GET` | `/verify-email?token=...` | Verify email address |
| `POST` | `/request-password-reset` | Request password reset email |
| `POST` | `/reset-password` | Reset password with token |
| `POST` | `/refresh` | Refresh access token (uses cookie) |
| `POST` | `/logout` | Logout and revoke refresh token |

### Protected Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/users/me` | Get current user info (requires Bearer token) |

### Example Flows

**1. Register and Login:**
```bash
# Register
curl -X POST http://localhost:8000/register \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"SecurePass123","email":"alice@example.com"}'

# Login (receives HttpOnly refresh_token cookie)
curl -c cookies.txt -X POST http://localhost:8000/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=alice&password=SecurePass123"

# Use access token for protected routes
curl -H "Authorization: Bearer <ACCESS_TOKEN>" http://localhost:8000/users/me
```

**2. Automatic Token Refresh:**
```bash
# Token refresh (uses HttpOnly cookie automatically)
curl -b cookies.txt -c cookies.txt -X POST http://localhost:8000/refresh
```

**3. Password Reset:**
```bash
# Request reset
curl -X POST http://localhost:8000/request-password-reset \
  -H "Content-Type: application/json" \
  -d '{"email":"alice@example.com"}'

# Check email for reset link, then:
curl -X POST http://localhost:8000/reset-password \
  -H "Content-Type: application/json" \
  -d '{"token":"<TOKEN_FROM_EMAIL>","new_password":"NewPass456"}'
```

---

## 🔧 Configuration

### Environment Variables

```bash
# JWT Configuration
SECRET_KEY=your-secure-random-key-min-32-chars
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

# Database
DATABASE_URL=sqlite:///./dev.db  # or postgresql+psycopg://user:pass@host/db

# Email / SMTP (optional; logs to console if not set)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASS=app-specific-password
EMAIL_FROM=noreply@yourdomain.com

# Frontend/Backend URLs
FRONTEND_URL=http://localhost:5173
BACKEND_URL=http://127.0.0.1:8000

# Security
SECURE_COOKIES=False  # Set to True in production

# Rate Limiting
RATE_LIMIT_REQUESTS=100
RATE_LIMIT_PERIOD_SECONDS=60

# Debug Mode
DEBUG=True  # Set to False in production
```

See [DEPLOYMENT.md](DEPLOYMENT.md) for production configuration.

---

## 🧪 Testing

### Run Tests

```bash
# Install test dependencies
pip install pytest pytest-asyncio

# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=app --cov-report=html
```

### Test Categories

- **Auth Tests:** Registration, login, password validation
- **Protected Routes:** Token validation, unauthorized access
- **Email Flow:** Verification tokens, password reset
- **Token Management:** Refresh, logout, expiration

---

## 📊 Database Schema

### User Table
```sql
CREATE TABLE user (
  id INTEGER PRIMARY KEY,
  username VARCHAR UNIQUE NOT NULL,
  email VARCHAR,
  full_name VARCHAR,
  hashed_password VARCHAR NOT NULL,
  is_verified BOOLEAN DEFAULT FALSE,
  disabled BOOLEAN DEFAULT FALSE
);
```

### RefreshToken Table
```sql
CREATE TABLE refresh_token (
  id INTEGER PRIMARY KEY,
  user_id INTEGER FOREIGN KEY,
  token_hash VARCHAR NOT NULL,
  expires_at TIMESTAMP NOT NULL,
  revoked BOOLEAN DEFAULT FALSE,
  created_at TIMESTAMP DEFAULT NOW()
);
```

### EmailToken Table
```sql
CREATE TABLE email_token (
  id INTEGER PRIMARY KEY,
  user_id INTEGER FOREIGN KEY,
  token_hash VARCHAR NOT NULL,
  purpose VARCHAR ('verify' | 'reset'),
  expires_at TIMESTAMP NOT NULL,
  used BOOLEAN DEFAULT FALSE,
  created_at TIMESTAMP DEFAULT NOW()
);
```

---

## 🔄 Token Flow

```
1. USER REGISTRATION
   Register → Email verification token sent → User verifies email → Account ready

2. LOGIN
   Username + Password → Access Token (30 min) + Refresh Token (7 days, HttpOnly cookie)

3. AUTHENTICATED REQUEST
   Request → Access Token in Authorization header → Protected resource

4. AUTO REFRESH (Frontend)
   Access token expiring soon? → Call /refresh endpoint → Get new access token

5. TOKEN ROTATION
   Old refresh token → Server revokes → New refresh token issued

6. LOGOUT
   Call /logout → Refresh token revoked → Client clears access token
```

---

## 🛡️ Security Features

### Password Security
- Argon2 hashing (modern, resistant to GPU attacks)
- Minimum 8 characters (configurable)
- No password complexity rules (user choice over restrictions)

### Token Security
- JWT signed with SECRET_KEY
- Refresh tokens stored as hashes (server-side only)
- HttpOnly cookies prevent JavaScript access
- Secure flag in production (HTTPS only)
- SameSite=Lax for CSRF protection

### Input Validation
- Username: 3-100 alphanumeric characters
- Email: RFC compliant validation
- SQL injection prevention (SQLModel parameterized queries)
- Rate limiting to prevent brute force attacks

### Email Security
- Token hashes stored in database (raw tokens only in email)
- Tokens expire after 24 hours (verification) or 2 hours (reset)
- Used tokens marked and cannot be reused

---

## 🧹 Maintenance

### Token Cleanup

Remove expired and revoked tokens:

```bash
# Manual cleanup
python -m app.cleanup

# Scheduled cleanup (cron)
0 2 * * * cd /path/to/auth-api && python -m app.cleanup
```

### Database Backups

```bash
# PostgreSQL backup
pg_dump -U auth_user auth_db > backup.sql

# Restore
psql -U auth_user auth_db < backup.sql
```

---

## 📁 Project Structure

```
user_authentication_API/
├── app/
│   ├── main.py                 # FastAPI app & routes
│   ├── config.py              # Settings from environment
│   ├── database.py            # Database connection
│   ├── middleware.py          # Rate limiting & validation
│   ├── cleanup.py             # Token cleanup utilities
│   ├── models/
│   │   └── user.py           # User, RefreshToken, EmailToken models
│   ├── auth/
│   │   ├── jwt_handler.py    # JWT utilities
│   │   └── password.py       # Password hashing
│   ├── utils/
│   │   └── email.py          # SMTP email sending
│   └── routes/
│       └── auth_routes.py    # Auth endpoint definitions
├── tests/
│   └── test_auth.py           # Comprehensive test suite
├── alembic/                   # Database migrations
│   ├── versions/
│   ├── env.py
│   └── script.py.mako
├── frontend/                  # React frontend
│   ├── src/
│   │   ├── apiClient.js      # Enhanced API client
│   │   ├── App.jsx
│   │   ├── Login.jsx
│   │   └── Register.jsx
│   └── package.json
├── scripts/
│   └── test_email_flow.py     # Email testing script
├── docker-compose.yml         # Multi-container setup
├── Dockerfile                 # Production image
├── .env                       # Environment variables
├── requirements.txt           # Python dependencies
├── DEPLOYMENT.md              # Production deployment guide
└── README.md                  # This file
```

---

## 🚦 CI/CD Pipeline

Automated testing and deployment via GitHub Actions:

- ✅ **Backend:** Tests, linting, security checks
- ✅ **Frontend:** Build, lint, type checking
- ✅ Runs on push to `main` and `develop` branches
- ✅ Runs on pull requests

View workflows: [`.github/workflows/`](.github/workflows/)

---

## 📖 Additional Documentation

- **[DEPLOYMENT.md](DEPLOYMENT.md)** - Production setup, SMTP config, secrets management
- **[README_AUTH.md](README_AUTH.md)** - Authentication flow details
- **[README_MIGRATIONS.md](README_MIGRATIONS.md)** - Database migration instructions

---

## 🤝 Frontend Integration

### React/Vue Integration

Use the `apiClient.js` module (or `auto_refresh_example.js` for quick start):

```javascript
import { login, logout, fetchWithAuth } from './apiClient';

// Login
await login(username, password);

// Fetch with automatic refresh
const response = await fetchWithAuth('/users/me');

// Logout
await logout();
```

**Features:**
- Automatic token refresh before expiration
- Retry on 401 with fresh token
- HttpOnly refresh token cookie handling

---

## 🔍 Troubleshooting

### Common Issues

| Issue | Solution |
|-------|----------|
| "SMTP not configured" | Set SMTP_HOST or check .env file |
| "Rate limited" | Wait or adjust RATE_LIMIT_* in .env |
| "Invalid token" | Token may be expired; refresh or login again |
| "Email not verified" | Click verification link in email (check spam) |
| "Database connection error" | Check DATABASE_URL and PostgreSQL is running |

### Debugging

```bash
# Enable debug logging
DEBUG=True

# Check database
psql -U auth_user -d auth_db -c "SELECT COUNT(*) FROM user;"

# View application logs
docker-compose logs backend
```

---

## 📝 License

MIT License - see LICENSE file for details.

---

## 🎯 Roadmap

- [ ] Two-factor authentication (2FA)
- [ ] OAuth2 social login (Google, GitHub)
- [ ] User profiles and settings
- [ ] Permission/role-based access control (RBAC)
- [ ] API key authentication
- [ ] WebSocket for real-time updates
- [ ] Admin dashboard

---

## 💬 Questions?

Check [DEPLOYMENT.md](DEPLOYMENT.md) for production questions or review tests in `tests/test_auth.py` for usage examples.

---

**Last Updated:** April 2026 | **Status:** Production Ready ✅
