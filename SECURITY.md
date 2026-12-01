# Security Policy

## Supported versions

Security fixes are made against the latest release only. Please update to the
newest version before reporting a suspected vulnerability.

## What this library handles

The client uses sensitive credentials on your behalf:

- Your So Energy account **login** (email and password, or whatever the app's
  auth flow turns out to need).
- The **access and refresh tokens** returned by login.
- Your **account number**, supply point numbers (MPAN/MPRN), meter serials, and
  the account data the API returns (balance, payments, readings, usage).

The library never logs credentials or tokens, and never persists them; storage
is the caller's responsibility (e.g. the Home Assistant config entry). Login is
never retried automatically.

## Reporting a vulnerability

**Please do not open a public GitHub issue for security problems.**

Instead, report privately via GitHub's
[private vulnerability reporting](https://github.com/KRoperUK/so-energy-py/security/advisories/new)
("**Report a vulnerability**" on the repository's **Security** tab). This opens a
private advisory visible only to the maintainers.

Please include:

- A description of the issue and its impact.
- Steps to reproduce (or a proof of concept).
- The library version and Python version.

You can expect an initial acknowledgement within a few days. Once a fix is
available it will be released and, where appropriate, a security advisory will be
published crediting the reporter (unless you prefer to remain anonymous).

## Scope

This policy covers the client code in this repository. Vulnerabilities in the
So Energy service itself should be reported to So Energy.
