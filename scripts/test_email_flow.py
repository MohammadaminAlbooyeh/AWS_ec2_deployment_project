import secrets
import hashlib
from datetime import datetime, timedelta
from sqlmodel import create_engine, Session, select
from passlib.context import CryptContext
import requests
import time

from app.config import settings
from app.models.user import User, EmailToken

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def get_engine():
    return create_engine(settings.DATABASE_URL, echo=False)


def ensure_user(engine, username, password, email):
    with Session(engine) as session:
        statement = select(User).where(User.username == username)
        user = session.exec(statement).first()
        if not user:
            hashed = pwd_context.hash(password)
            user = User(username=username, email=email, hashed_password=hashed)
            session.add(user)
            session.commit()
            session.refresh(user)
        return user


def create_email_token(engine, user, purpose):
    raw = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw)
    expires_at = datetime.utcnow() + timedelta(hours=2)
    et = EmailToken(user_id=user.id, token_hash=token_hash, purpose=purpose, expires_at=expires_at)
    with Session(engine) as session:
        session.add(et)
        session.commit()
        session.refresh(et)
    return raw


if __name__ == '__main__':
    engine = get_engine()
    username = 'apitest_user'
    password = 'InitialPass123!'
    email = 'apitest+1@example.com'

    user = ensure_user(engine, username, password, email)
    print('User id:', user.id)

    # Create verify token and call verify endpoint
    raw_verify = create_email_token(engine, user, 'verify')
    print('VERIFY_TOKEN:', raw_verify)
    verify_url = f"{settings.BACKEND_URL}/verify-email?token={raw_verify}"
    print('Calling verify URL:', verify_url)
    try:
        r = requests.get(verify_url)
        print('Verify status:', r.status_code, r.text)
    except Exception as e:
        print('Verify request failed:', e)

    # Create reset token and call reset endpoint
    raw_reset = create_email_token(engine, user, 'reset')
    print('RESET_TOKEN:', raw_reset)
    reset_url = f"{settings.BACKEND_URL}/reset-password"
    payload = {'token': raw_reset, 'new_password': 'NewSecretPass!234'}
    try:
        r = requests.post(reset_url, json=payload)
        print('Reset status:', r.status_code, r.text)
    except Exception as e:
        print('Reset request failed:', e)

    # Try logging in with new password
    token_url = f"{settings.BACKEND_URL}/token"
    try:
        r = requests.post(token_url, data={'username': username, 'password': payload['new_password']})
        print('Token request status:', r.status_code, r.text)
    except Exception as e:
        print('Token request failed:', e)
