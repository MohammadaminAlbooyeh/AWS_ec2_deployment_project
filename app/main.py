from fastapi import FastAPI, Depends, HTTPException, status, Response, Request, BackgroundTasks
from app.utils.email import send_email_background
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from passlib.context import CryptContext
from datetime import datetime, timedelta
import secrets
import hashlib
from typing import Optional
from pydantic import BaseModel
from sqlmodel import Session, select
import logging

from .database import init_db, get_session
from .models.user import User as UserModel, EmailToken as EmailTokenModel
from .config import settings
from .middleware import RateLimiter, InputValidator

logger = logging.getLogger(__name__)

# Configuration
SECRET_KEY = settings.SECRET_KEY
ALGORITHM = settings.ALGORITHM
ACCESS_TOKEN_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES

# Password hashing
pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

# Rate limiter: 100 requests per 60 seconds per IP
rate_limiter = RateLimiter(
    requests_limit=settings.RATE_LIMIT_REQUESTS,
    period_seconds=settings.RATE_LIMIT_PERIOD_SECONDS
)

app = FastAPI(title="User Authentication API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL] if not settings.DEBUG else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class UserOut(BaseModel):
    username: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    disabled: Optional[bool] = None


class UserCreate(BaseModel):
    username: str
    password: str
    email: Optional[str] = None


class Token(BaseModel):
    access_token: str
    token_type: str

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _create_refresh_token(session: Session, user: UserModel):
    raw = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw)
    expires_at = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    from app.models.user import RefreshToken as RefreshTokenModel

    rt = RefreshTokenModel(user_id=user.id, token_hash=token_hash, expires_at=expires_at)
    session.add(rt)
    session.commit()
    session.refresh(rt)
    return raw


def _revoke_refresh_token_obj(session: Session, rt_obj):
    rt_obj.revoked = True
    session.add(rt_obj)
    session.commit()

async def get_current_user(token: str = Depends(oauth2_scheme), session: Session = Depends(get_session)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    statement = select(UserModel).where(UserModel.username == username)
    user = session.exec(statement).first()
    if user is None:
        raise credentials_exception
    return user

@app.post("/register", response_model=UserOut)
def register(user: UserCreate, request: Request, session: Session = Depends(get_session), background_tasks: BackgroundTasks = None):
    # Rate limit by IP
    client_ip = request.client.host
    if rate_limiter.is_rate_limited(client_ip):
        raise HTTPException(status_code=429, detail="Too many registration attempts")
    
    # Validate inputs
    if not InputValidator.validate_username(user.username):
        raise HTTPException(status_code=400, detail="Invalid username (3-100 alphanumeric + underscore)")
    if not InputValidator.validate_password(user.password):
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    if user.email and not InputValidator.validate_email(user.email):
        raise HTTPException(status_code=400, detail="Invalid email format")
    
    # check existing user
    statement = select(UserModel).where(UserModel.username == user.username)
    existing = session.exec(statement).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already registered")
    
    hashed_password = get_password_hash(user.password)
    new_user = UserModel(username=user.username, email=user.email, hashed_password=hashed_password)
    session.add(new_user)
    session.commit()
    session.refresh(new_user)
    
    # create email verification token and send email (if email provided)
    if new_user.email:
        def _create_email_token(session, user, purpose: str = "verify"):
            raw = secrets.token_urlsafe(32)
            token_hash = _hash_token(raw)
            expires_at = datetime.utcnow() + timedelta(hours=24)
            et = EmailTokenModel(user_id=user.id, token_hash=token_hash, purpose=purpose, expires_at=expires_at)
            session.add(et)
            session.commit()
            session.refresh(et)
            return raw

        raw_token = _create_email_token(session, new_user, purpose="verify")
        from app.utils.email import send_email_background
        verify_link = f"{settings.BACKEND_URL}/verify-email?token={raw_token}"
        body = f"Welcome {new_user.username}!\n\nPlease verify your email by visiting: {verify_link}\n\nIf you did not sign up, ignore this message."
        if background_tasks is not None:
            send_email_background(background_tasks, new_user.email, "Verify your email", body)
        else:
            # best-effort immediate send
            try:
                from app.utils.email import _send_email
                _send_email(new_user.email, "Verify your email", body)
            except Exception:
                logger.warning("Failed to send verification email synchronously")
    
    logger.info(f"User registered: {new_user.username}")
    return UserOut(username=new_user.username, email=new_user.email, full_name=new_user.full_name, disabled=new_user.disabled)


@app.get("/verify-email")
def verify_email(token: str, session: Session = Depends(get_session)):
    token_hash = _hash_token(token)
    statement = select(EmailTokenModel).where(EmailTokenModel.token_hash == token_hash, EmailTokenModel.purpose == 'verify')
    et = session.exec(statement).first()
    if not et or et.used or et.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Invalid or expired token")
    # mark used and verify user
    et.used = True
    session.add(et)
    statement = select(UserModel).where(UserModel.id == et.user_id)
    user = session.exec(statement).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid token")
    user.is_verified = True
    session.add(user)
    session.commit()
    logger.info(f"Email verified: {user.username}")
    return {"detail": "Email verified"}


class ResetRequest(BaseModel):
    email: str


@app.post("/request-password-reset")
def request_password_reset(body: ResetRequest, request: Request, background_tasks: BackgroundTasks, session: Session = Depends(get_session)):
    # Rate limit by IP
    client_ip = request.client.host
    if rate_limiter.is_rate_limited(client_ip):
        raise HTTPException(status_code=429, detail="Too many reset requests")
    
    statement = select(UserModel).where(UserModel.email == body.email)
    user = session.exec(statement).first()
    if not user:
        # do not reveal existence
        return {"detail": "If an account exists, a reset email has been sent."}
    # create token
    raw = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw)
    expires_at = datetime.utcnow() + timedelta(hours=2)
    et = EmailTokenModel(user_id=user.id, token_hash=token_hash, purpose='reset', expires_at=expires_at)
    session.add(et)
    session.commit()
    session.refresh(et)
    reset_link = f"{settings.BACKEND_URL}/reset-password?token={raw}"
    body_text = f"Hi {user.username},\n\nReset your password by visiting: {reset_link}\nIf you did not request this, ignore."
    from app.utils.email import send_email_background
    send_email_background(background_tasks, user.email, "Password reset", body_text)
    logger.info(f"Password reset requested: {user.email}")
    return {"detail": "If an account exists, a reset email has been sent."}


