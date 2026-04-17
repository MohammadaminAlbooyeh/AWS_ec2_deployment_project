"""
Tests for the User Authentication API.
"""
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, create_engine
from sqlmodel.pool import StaticPool
from app.main import app
from app.database import get_session
from app.models.user import User, RefreshToken, EmailToken
from app.config import settings
from datetime import datetime, timedelta
import secrets
import hashlib


@pytest.fixture(name="session")
def session_fixture():
    """Create an in-memory SQLite database for testing."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    from app.models.user import SQLModel
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture(name="client")
def client_fixture(session: Session):
    """Inject the test database session into the app."""
    def get_session_override():
        return session

    app.dependency_overrides[get_session] = get_session_override
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


class TestRegister:
    def test_register_success(self, client: TestClient):
        """Test successful user registration."""
        response = client.post(
            "/register",
            json={"username": "testuser", "password": "securepass123", "email": "test@example.com"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "testuser"
        assert data["email"] == "test@example.com"
        assert "password" not in data

    def test_register_duplicate_username(self, client: TestClient):
        """Test registration with duplicate username."""
        client.post(
            "/register",
            json={"username": "testuser", "password": "securepass123", "email": "test1@example.com"}
        )
        response = client.post(
            "/register",
            json={"username": "testuser", "password": "securepass456", "email": "test2@example.com"}
        )
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"]

    def test_register_invalid_username_too_short(self, client: TestClient):
        """Test registration with invalid username (too short)."""
        response = client.post(
            "/register",
            json={"username": "ab", "password": "securepass123", "email": "test@example.com"}
        )
        assert response.status_code == 400
        assert "Invalid username" in response.json()["detail"]

    def test_register_invalid_password_too_short(self, client: TestClient):
        """Test registration with invalid password (too short)."""
        response = client.post(
            "/register",
            json={"username": "testuser", "password": "short", "email": "test@example.com"}
        )
        assert response.status_code == 400
        assert "at least 8 characters" in response.json()["detail"]

    def test_register_invalid_email(self, client: TestClient):
        """Test registration with invalid email."""
        response = client.post(
            "/register",
            json={"username": "testuser", "password": "securepass123", "email": "notanemail"}
        )
        assert response.status_code == 400
        assert "Invalid email" in response.json()["detail"]

    def test_register_without_email(self, client: TestClient):
        """Test registration without email."""
        response = client.post(
            "/register",
            json={"username": "testuser", "password": "securepass123"}
        )
        assert response.status_code == 200
        assert response.json()["email"] is None


class TestLogin:
    def test_login_success(self, client: TestClient):
        """Test successful login."""
        # Register user first
        client.post(
            "/register",
            json={"username": "testuser", "password": "securepass123"}
        )
        
        # Login
        response = client.post(
            "/token",
            data={"username": "testuser", "password": "securepass123"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        # Check refresh token cookie
        assert "refresh_token" in response.cookies

    def test_login_invalid_username(self, client: TestClient):
        """Test login with invalid username."""
        response = client.post(
            "/token",
            data={"username": "nonexistent", "password": "securepass123"}
        )
        assert response.status_code == 400

    def test_login_invalid_password(self, client: TestClient):
        """Test login with invalid password."""
        # Register user
        client.post(
            "/register",
            json={"username": "testuser", "password": "securepass123"}
        )
        
        # Login with wrong password
        response = client.post(
            "/token",
            data={"username": "testuser", "password": "wrongpassword"}
        )
        assert response.status_code == 400


class TestProtectedRoutes:
    def test_get_current_user(self, client: TestClient):
        """Test accessing protected /users/me endpoint."""
        # Register and login
        client.post(
            "/register",
            json={"username": "testuser", "password": "securepass123", "email": "test@example.com"}
        )
        response = client.post(
            "/token",
            data={"username": "testuser", "password": "securepass123"}
        )
        access_token = response.json()["access_token"]
        
        # Access protected route
        response = client.get(
            "/users/me",
            headers={"Authorization": f"Bearer {access_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "testuser"
        assert data["email"] == "test@example.com"

    def test_access_protected_without_token(self, client: TestClient):
        """Test accessing protected route without token."""
        response = client.get("/users/me")
        assert response.status_code == 403

    def test_access_protected_with_invalid_token(self, client: TestClient):
        """Test accessing protected route with invalid token."""
        response = client.get(
            "/users/me",
            headers={"Authorization": "Bearer invalid_token"}
        )
        assert response.status_code == 401


class TestRefreshToken:
    def test_refresh_token_success(self, client: TestClient):
        """Test refreshing access token."""
        # Register and login
        client.post(
            "/register",
            json={"username": "testuser", "password": "securepass123"}
        )
        login_response = client.post(
            "/token",
            data={"username": "testuser", "password": "securepass123"}
        )
        
        # Refresh token
        response = client.post(
            "/refresh",
            cookies={"refresh_token": login_response.cookies.get("refresh_token")}
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        # Check that new refresh cookie is set
        assert "refresh_token" in response.cookies

    def test_refresh_without_token(self, client: TestClient):
        """Test refresh without refresh token."""
        response = client.post("/refresh")
        assert response.status_code == 401
        assert "missing" in response.json()["detail"]


class TestLogout:
    def test_logout_success(self, client: TestClient):
        """Test logout."""
        # Register and login
        client.post(
            "/register",
            json={"username": "testuser", "password": "securepass123"}
        )
        login_response = client.post(
            "/token",
            data={"username": "testuser", "password": "securepass123"}
        )
        
        # Logout
        response = client.post(
            "/logout",
            cookies={"refresh_token": login_response.cookies.get("refresh_token")}
        )
        assert response.status_code == 200
        
        # Try to refresh with old token (should fail)
        refresh_response = client.post(
            "/refresh",
            cookies={"refresh_token": login_response.cookies.get("refresh_token")}
        )
        assert refresh_response.status_code == 401

    def test_logout_without_session(self, client: TestClient):
        """Test logout without active session."""
        response = client.post("/logout")
        assert response.status_code == 200
        assert "No active session" in response.json()["detail"]


class TestPasswordReset:
    def test_reset_password_success(self, client: TestClient, session: Session):
        """Test password reset flow."""
        # Register user
        client.post(
            "/register",
            json={"username": "testuser", "password": "oldpass123", "email": "test@example.com"}
        )
        
        # Request password reset
        response = client.post(
            "/request-password-reset",
            json={"email": "test@example.com"}
        )
        assert response.status_code == 200
        
        # Get the reset token from database
        reset_token = session.query(EmailToken).filter_by(purpose="reset").first()
        assert reset_token is not None
        # Decode the raw token (we need to get it from the creation)
        # For testing, we'll create one directly
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        user = session.query(User).filter_by(username="testuser").first()
        reset_token = EmailToken(
            user_id=user.id,
            token_hash=token_hash,
            purpose="reset",
            expires_at=datetime.utcnow() + timedelta(hours=2)
        )
        session.add(reset_token)
        session.commit()
        
        # Reset password
        response = client.post(
            "/reset-password",
            json={"token": raw_token, "new_password": "newpass456"}
        )
        assert response.status_code == 200
        
        # Login with new password
        response = client.post(
            "/token",
            data={"username": "testuser", "password": "newpass456"}
        )
        assert response.status_code == 200

    def test_reset_password_invalid_token(self, client: TestClient):
        """Test password reset with invalid token."""
        response = client.post(
            "/reset-password",
            json={"token": "invalid_token", "new_password": "newpass456"}
        )
        assert response.status_code == 400
        assert "Invalid or expired" in response.json()["detail"]


class TestEmailVerification:
    def test_verify_email_success(self, client: TestClient, session: Session):
        """Test email verification."""
        # Register user
        client.post(
            "/register",
            json={"username": "testuser", "password": "securepass123", "email": "test@example.com"}
        )
        
        # Get verification token
        user = session.query(User).filter_by(username="testuser").first()
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        email_token = EmailToken(
            user_id=user.id,
            token_hash=token_hash,
            purpose="verify",
            expires_at=datetime.utcnow() + timedelta(hours=24)
        )
        session.add(email_token)
        session.commit()
        
        # Verify email
        response = client.get(f"/verify-email?token={raw_token}")
        assert response.status_code == 200
        assert "verified" in response.json()["detail"].lower()
        
        # Check user is verified
        session.refresh(user)
        assert user.is_verified is True

    def test_verify_email_invalid_token(self, client: TestClient):
        """Test email verification with invalid token."""
        response = client.get("/verify-email?token=invalid_token")
        assert response.status_code == 400
        assert "Invalid or expired" in response.json()["detail"]
