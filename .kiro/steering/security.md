# Security & Compliance Standards

## 1. Authentication & Authorization

### Password Security
- **Hashing:** Argon2id with:
  - Time cost: 2 iterations
  - Memory cost: 65536 KiB
  - Parallelism: 4 threads
- **Minimum length:** 12 characters
- **Complexity:** Enforced but not arbitrary (avoid special char requirements)
- **Expiration:** No forced expiration, but encourage change after 90 days
- **History:** Prevent reuse of last 5 passwords
- **Reset:** Secure, single-use token valid for 24 hours only

### JSON Web Tokens (JWT)
```
Access Token:
  - TTL: 15 minutes
  - Algorithm: HS256
  - Claims: user_id, role, permissions, issued_at, expires_at
  - Signed with strong secret (≥256 bits)

Refresh Token:
  - TTL: 14 days
  - Stored in HTTP-only cookie
  - Rotates on use (new refresh token issued with each access)
  - Family tracking: Reuse of old refresh token revokes entire family
  - Device tracking: Optional device fingerprint for detection

Session Token:
  - Maps to refresh token family
  - Invalidated on logout or max age
  - Invalidated if unusual activity detected
```

### Multi-Factor Authentication (Optional)
```
Supported Methods:
  - TOTP (Time-based One-Time Password): Google Authenticator, Authy
  - SMS (optional for India): 6-digit code
  - Backup codes: 10 single-use codes generated during setup

Requirement:
  - Optional for users
  - Mandatory for admin accounts
  - Mandatory for financial transactions (future)

Enforcement:
  - Valid for 30 days per device
  - Re-prompt on new device
  - Required for sensitive operations
```

### Role-Based Access Control (RBAC)
```
Roles:
  - USER: Standard user, can view own portfolio, create trades
  - ANALYST: Can view all public data, create analysis
  - ADMIN: Full system access, user management, settings

Permissions Matrix:
  - View instruments: USER
  - Create portfolio: USER
  - Edit own portfolio: USER
  - View others' portfolio: ANALYST (aggregated), ADMIN
  - View market data: USER
  - Modify settings: ADMIN
  - Manage users: ADMIN
  - View audit logs: ADMIN
  - Manage models: ADMIN
  - Approve model promotions: ADMIN

Enforcement:
  - Backend: Every endpoint validates permissions
  - Frontend: Hide unauthorized UI elements
  - Logging: Every permission denied is logged
```

## 2. Data Protection

### Encryption

**At Rest:**
```
- Fernet symmetric encryption for sensitive fields
- Key rotation policy: Every 90 days
- Key storage: Environment variable or external secret manager
- Fields encrypted: API keys, passwords, personal data
```

**In Transit:**
```
- HTTPS/TLS 1.3 minimum (all connections)
- Perfect forward secrecy enabled
- Strong cipher suites only
- Certificate pinning for critical APIs (future)
```

**Database:**
```
- PostgreSQL connections over SSL/TLS
- Row-level encryption for sensitive tables (future)
- Never log sensitive data
```

### Field-Level Encryption
```python
# Example: Encrypt broker credentials
class BrokerCredential(Base):
    __tablename__ = "broker_credentials"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    api_key = Column(EncryptedString(), nullable=False)  # Encrypted
    api_secret = Column(EncryptedString(), nullable=False)  # Encrypted
    created_at = Column(DateTime, default=utc_now)
    
    def decrypt_key(self) -> str:
        """Decrypt on demand, never store plaintext."""
        return decrypt_field(self.api_key)
```

## 3. API Security

### Input Validation
```python
# All inputs validated before processing
from pydantic import BaseModel, Field, validator

class InstrumentSearch(BaseModel):
    query: str = Field(..., min_length=1, max_length=50)
    limit: int = Field(default=10, ge=1, le=100)
    
    @validator('query')
    def validate_query(cls, v):
        # Reject suspicious patterns
        if any(char in v for char in ['<', '>', '{', '}', '`']):
            raise ValueError("Invalid characters in query")
        return v.strip().lower()
```

### Rate Limiting
```
Global:
  - 120 requests/minute per user
  - 10,000 requests/hour per user
  - 100,000 requests/day per user

Endpoint-specific:
  - Login: 5 attempts/minute per IP
  - Password reset: 3 requests/hour per email
  - API key generation: 1 per minute per user
  - Model training: 1 per hour per user

Burst allowance: 20 requests in 1 second (then throttle)

Implementation:
  - Redis-backed sliding window
  - Return 429 Too Many Requests
  - Include Retry-After header
  - Log repeat offenders