class ResetBody(BaseModel):
    token: str
    new_password: str


@app.post("/reset-password")
def reset_password(body: ResetBody, session: Session = Depends(get_session)):
    # Validate new password
    if not InputValidator.validate_password(body.new_password):
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    
    token_hash = _hash_token(body.token)
    statement = select(EmailTokenModel).where(EmailTokenModel.token_hash == token_hash, EmailTokenModel.purpose == 'reset')
    et = session.exec(statement).first()
    if not et or et.used or et.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Invalid or expired token")
    statement = select(UserModel).where(UserModel.id == et.user_id)
    user = session.exec(statement).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid token")
    # update password
    user.hashed_password = get_password_hash(body.new_password)
    session.add(user)
    et.used = True
    session.add(et)
    session.commit()
    logger.info(f"Password reset completed: {user.username}")
    return {"detail": "Password has been reset"}

@app.post("/token", response_model=Token)
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), request: Request = None, response: Response = None, session: Session = Depends(get_session)):
    # Rate limit by IP
    client_ip = request.client.host
    if rate_limiter.is_rate_limited(client_ip):
        raise HTTPException(status_code=429, detail="Too many login attempts")
    
    statement = select(UserModel).where(UserModel.username == form_data.username)
    user = session.exec(statement).first()
    if not user:
        raise HTTPException(status_code=400, detail="Incorrect username or password")
    if not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect username or password")

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    # create a refresh token and set it as a Secure HttpOnly cookie
    refresh_raw = _create_refresh_token(session, user)
    cookie_max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600
    response.set_cookie(
        key="refresh_token",
        value=refresh_raw,
        httponly=True,
        secure=settings.SECURE_COOKIES,
        samesite="lax",
        max_age=cookie_max_age,
        path="/",
    )
    logger.info(f"Login successful: {user.username}")
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/users/me", response_model=UserOut)
async def read_users_me(current_user: UserModel = Depends(get_current_user)):
    return UserOut(username=current_user.username, email=current_user.email, full_name=current_user.full_name, disabled=current_user.disabled)

@app.get("/")
async def root():
    return {"message": "Welcome to the User Authentication API"}


@app.on_event("startup")
def on_startup():
    init_db()


@app.post("/refresh", response_model=Token)
async def refresh_access_token(request: Request, response: Response, session: Session = Depends(get_session)):
    # Cookie-only refresh token: require HttpOnly cookie `refresh_token`.
    token_raw = request.cookies.get("refresh_token")
    if not token_raw:
        raise HTTPException(status_code=401, detail="Refresh token missing")
    token_hash = _hash_token(token_raw)
    from app.models.user import RefreshToken as RefreshTokenModel

    statement = select(RefreshTokenModel).where(RefreshTokenModel.token_hash == token_hash)
    rt = session.exec(statement).first()
    if not rt or rt.revoked or rt.expires_at < datetime.utcnow():
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    # get user
    statement = select(UserModel).where(UserModel.id == rt.user_id)
    user = session.exec(statement).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    # rotate: revoke old and create new
    _revoke_refresh_token_obj(session, rt)
    new_refresh = _create_refresh_token(session, user)
    cookie_max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600
    response.set_cookie(
        key="refresh_token",
        value=new_refresh,
        httponly=True,
        secure=settings.SECURE_COOKIES,
        samesite="lax",
        max_age=cookie_max_age,
        path="/",
    )

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(data={"sub": user.username}, expires_delta=access_token_expires)
    # return access token and cookie is set on the injected Response
    return {"access_token": access_token, "token_type": "bearer"}


