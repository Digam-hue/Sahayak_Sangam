# Security & Privacy Architecture

> [!WARNING]
> Sangam Sahayak is a hackathon MVP designed for future production hardening, not a certified public-safety deployment. Independent security and legal compliance reviews are required before real-world public deployment.

## Key Security Controls Implemented
- **Opaque QR Tokens**: QR codes carry only cryptographically random 192-bit URL tokens (`secrets.token_urlsafe(24)`). PostgreSQL stores SHA-256 `token_hash` values; sequential IDs and PII are never encoded in QR URLs.
- **Activation Gate**: Claiming an unassigned tag requires a valid sealed pack `activation_code` (stored hashed) or authorized `REG_OPERATOR` issuance. Scanning an unused tag alone cannot claim it.
- **Public Privacy Boundary**:
  - Unauthenticated `/public/tags/{token}` scans of non-missing or non-disclosed tags return neutral safety guidance with zero names, phones, or family links.
  - `/public/missing/search` pre-filters SQL queries exclusively on `public_disclosures.is_active = TRUE` joined with active `missing_reports` before scoring, preventing existence side channels for non-missing children.
- **Authentication & Session Revocation**:
  - Staff passwords use Argon2id (`argon2-cffi`).
  - Access/refresh JWTs are backed by a `sessions` table (`token_jti`). Logging out or deactivating a user immediately revokes active sessions.
  - Cookie-authenticated state-changing requests require double-submit `X-CSRF-Token` validation.
  - Production startup (`ENVIRONMENT=production`) refuses to boot if `ALLOW_DEMO_OTP=true`, `OTP_PROVIDER=mock_dev`, or default dev secrets are present.
- **Authorization**: Server-side role guards (`require_roles`), family ownership checks (`family_guardians.can_manage`), and helpdesk-scope enforcement (`staff_assignments`) run on every endpoint.
- **Transport & Cache Hygiene**: Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`) and `Cache-Control: no-store` on sensitive API paths; rate limiting on login, OTP, public search, and public tips; scrubbed append-only `audit_logs`.