```

### SQL Injection Prevention
```
- Use parameterized queries exclusively (SQLAlchemy ORM)
- Never concatenate strings into SQL
- Validate all input against expected type
- Use prepared statements for raw SQL (rare)
- Audit raw SQL queries quarterly
```

### Cross-Site Scripting (XSS) Prevention
```
Frontend:
  - React JSX escapes by default
  - Use textContent instead of innerHTML
  - Sanitize HTML from external sources (DOMPurify)
  - Content Security Policy headers

Backend:
  - Return JSON, never HTML from APIs
  - Escape output in templates (if any)
  - Set X-Content-Type-Options: nosniff
```

### Cross-Site Request Forgery (CSRF) Prevention
```
- CSRF tokens for state-changing operations (POST, PUT, DELETE)
- Tokens generated per session, validated server-side
- SameSite=Strict cookies where possible
- Origin header validation
- Exceptions for GET requests (read-only operations)
```

## 4. Secret Management

### Environment Variables (Development)
```
Secure:
  - .env file in .gitignore (never committed)
  - .env.example with placeholder values only
  - Rotate secrets before each deployment
  - Never print secrets in logs

Pattern:
BMA_JWT_SECRET=<strong-random-value>
BMA_FIELD_ENCRYPTION_KEY=<strong-random-value>
BMA_NSE_API_KEY=<nse-credential>
BMA_BROKER_API_SECRET=<broker-credential>
```

### Production Secret Management
```
- Use AWS Secrets Manager or equivalent
- Rotate credentials every 90 days
- Enable secret rotation alerts
- Never display secrets in UI
- Audit all secret accesses

Approval:
  - Secrets require admin approval to rotate
  - Rotation logged with timestamp and approver
  - Failed rotations trigger alerts
```

### API Keys Management
```
User-Owned API Keys:
  - Generated with strong random values (256-bit)
  - Scoped to specific permissions
  - Rotatable by user (keeps old key valid for 7 days)
  - Revocable immediately
  - Deleted after 90 days inactivity
  - Last 4 characters visible in UI for reference

Monitoring:
  - Unusual API usage patterns
  - API key used from unusual locations
  - API key used after long inactivity
```

## 5. Audit & Logging

### Audit Trail
```
Events Logged:
  - User login/logout
  - Failed login attempts
  - Permission denied errors
  - Data modifications
  - Model promotions/demotions
  - Configuration changes
  - Secret access/rotation
  - Admin actions
  - Suspicious activity

For Each Event:
  - Timestamp (UTC)
  - User ID
  - Action type
  - Resource affected
  - Old value → New value
  - IP address
  - User agent
  - Status (success/failure)
  - Error message (if failed)

Retention:
  - Keep all audit logs for 7 years
  - Immutable (append-only)
  - Encrypted at rest
  - Regular integrity checks
```

### Security Logging
```
Never Log:
  - Passwords or password hashes
  - API keys or secrets
  - Credit card numbers
  - Full SSN/phone numbers
  - Sensitive personal data

Safe to Log:
  - Last 4 digits of credentials
  - Hashed user identifiers
  - Action types
  - Timestamps
  - IP addresses
  - User agents
```

## 6. Compliance & Standards

### SEBI Compliance (India)
```
Data Handling:
  - Financial data handling per SEBI guidelines
  - Segregate market data by license type
  - Display clear DEMO/DELAYED/LIVE labels
  - No guaranteed return claims
  - Clear disclaimer on predictions

Advisor Registration:
  - Not registered as financial advisor
  - Clear disclaimers on all forecasts
  - Education-only framing
  - User acknowledgment of risks

Record Keeping:
  - Maintain transaction records
  - User consent records
  - Forecast records with outcomes
  - Audit trail of all changes
```

### RBI Guidelines (if applicable)
```
If Real Money Transactions:
  - Obtain appropriate licenses
  - Regular audits
  - Segregate client funds
  - Obtain insurance
  - Regulatory reporting
```

### Privacy (India Privacy & GDPR)
```
User Rights:
  - Right to access personal data
  - Right to data portability
  - Right to deletion ("right to be forgotten")
  - Right to correct inaccurate data
  - Right to opt-out of processing

Privacy Controls:
  - Data deletion policy (backups removed after 90 days)
  - User data export (JSON format)
  - Consent tracking
  - Privacy policy version history
  - Terms of service version history
```

## 7. Infrastructure Security

### Database Security
```
Access:
  - Database credentials never in code
  - IP whitelisting for database access
  - SSL/TLS required for all connections
  - Separate read-only replica for analytics

Backups:
  - Daily automated backups
  - Backups encrypted at rest
  - Test restore procedures weekly
  - Keep 30-day retention
  - Off-site backup storage
  - Delete backups after 90 days

Monitoring:
  - Unusual query patterns
  - Failed authentication attempts
  - Slow queries (>1 second)
  - Lock contention