@app.post("/logout")
def logout(request: Request, response: Response, session: Session = Depends(get_session)):
    # read refresh token from cookie and revoke it, then clear cookie
    token_raw = request.cookies.get("refresh_token")
    if not token_raw:
        return {"detail": "No active session"}
    token_hash = _hash_token(token_raw)
    from app.models.user import RefreshToken as RefreshTokenModel

    statement = select(RefreshTokenModel).where(RefreshTokenModel.token_hash == token_hash)
    rt = session.exec(statement).first()
    if rt:
        _revoke_refresh_token_obj(session, rt)

    # clear cookie
    response.delete_cookie("refresh_token", path="/")
    logger.info("Logout successful")
    return {"detail": "Logged out"}

class UserOut(BaseModel):
    username: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    disabled: Optional[bool] = None


class UserCreate(BaseModel):
    username: str
    password: str
    email: Optional[str] = None


class Token(BaseModel):
    access_token: str
    token_type: str

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _create_refresh_token(session: Session, user: UserModel):
    raw = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw)
    expires_at = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    from app.models.user import RefreshToken as RefreshTokenModel

    rt = RefreshTokenModel(user_id=user.id, token_hash=token_hash, expires_at=expires_at)
    session.add(rt)
    session.commit()
    session.refresh(rt)
    return raw


def _revoke_refresh_token_obj(session: Session, rt_obj):
    rt_obj.revoked = True
    session.add(rt_obj)
    session.commit()

async def get_current_user(token: str = Depends(oauth2_scheme), session: Session = Depends(get_session)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    statement = select(UserModel).where(UserModel.username == username)
    user = session.exec(statement).first()
    if user is None:
        raise credentials_exception
    return user

@app.post("/register", response_model=UserOut)
def register(user: UserCreate, session: Session = Depends(get_session), background_tasks: BackgroundTasks = None):
    # check existing user
    statement = select(UserModel).where(UserModel.username == user.username)
    existing = session.exec(statement).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already registered")
    hashed_password = get_password_hash(user.password)
    new_user = UserModel(username=user.username, email=user.email, hashed_password=hashed_password)
    session.add(new_user)
    session.commit()
    session.refresh(new_user)
    # create email verification token and send email (if email provided)
    if new_user.email:
        def _create_email_token(session, user, purpose: str = "verify"):
            raw = secrets.token_urlsafe(32)
            token_hash = _hash_token(raw)
            expires_at = datetime.utcnow() + timedelta(hours=24)
            et = EmailTokenModel(user_id=user.id, token_hash=token_hash, purpose=purpose, expires_at=expires_at)
            session.add(et)
            session.commit()
            session.refresh(et)
            return raw

        raw_token = _create_email_token(session, new_user, purpose="verify")
        from app.utils.email import send_email_background
        verify_link = f"{settings.BACKEND_URL}/verify-email?token={raw_token}"
        body = f"Welcome {new_user.username}!\n\nPlease verify your email by visiting: {verify_link}\n\nIf you did not sign up, ignore this message."
        if background_tasks is not None:
            send_email_background(background_tasks, new_user.email, "Verify your email", body)
        else:
            # best-effort immediate send
            try:
                from app.utils.email import _send_email
                _send_email(new_user.email, "Verify your email", body)
            except Exception:
                print("Failed to send verification email synchronously")
    return UserOut(username=new_user.username, email=new_user.email, full_name=new_user.full_name, disabled=new_user.disabled)


@app.get("/verify-email")
def verify_email(token: str, session: Session = Depends(get_session)):
    token_hash = _hash_token(token)
    statement = select(EmailTokenModel).where(EmailTokenModel.token_hash == token_hash, EmailTokenModel.purpose == 'verify')
    et = session.exec(statement).first()
    if not et or et.used or et.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Invalid or expired token")
    # mark used and verify user
    et.used = True
    session.add(et)
    statement = select(UserModel).where(UserModel.id == et.user_id)
    user = session.exec(statement).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid token")
    user.is_verified = True
    session.add(user)
    session.commit()
    return {"detail": "Email verified"}


class ResetRequest(BaseModel):
    email: str


@app.post("/request-password-reset")
def request_password_reset(body: ResetRequest, background_tasks: BackgroundTasks, session: Session = Depends(get_session)):
    statement = select(UserModel).where(UserModel.email == body.email)
    user = session.exec(statement).first()
    if not user:
        # do not reveal existence
        return {"detail": "If an account exists, a reset email has been sent."}
    # create token
    raw = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw)
    expires_at = datetime.utcnow() + timedelta(hours=2)
    et = EmailTokenModel(user_id=user.id, token_hash=token_hash, purpose='reset', expires_at=expires_at)
    session.add(et)
    session.commit()
    session.refresh(et)
    reset_link = f"{settings.BACKEND_URL}/reset-password?token={raw}"
    body_text = f"Hi {user.username},\n\nReset your password by visiting: {reset_link}\nIf you did not request this, ignore."
    from app.utils.email import send_email_background
    send_email_background(background_tasks, user.email, "Password reset", body_text)
    return {"detail": "If an account exists, a reset email has been sent."}


