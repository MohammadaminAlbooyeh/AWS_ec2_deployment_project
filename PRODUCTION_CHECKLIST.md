# Production Deployment Checklist

Complete this checklist before deploying to production.

## Pre-Deployment

### Environment & Secrets
- [ ] Generate strong `SECRET_KEY` (min 32 characters)
  ```bash
  python -c "import secrets; print(secrets.token_urlsafe(32))"
  ```
- [ ] Set `DATABASE_URL` to production PostgreSQL
- [ ] Configure SMTP credentials (Gmail, SendGrid, AWS SES)
- [ ] Set `SECURE_COOKIES=True` (HTTPS required)
- [ ] Set `DEBUG=False`
- [ ] Store all secrets in vault/secrets manager (not .env file)

### Application
- [ ] Review and update `.env` configuration
- [ ] Run full test suite: `pytest tests/ -v`
- [ ] Run security check: `bandit -r app`
- [ ] Check for vulnerabilities: `safety check`
- [ ] Update dependencies: `pip list --outdated`

### Database
- [ ] Test database connection
- [ ] Run migrations: `alembic upgrade head`
- [ ] Verify schema is correct: `alembic current`
- [ ] Set up automated backups
- [ ] Test backup/restore procedure
- [ ] Enable database connection pooling

### Frontend
- [ ] Set `VITE_API_URL` to production backend
- [ ] Build frontend: `npm run build`
- [ ] Test in production build: `npm run preview`
- [ ] Verify CORS settings allow frontend domain
- [ ] Enable minification and tree-shaking

## Infrastructure

### Docker/Container
- [ ] Build Docker image: `docker build -t auth-api:latest .`
- [ ] Test locally: `docker run -p 8000:8000 auth-api:latest`
- [ ] Push to registry: `docker push your-registry/auth-api:latest`
- [ ] Configure health checks
- [ ] Set resource limits (memory, CPU)

### Networking
- [ ] Configure HTTPS/TLS certificate (Let's Encrypt)
- [ ] Set up reverse proxy (nginx, CloudFront)
- [ ] Enable HTTP/2
- [ ] Configure CORS properly (specific origins, not wildcard)
- [ ] Set up firewall rules

### Monitoring
- [ ] Configure error tracking (Sentry)
- [ ] Set up application logging (CloudWatch, DataDog, etc.)
- [ ] Configure alerts for errors and anomalies
- [ ] Set up uptime monitoring
- [ ] Configure performance monitoring (APM)

## Security Hardening

### API Security
- [ ] Enable rate limiting (review limits)
- [ ] Implement request timeout (30-60 seconds)
- [ ] Add request size limits
- [ ] Validate all inputs
- [ ] Implement CSRF tokens (if applicable)
- [ ] Set security headers:
  ```
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  X-XSS-Protection: 1; mode=block
  Strict-Transport-Security: max-age=31536000
  Content-Security-Policy: ...
  ```

### Password & Tokens
- [ ] Verify password minimum length (8+ characters)
- [ ] Verify access token expiration (15-30 min)
- [ ] Verify refresh token expiration (7-30 days)
- [ ] Test token refresh flow
- [ ] Test token revocation on logout

### Database
- [ ] Use encrypted connections (SSL/TLS)
- [ ] Create limited IAM user (not admin)
- [ ] Enable database audit logging
- [ ] Set up automatic backups (daily)
- [ ] Test backup restoration

### Email
- [ ] Test email verification flow
- [ ] Test password reset flow
- [ ] Verify sender reputation (SPF, DKIM, DMARC)
- [ ] Set up bounce/complaint handling
- [ ] Monitor email delivery rates

## Deployment Process

### Pre-Deployment
- [ ] Create release notes
- [ ] Tag commit with version: `git tag v1.0.0`
- [ ] Create GitHub release
- [ ] Notify team of deployment window

### During Deployment
- [ ] Have rollback plan ready
- [ ] Deploy to staging first
- [ ] Run smoke tests on staging
- [ ] Deploy to production
- [ ] Verify all services are healthy
- [ ] Run post-deployment tests

### Post-Deployment
- [ ] Monitor error logs (first hour)
- [ ] Monitor application metrics
- [ ] Verify email sending works
- [ ] Test login/registration flows
- [ ] Test password reset
- [ ] Check token refresh works
- [ ] Monitor database performance
- [ ] Update monitoring dashboards

## Operations

### Daily
- [ ] Monitor error logs
- [ ] Check application health
- [ ] Verify automated backups ran

### Weekly
- [ ] Review authentication logs
- [ ] Check rate limiting effectiveness
- [ ] Review security alerts
- [ ] Verify email delivery

### Monthly
- [ ] Run full backup/restore test
- [ ] Update dependencies (patch versions)
- [ ] Security audit of access logs
- [ ] Performance optimization review
- [ ] Clean up expired tokens: `python -m app.cleanup`

### Quarterly
- [ ] Update minor/major dependencies
- [ ] Security penetration testing
- [ ] Database optimization
- [ ] Review and update security policies
- [ ] Audit user accounts (disabled, inactive)

## Scaling Considerations

### Database
- [ ] Enable read replicas for load distribution
- [ ] Set up connection pooling (PgBouncer)
- [ ] Consider database sharding if user base grows

### API
- [ ] Configure horizontal scaling (load balancer)
- [ ] Use CDN for static assets
- [ ] Consider caching layer (Redis for sessions)
- [ ] Monitor queue for background tasks

### Email
- [ ] Consider dedicated email queue (Celery, RQ)
- [ ] Use SMTP rate limiting
- [ ] Monitor bounce rates

## Security Audit Checklist

### Code Review
- [ ] SQL injection prevention verified
- [ ] XSS protection verified
- [ ] CSRF tokens implemented (if needed)
- [ ] Authentication properly validated
- [ ] Authorization checks in place

### Dependency Security
- [ ] No known CVEs in dependencies
- [ ] Only approved versions used
- [ ] Regular updates scheduled

### Secrets Management
- [ ] No hardcoded secrets in code
- [ ] All secrets in vault
- [ ] Secret rotation scheduled
- [ ] Access logs for secrets access

### Audit Logging
- [ ] Login attempts logged
- [ ] Failed auth logged
- [ ] Password changes logged
- [ ] Admin actions logged

## Post-Launch Support

### Documentation
- [ ] API documentation updated
- [ ] Runbook created for common operations
- [ ] Troubleshooting guide created
- [ ] Architecture diagram created

### On-Call
- [ ] Define on-call schedule
- [ ] Document escalation procedures
- [ ] Create incident response plan
- [ ] Document how to rollback

---

**Deployment Date:** _______________  
**Deployed By:** _______________  
**Status:** [ ] Ready [ ] In Progress [ ] Completed

**Notes:**
_________________________________________________________________
_________________________________________________________________
_________________________________________________________________