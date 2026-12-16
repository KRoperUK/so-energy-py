# Agent notes (so-energy-py)

- Keep this package free of Home Assistant dependencies.
- Prefer small, typed modules: client, models, exceptions, const.
- `energyUsage` rejects ranges over one day for `HH` and over ~60 days for `DAY`;
  gas `HH` can be all null while gas `DAY` has values. `docs/api-reference.md` is
  the evidence-tagged source of truth for every endpoint and field.
- **Never retry `login()` on failure.** The lockout rules are not yet known; until
  `docs/api-reference.md` says otherwise, assume a few bad attempts lock the account.
- Credentials, tokens, account numbers, MPAN/MPRN, meter serials and addresses are
  the user's secrets: never log them, never commit them, keep them out of fixtures.
- Every endpoint, field and enum must be traceable to the decompiled app or a
  captured response (see `../AGENTS.md`). Tests run on **synthetic** fixtures via
  `aresponses`; no real data.
- Version bumps are via release-please only (do not hand-edit for releases).
