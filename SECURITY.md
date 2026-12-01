# Security Policy

## Supported versions
Only the latest release receives fixes.

## Reporting a vulnerability
Please **do not** open a public issue.
Use GitHub's private reporting: **Security → Report a vulnerability** on this repo.
Never include real tokens, panel credentials or user data in a report.

## Hardening checklist for operators
- Keep `.env` and `data/` private (`chmod 600` / `chmod 700`).
- Use a limited panel admin, not the sudo admin.
- Revoke the bot token in @BotFather (`/revoke`) if it ever leaks.
- Prefer panels with valid TLS certificates and enable certificate verification.
- Back up `data/` and store backups encrypted.
