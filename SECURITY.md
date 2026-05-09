# Security Policy

This project handles MyVaillant account credentials and exposes a long-lived
session against an undocumented cloud API. Please report security issues
**privately** rather than via public GitHub issues.

## How to report

Use GitHub's **Private Vulnerability Reporting**:
1. Go to the repository's **Security** tab.
2. Click **Report a vulnerability**.
3. Describe the issue and reproduction steps.

If Private Vulnerability Reporting is disabled, please contact the maintainer
through the email address listed on their GitHub profile.

## In scope

- Credential leakage (logs, error messages, cache files).
- Token leakage between sessions or processes.
- Bypasses of the secret redactor.
- Denial-of-service against the upstream MyVaillant API caused by this server.
- Cache poisoning that surfaces wrong data to the user.

## Out of scope

- Vulnerabilities in `myPyllant`, `mcp`, `aiohttp`, or other dependencies — please
  report those upstream.
- Issues that require local code execution as the running user.