class ResetBody(BaseModel):
    token: str
    new_password: str


@app.post("/reset-password")
def reset_password(body: ResetBody, session: Session = Depends(get_session)):
    token_hash = _hash_token(body.token)
    statement = select(EmailTokenModel).where(EmailTokenModel.token_hash == token_hash, EmailTokenModel.purpose == 'reset')
    et = session.exec(statement).first()
    if not et or et.used or et.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Invalid or expired token")
    statement = select(UserModel).where(UserModel.id == et.user_id)
    user = session.exec(statement).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid token")
    # update password
    user.hashed_password = get_password_hash(body.new_password)
    session.add(user)
    et.used = True
    session.add(et)
    session.commit()
    return {"detail": "Password has been reset"}

@app.post("/token", response_model=Token)
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), response: Response = None, session: Session = Depends(get_session)):
    statement = select(UserModel).where(UserModel.username == form_data.username)
    user = session.exec(statement).first()
    if not user:
        raise HTTPException(status_code=400, detail="Incorrect username or password")
    if not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect username or password")

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    # create a refresh token and set it as a Secure HttpOnly cookie
    refresh_raw = _create_refresh_token(session, user)
    cookie_max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600
    response.set_cookie(
        key="refresh_token",
        value=refresh_raw,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=cookie_max_age,
        path="/",
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/users/me", response_model=UserOut)
async def read_users_me(current_user: UserModel = Depends(get_current_user)):
    return UserOut(username=current_user.username, email=current_user.email, full_name=current_user.full_name, disabled=current_user.disabled)

@app.get("/")
async def root():
    return {"message": "Welcome to the User Authentication API"}


@app.on_event("startup")
def on_startup():
    init_db()


@app.post("/refresh", response_model=Token)
async def refresh_access_token(request: Request, response: Response, session: Session = Depends(get_session)):
    # Cookie-only refresh token: require HttpOnly cookie `refresh_token`.
    token_raw = request.cookies.get("refresh_token")
    if not token_raw:
        raise HTTPException(status_code=401, detail="Refresh token missing")
    token_hash = _hash_token(token_raw)
    from app.models.user import RefreshToken as RefreshTokenModel

    statement = select(RefreshTokenModel).where(RefreshTokenModel.token_hash == token_hash)
    rt = session.exec(statement).first()
    if not rt or rt.revoked or rt.expires_at < datetime.utcnow():
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    # get user
    statement = select(UserModel).where(UserModel.id == rt.user_id)
    user = session.exec(statement).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    # rotate: revoke old and create new
    _revoke_refresh_token_obj(session, rt)
    new_refresh = _create_refresh_token(session, user)
    cookie_max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600
    response.set_cookie(
        key="refresh_token",
        value=new_refresh,
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=cookie_max_age,
        path="/",
    )

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(data={"sub": user.username}, expires_delta=access_token_expires)
    # return access token and cookie is set on the injected Response
    return {"access_token": access_token, "token_type": "bearer"}


@app.post("/logout")
def logout(request: Request, response: Response, session: Session = Depends(get_session)):
    # read refresh token from cookie and revoke it, then clear cookie
    token_raw = request.cookies.get("refresh_token")
    if not token_raw:
        return {"detail": "No active session"}
    token_hash = _hash_token(token_raw)
    from app.models.user import RefreshToken as RefreshTokenModel

    statement = select(RefreshTokenModel).where(RefreshTokenModel.token_hash == token_hash)
    rt = session.exec(statement).first()
    if rt:
        _revoke_refresh_token_obj(session, rt)

    # clear cookie
    response.delete_cookie("refresh_token", path="/")
    return {"detail": "Logged out"}
