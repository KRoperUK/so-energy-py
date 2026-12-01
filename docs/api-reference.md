# API reference

> **Status: not yet discovered.** Fill this in during TASKS.md phase 1. Tag every
> fact with its evidence: `[jadx]` (read in the decompiled app, cite the class),
> `[har]` (seen in captured traffic), `[live]` (confirmed by a live call), or
> `[unverified]`. Never write a field, enum or path that has none of these.

Base URL: _unknown_. `api.so.energy` resolves and answers `404` at `/` `[live]`;
the web account lives at `https://www.so.energy/myaccount` `[live]`. Whether the
app uses either is not known.

## Auth

_How the app logs in (OAuth / Cognito / Auth0 / custom), the token lifetime,
refresh, MFA, and lockout rules._

## Data

| Path | Method | Body | Model | Evidence |
| --- | --- | --- | --- | --- |

## Data quirks

_Date formats, units (kWh vs Wh, pence vs pounds, VAT in or out), and timezones._

## Not yet wrapped

_Endpoints seen in the app but not implemented here._
