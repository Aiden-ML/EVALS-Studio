---
name: security-audit
description: Check code changes and API boundaries for OWASP Top 10 vulnerabilities, auth bypasses, SSRF, path traversal, and secret leaks.
---

# Security Audit Skill

When invoked via `/security-audit`, enforce the following checklist on target diffs and endpoints:

1. **Authentication & Authorization**: Verify every mutating or sensitive endpoint checks identity and resource ownership (no IDOR / missing auth guards).
2. **Injection & Unsafe Execution**: Flag raw SQL string concatenation, `shell=True`, `eval`/`exec`, and untrusted deserialization.
3. **SSRF & Path Traversal**: Verify outbound HTTP URLs block non-HTTP(S) schemes and cloud metadata IPs (`169.254.169.254`), and file paths stay strictly inside allowed root directories.
4. **Secret Hygiene**: Block hardcoded API keys, tokens, passwords, or private keys from entering source code, logs, or responses.
5. **Concurrency & Idempotency**: Flag unprotected read-modify-write state transitions on financial or inventory records.