```

### Application Security
```
Dependencies:
  - Scan dependencies monthly for vulnerabilities
  - Use `pip audit` for Python
  - Use `npm audit` for Node.js
  - Pin exact versions in production
  - Security updates within 24 hours

Containerization:
  - Scan Docker images for vulnerabilities
  - Use minimal base images
  - Non-root user in containers
  - Read-only file system where possible
  - Secrets not embedded in images
```

### Network Security
```
Firewalls:
  - UFW or cloud firewall rules
  - Block all inbound except 443, 80
  - Whitelist admin SSH access only

DDoS Protection:
  - Rate limiting at API level
  - CloudFlare or similar protection
  - Auto-scaling for traffic spikes

Monitoring:
  - Intrusion detection system (optional)
  - NetFlow/traffic analysis
  - Alert on unusual patterns
```

## 8. Security Incident Response

### Incident Classification
```
Critical (P1):
  - Database breach
  - Private data exposure
  - Unauthorized system access
  - Malware detected
  Response: Stop all systems, incident commander, notify users, 24hr SLA

High (P2):
  - Service unavailability
  - Data corruption
  - API compromise
  Response: Immediate investigation, root cause in 4hrs, 72hr SLA

Medium (P3):
  - Configuration errors
  - Failed authentication
  - Suspicious activity
  Response: Investigate within 24hrs, 7-day SLA

Low (P4):
  - Minor configuration issues
  - Non-critical vulnerabilities
  Response: Review and fix in sprint cycle
```

### Incident Response Plan
```
1. Detect: Automated alerts + manual reports
2. Isolate: Take affected systems offline
3. Investigate: Determine scope and cause
4. Communicate: Notify stakeholders (if needed)
5. Remediate: Fix the root cause
6. Test: Verify fix and system stability
7. Document: Post-mortem and learnings
8. Follow-up: Implement preventive measures
```

## 9. Security Testing

### Regular Security Activities
```
Weekly:
  - Automated dependency scanning
  - API endpoint monitoring
  - Database backup verification

Monthly:
  - Security audit of new features
  - Penetration testing (manual)
  - Configuration review
  - Log analysis for suspicious patterns

Quarterly:
  - Full security audit
  - Vulnerability assessment
  - Disaster recovery test
  - Third-party security scan

Annually:
  - Professional penetration test
  - Security architecture review
  - Compliance audit
  - Staff security training
```

### Testing Checklist
```
Before Deployment:
 [ ] No secrets in code
 [ ] All inputs validated
 [ ] SQL injection tests passed
 [ ] XSS prevention verified
 [ ] CSRF tokens working
 [ ] Rate limiting enabled
 [ ] Authentication required
 [ ] Authorization enforced
 [ ] Logging enabled
 [ ] Error messages don't leak info
 [ ] SSL/TLS configured
 [ ] Security headers present
 [ ] Dependencies scanned
 [ ] Secrets rotated
```

## 10. Responsible Disclosure

### Bug Bounty Program (Future)
```
If public deployment:
  - Security researchers can report vulnerabilities
  - 90-day disclosure policy
  - Rewards for critical findings
  - Public hall of fame (optional)
```

### Contact
```
security@arthalens.example (not currently active)

Future email:
  - PGP key for encrypted communications
  - Response SLA: 24 hours
  - Patches released within 30 days
```

## 11. Security Headers

### Required HTTP Headers
```
Strict-Transport-Security: max-age=31536000; includeSubDomains
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
X-XSS-Protection: 1; mode=block
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: geolocation=(), microphone=(), camera=()
Content-Security-Policy: default-src 'self'; script-src 'self' cdn.example.com; style-src 'self' 'unsafe-inline'
```

## 12. Security Checklist

Before Any Production Deployment:

```
Authentication:
 [ ] Passwords hashed with Argon2
 [ ] JWTs signed and validated
 [ ] Session management working
 [ ] MFA supported (if admin)

Authorization:
 [ ] RBAC enforced server-side
 [ ] Cross-user data isolation verified
 [ ] Admin-only endpoints protected

Data Security:
 [ ] Encryption at rest enabled
 [ ] TLS in transit enforced
 [ ] Secrets not in code
 [ ] Database credentials protected

API Security:
 [ ] Input validation on all endpoints
 [ ] Rate limiting enabled
 [ ] SQL injection prevention verified
 [ ] CORS properly configured

Logging & Monitoring:
 [ ] Audit trail enabled
 [ ] No sensitive data in logs
 [ ] Alerting configured
 [ ] Log retention policy set

Compliance:
 [ ] Privacy policy in place
 [ ] Terms of service accepted
 [ ] Disclaimers displayed
 [ ] Data retention policy documented
```

