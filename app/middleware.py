"""
Middleware for security: rate limiting, request logging, and CORS hardening.
"""
from fastapi import Request
from fastapi.responses import JSONResponse
from datetime import datetime, timedelta
from collections import defaultdict
import logging
import time

logger = logging.getLogger(__name__)


class RateLimiter:
    """Simple in-memory rate limiter by IP address."""
    
    def __init__(self, requests_limit: int, period_seconds: int):
        self.requests_limit = requests_limit
        self.period_seconds = period_seconds
        self.requests = defaultdict(list)
    
    def is_rate_limited(self, identifier: str) -> bool:
        """Check if identifier (IP, user, etc.) has exceeded rate limit."""
        now = time.time()
        cutoff = now - self.period_seconds
        
        # Clean old entries
        self.requests[identifier] = [
            timestamp for timestamp in self.requests[identifier]
            if timestamp > cutoff
        ]
        
        if len(self.requests[identifier]) >= self.requests_limit:
            return True
        
        self.requests[identifier].append(now)
        return False


class InputValidator:
    """Validate common auth inputs to prevent injection attacks."""
    
    @staticmethod
    def validate_username(username: str, max_length: int = 100) -> bool:
        """Username: alphanumeric + underscore, 3-100 chars."""
        if not username or len(username) < 3 or len(username) > max_length:
            return False
        return username.replace("_", "").isalnum()
    
    @staticmethod
    def validate_email(email: str, max_length: int = 254) -> bool:
        """Basic email validation."""
        if not email or len(email) > max_length or "@" not in email:
            return False
        local, domain = email.rsplit("@", 1)
        return len(local) > 0 and len(domain) > 2 and "." in domain
    
    @staticmethod
    def validate_password(password: str, min_length: int = 8) -> bool:
        """Password: min length, suggest complexity."""
        return len(password) >= min_length
