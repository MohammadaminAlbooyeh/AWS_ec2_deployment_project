"""
Token cleanup and maintenance utilities.
Removes expired refresh tokens and email tokens from the database.
"""
import logging
from datetime import datetime, timedelta
from sqlmodel import Session, select

from app.models.user import RefreshToken, EmailToken
from app.config import settings
from app.database import init_db, get_session_engine

logger = logging.getLogger(__name__)


def cleanup_expired_refresh_tokens(session: Session) -> int:
    """Remove expired refresh tokens from database."""
    now = datetime.utcnow()
    statement = select(RefreshToken).where(RefreshToken.expires_at < now)
    expired_tokens = session.exec(statement).all()
    
    count = len(expired_tokens)
    for token in expired_tokens:
        session.delete(token)
    
    session.commit()
    logger.info(f"Cleaned up {count} expired refresh tokens")
    return count


def cleanup_expired_email_tokens(session: Session) -> int:
    """Remove expired email verification and reset tokens."""
    now = datetime.utcnow()
    statement = select(EmailToken).where(EmailToken.expires_at < now)
    expired_tokens = session.exec(statement).all()
    
    count = len(expired_tokens)
    for token in expired_tokens:
        session.delete(token)
    
    session.commit()
    logger.info(f"Cleaned up {count} expired email tokens")
    return count


def cleanup_used_email_tokens(session: Session, days_old: int = 30) -> int:
    """Remove used email tokens older than specified days."""
    cutoff_date = datetime.utcnow() - timedelta(days=days_old)
    statement = select(EmailToken).where(
        (EmailToken.used == True) & (EmailToken.created_at < cutoff_date)
    )
    old_tokens = session.exec(statement).all()
    
    count = len(old_tokens)
    for token in old_tokens:
        session.delete(token)
    
    session.commit()
    logger.info(f"Cleaned up {count} old used email tokens")
    return count


def cleanup_revoked_refresh_tokens(session: Session, days_old: int = 30) -> int:
    """Remove revoked refresh tokens older than specified days."""
    cutoff_date = datetime.utcnow() - timedelta(days=days_old)
    statement = select(RefreshToken).where(
        (RefreshToken.revoked == True) & (RefreshToken.created_at < cutoff_date)
    )
    old_tokens = session.exec(statement).all()
    
    count = len(old_tokens)
    for token in old_tokens:
        session.delete(token)
    
    session.commit()
    logger.info(f"Cleaned up {count} old revoked refresh tokens")
    return count


def run_full_cleanup(session: Session) -> dict:
    """Run all cleanup operations."""
    logger.info("Starting full token cleanup...")
    results = {
        "expired_refresh_tokens": cleanup_expired_refresh_tokens(session),
        "expired_email_tokens": cleanup_expired_email_tokens(session),
        "old_used_email_tokens": cleanup_used_email_tokens(session),
        "old_revoked_refresh_tokens": cleanup_revoked_refresh_tokens(session),
    }
    
    total = sum(results.values())
    logger.info(f"Token cleanup completed. Total cleaned: {total}")
    return results


if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Initialize database and run cleanup
    init_db()
    engine = get_session_engine()
    with Session(engine) as session:
        results = run_full_cleanup(session)
        print("\n=== Token Cleanup Results ===")
        for key, count in results.items():
            print(f"{key}: {count}")
