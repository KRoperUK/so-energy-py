# API reference

> **Status: discovered from the app and confirmed live (2026-12-02 to 2026-12-08)
> for auth, account, agreements, payment schedule, meters and energy usage.**
> Every fact carries its evidence:
>
> - `[src]`: read in the app's own TypeScript/Vue source, recovered from the source
>   maps shipped in the Android app `energy.so.app` 202611.18.16. Cites the source
>   path.
> - `[bundle]`: read in the minified JS that ships in that app (inlined build values).
> - `[har]`: seen in captured traffic.
> - `[live]`: confirmed by a live call.
> - `[unverified]`: none of the above. Passed through, never relied on.
>
> The app's `src/api/**` is generated from the backend's OpenAPI spec, so paths and
> parameter names are the backend's own. The generated request and response
> interfaces are type-only and did not survive into the source maps. Field names
> below come from the code that reads them, and their types are `[unverified]` until
> a live call confirms them.

The Android app is a Capacitor WebView over the same Vue frontend as
`https://www.so.energy/myaccount` `[src]`, so the app and the web account use one
backend.

Base URL: `https://portal-api-gateway-v2.so.energy` `[bundle]` `[live]`
(`src/api/client.ts` reads it from `VITE_API_GATEWAY_2_URL`).

Every request carries these headers `[src]` (`src/api/client.ts`):

- `x-platform`: the Capacitor platform, `android`, `ios` or `web`.
- `x-app-version`: the app build, `202611.18.16` `[bundle]`.

A plain HTTP client that sends these two headers plus `Origin: https://app.so.energy`
(the Android WebView origin, `[bundle]` `capacitor.config.json`) is accepted `[live]`.
Whether `Origin` is required was not tested.

Authenticated requests also carry `Authorization: Bearer <accessToken>`. The app
adds it to every path except `/api/v1/auth/*`, where only logout gets it `[src]`
(`src/authentication/authenticateInterceptor.ts`).

Query arrays are sent as a repeated key (`a=1&a=2`) `[src]` (axios
`paramsSerializer.indexes: null`).

## Auth

The gateway runs its own email and password login. The auth code uses no external
identity provider `[src]`. No MFA, OTP, captcha or device registration was found in
the login flow `[src]`.

### `POST /api/v1/auth/login`

Body (JSON): `email`, `password`, `extendedSession` (bool). The native app always
sends `extendedSession: true` `[src]` (`src/views/myaccount/authentication/login/Login.vue`).
The request is made with credentials (cookies) `[src]`.

The response `[src]` `[live]`:

```json
{
  "accessToken": "…",
  "accessTokenExpiry": "2026-01-01T13:00:00Z",
  "sessionExpiry": "2026-07-01T12:00:00Z"
}
```

- `accessToken`: the bearer token.
- `accessTokenExpiry`: ISO 8601 UTC. One hour after login `[live]`. The app
  refreshes once now is past it `[src]` (`src/authentication/useAuthSession.ts`).
- `sessionExpiry`: ISO 8601 UTC, the end of the refresh session. Six months after
  login with `extendedSession: true` `[live]`.

Lifetimes are set by the server, not hardcoded in the app `[src]`. The figures
above come from a single observation.

Login also sets these cookies `[live]`:

| Cookie | Domain | HttpOnly |
| --- | --- | --- |
| `auth_refresh_token` | `.so.energy` | yes |
| `auth_is_logged_in` | `.so.energy` | no |
| `JSESSIONID` | gateway host | yes |
| `session-affinity-cookie` | gateway host | yes |

Errors are `response.data.errorCode`, a value of the app's `ErrorCode` enum
`[src]` (`src/api/model/errorCode.ts`):

- `invalidCredentials`: wrong email or password.
- `accountLocked`: the app shows "locked for 5 minutes due to multiple failed login
  attempts" `[src]`. How many failures trigger it is not known.

**A rejected login is never retried.**

### `POST /api/v1/auth/refresh`

Body (JSON): `{extendedSession}`. Returns the same response as login `[src]`
(`src/authentication/authenticationService.ts`) `[live]`.

Nothing in the body or headers carries a token. The refresh token travels as the
HttpOnly `auth_refresh_token` cookie set at login (domain `so.energy`, max-age
about six months). Sending that one cookie, with no `Authorization` header and
no other cookies, is enough `[live]`. The response sets `auth_refresh_token`,
`JSESSIONID` and `session-affinity-cookie` again `[live]`.

Called while the access token is still valid, refresh returns the **same** access
token and expiry, and the same refresh cookie `[live]`. So refresh only after
`accessTokenExpiry`, as the app does.

Called after `accessTokenExpiry`, refresh returns a new access token valid for
another hour, a **new** `auth_refresh_token`, and a `sessionExpiry` six months from
the refresh, so an active session never runs out `[live]`. A client must keep
whichever `auth_refresh_token` the last response set; the app's code notes that a
refresh invalidates the previous one `[src]`.

### `POST /api/v1/auth/logout`

Bearer and credentials, no body `[src]`. Returns `200` when the session cookies
are sent `[live]`; without them it returns `500` `[live]`.

### Errors and session expiry

Without a token, or with a garbage one, `GET /api/v1/customers/me` returns `403`
`[live]`. A `403` on a data call makes the app show a "log in again" dialog `[src]`
(`src/authentication/handleAuthErrorInterceptor.ts`). The app has no global `401`
handling `[src]`. Whether an *expired* token also gets `403` is `[unverified]`.

Error bodies look like this `[live]`:

```json
{
  "sessionId": "…",
  "traceId": "…",
  "message": "…",
  "timestamp": null,
  "errorCategory": "…",
  "errorCode": "999",
  "fields": [],
  "causes": []
}
```

`errorCode` is a string.

## Account model

1. `GET /api/v1/customers/me` returns `customerID` (int), `accountIDs` (list of
   int) and `accountIDLastVisited` (int) `[live]`. The app works on
   `accountIDLastVisited` `[src]` (`src/lib/useGetAccountId.ts`). The response also
   carries the customer's name, email, phones and postal address. A client must
   not keep or log those.
2. Every data call is scoped as `/api/v{1,2}/accounts/{accountId}/…`. Meter points
   for both fuels come from that account's `/meters` and `/agreements`.

## Data (all `GET`, Bearer)

| Path | Query | Model | Evidence |
| --- | --- | --- | --- |
| `/api/v1/customers/me` | — | `GetCustomerResponse` | `[src]` `[live]` |
| `/api/v1/accounts/{accountId}` | — | `GetAccountResponse` | `[src]` `[live]` |
| `/api/v1/accounts/{accountId}/agreements` | — | `AgreementsResponse[]` | `[src]` `[live]` |
| `/api/v1/accounts/{accountId}/meters` | — | `MeterResponse[]` | `[src]` `[live]`; `[]` before supply starts |
| `/api/v2/accounts/{accountId}/energyUsage` | `fromDate`, `toDate`, `granularity` | `EnergyUsageResponse` | `[src]` `[live]`; `500` before supply starts |
| `/api/v2/accounts/{accountId}/paymentScheduleDetails` | — | `PaymentScheduleDetails` | `[src]` `[live]` |
| `/api/v2/accounts/{accountId}/transactions` | `offset`, `limit` | `GetTransactionsResponse` | `[src]` `api/payments/payments.ts` |
| `/api/v2/accounts/{accountId}/bills` | — | `BillSummary[]` | `[src]` `api/bill/bill.ts` |
| `/api/v2/accounts/{accountId}/bills/{billId}/download` | — | `BillFileLinkResponse` (`link`, `id`) | `[src]` `api/bill/bill.ts` |
| `/api/v1/accounts/{accountId}/state` | — | `AccountStates` (string enums) | `[src]` `api/account-state/account-state.ts` `[har]` |
| `/api/v1/accounts/{accountId}/alerts-banners` | `alertTag` | `{alerts[], marketingBanner}` | `[src]` `api/alerts/alerts.ts` `[har]` |
| `/api/v1/meterpoints/{meterpointId}/estimatedUsage` | — | `{meterpointId, meterpointType, rates[]}` | `[src]` `api/meter-point/meter-point.ts` `[har]` |

### Agreements: the tariff

There is one agreement per fuel and meter point. The fields the app reads come
from `[src]` (`src/views/myaccount/tariff/components/agreements/TariffAgreementsDetails.vue`,
`src/lib/agreements.ts`), and the types from `[live]`:

- `agreementID` and `meterpointID`: int. `meterpointIdentifier` (str) is the
  MPAN or MPRN, which is a secret.
- `fuelType`: str, `Electricity` or `Gas`.
- `displayName` (the product name shown in the app), `tariffName`, `productCode`,
  `productRateType`: str.
- `isActive`: bool. It is `false` until the supply start date, even for the
  agreement that is about to start `[live]`. `startsInFuture` is a bool.
- `startDate`, `endDate`: ISO 8601 UTC (`2026-01-01T00:00:00Z`). A null
  `endDate` means monthly rolling `[src]`.
- `vatRate`: float, a fraction (`0.05` means 5%). It was `0.0` on a live
  electricity agreement, matching the app's note that electricity VAT drops to 0%
  `[src]` (`src/constants/tariff.ts`).
- `tariffStandingRateInPence`: float, pence per day.
- `tariffRates[]`: each entry has `name` (str, for example `standard`),
  `rateInPence` (float, pence per kWh), and `startHour` and `endHour` (null for a
  single rate) `[live]`.
- Flat per-rate copies: `tariffStandardRateInPence`, `tariffDayRateInPence` and
  `tariffNightRateInPence` (float). `isTariffMultirate` is a bool `[live]`.
- `costPerYearInPounds`, `costPerMonthInPounds`,
  `tariffEarlyTerminationChargeInPounds`: float. `tariffDurationInMonths`: int.
  `isTariffVariable`, `isExportTariff`, `isSmartPayAsYouGo`, `canRenew`: bool.
  `renewalFromDate`: str.

The unit rates and the standing charge **include VAT**. The app shows "All rates
incl. VAT." and gets the ex-VAT figure as `amount / (1 + vatRate)` `[src]`.

### Energy usage

Parameters `[src]` (`src/views/myaccount/native/usage/components/NativeUsageGraph.vue`):

- `granularity`: one of `HH`, `DAY`, `WEEK`, `MONTH`, `YEAR`.
- `fromDate`, `toDate`: ISO 8601 UTC instants taken from Europe/London period
  boundaries. `toDate` is the start of the next period.

The response is a list of series, one per fuel and meter register `[src]` `[live]`.
Each series has:

- `fuelType`: `ELECTRICITY` or `GAS`.
- `rateName`: `Standard` on a single-rate meter `[live]`. It is **capitalised
  here**, while the meter's registers say `standard`.
- `meterpointId` and `registerId` (ints; note `meterpointId`, where `/meters` says
  `meterpointID`), `granularity`, and the series' own `startDate` and `endDate`
  `[live]`.
- `values[]`, each with `startDate`, `endDate`, `kwh` and `cost`, all floats or
  null `[live]`.

Behaviour seen live (December 2026, so UTC equals UK time; BST not yet seen):

- **Units.** `kwh` is kWh for **both fuels**. Gas is already converted from m³:
  its `cost / kwh` equals the gas unit rate in p/kWh `[live]`.
- **Cost.** `cost` is in pence and is exactly `kwh × unit rate` with VAT
  included, so it **excludes the standing charge** `[live]`. Half-hourly costs
  are rounded to 2 decimal places, so their ratio wobbles around the rate.
- **Range limits.** `HH` works for up to one day per request, and any shorter
  slice. Two days or more returns `500` / `"999"` `[live]`. `DAY` works over 60
  days, but 400 days fails the same way `[live]`.
- **What has data.** Half-hourly values appear only once the meter's
  `readFrequency` is `HALF_HOURLY`. Before that, days have `DAY` totals but null
  `HH` slots `[live]`. The first day after switching lacked its first 3 slots,
  and its `DAY` total equalled the sum of the slots that had data `[live]`.
  Both meters were `HALF_HOURLY` by 2026-12-08; electricity `HH` slots were
  populated for 8-10 Dec and partial for 14 Dec, while 15 Dec was still null
  `[har]`. Gas had `DAY` totals but null `HH` slots on every day checked from
  5 to 15 Dec, including after both meters switched `[live]` `[har]` — whether
  that is settling lag or daily-only gas is `[unverified]`.
- **Today.** Today's slots fill in during the day; partial data is returned
  `[live]`.
- **Partial aggregates.** `MONTH` and `WEEK` returned null for a period that was
  still in progress, even though its days had data `[live]`.
- **Before supply.** Days before the supply start are null. Before the supply had
  started at all, this call returned `500` / `"999"` `[live]`.

### Balance and Direct Debit

- `GetAccountResponse.balance` is a float in pounds `[live]`. **Negative means in
  credit** `[src]` (`src/components/cards/native-balance-card/NativeBalanceCard.vue`).
  Other account fields `[live]`:
  - `accountID`: int.
  - `startDate`: a plain date, `2026-01-01`.
  - `closeDate`: null.
  - `isOnSupply`, `isClosed`, `isTerminating`, `isWHDEligible`: bool.

  The response also carries `accountNumber`, the supply and billing addresses and
  `primaryContact`. All of these are secrets.
- `PaymentScheduleDetails` `[live]`:

  ```json
  {
    "currentSchedule": {
      "startDate": "2026-01-01",
      "endDate": null,
      "isSeasonal": false,
      "paymentDayOfTheMonth": 1,
      "nextPaymentAmountInPounds": 0.0,
      "nextPaymentDate": "2026-02-01",
      "paymentAmount": {
        "equalPaymentAmountInPounds": 0.0,
        "summerPaymentAmountInPounds": 0.0,
        "winterPaymentAmountInPounds": 0.0
      }
    },
    "futureSchedule": null
  }
  ```

  The amounts and the day of the month are illustrative.

### Meters and latest readings

Each `MeterResponse` has these fields `[src]` `[live]`:

- `meterpointID`, `meterID` (ints).
- `isElectricity`, `isGas`, `isExportMeter`, `isSmartMeter`, `isSmet2`,
  `isFaultySmartMeter`.
- `readFrequency`: `MONTHLY`, `DAILY` or `HALF_HOURLY`. A new smart meter showed
  `DAILY` and later `HALF_HOURLY` (both meters switched on 2026-12-05 `[har]`).
  The customer switches it in the app, which calls the write
  `POST /api/v1/customers/{id}/smartMeterReadingFrequency` `[src]`.
- `unit`: the reading unit, `kWh` for electricity and `m3` for gas `[live]`
  (`null` before the supply started).
- `supplyStartDate` and `installDate`: plain dates. `simplifiedSupplyStatus`, for
  example `ON_SUPPLY`.
- `registers[]`, each with:
  - `registerID` (int) and `digitCount`.
  - `rateName`: `day`, `night` or `standard`.
  - `lastNonEstimatedReading` and `lastSmartReading`: null, or
    `{value (float), readingDate (ISO UTC), submittedDate (null)}` `[live]`.
    Both were populated with `readingDate` 2026-12-15 `[har]`.
- Also: `meterpointType`, `meterType`, `profileClass`, `gspGroup`,
  `pendingSubmissionStatus`, `hasMeterTechnicalDetails`, the opening-reading
  window and `switch*` fields.

**Secrets:** `meterpointIdentifier` (MPAN/MPRN), `meterIdentifier`,
`serialNumber` and `registerIdentifier` identify the meter. The library doesn't
keep them.

## Data quirks

- **Pence and pounds are mixed.** Tariff fields named `…InPence` are in pence. In
  energy usage, `cost` is in pence: the app divides it by 100 for display. Fields
  named `…InPounds` and the account `balance` are in pounds `[src]`.
- **Timezone.** Usage `startDate` and `endDate` are converted to Europe/London for
  display. A clock-change day has 46 or 50 half-hours, and the app pads the
  missing hour in spring `[src]` (`src/lib/useUsageGraph.ts`).
- A null `kwh` or `cost` means no data for that slot `[src]` `[live]`.
- **Not yet known** `[unverified]`:
  - BST behaviour: whether `DAY` values start at 23:00Z in summer, and whether
    a clock-change day can be fetched as one `HH` request;
  - how far back usage goes for a long-standing account;
  - rate limits. None were hit over about 30 requests in a few minutes.

### Other read-only endpoints seen in the 2026-12-16 web HAR `[har]`

Shapes only; values are account-specific and stay out of the repo. These are
documented for future data sources and are not wrapped yet.

- `GET /api/v1/accounts/{accountId}/state` → 14 string fields: `smartPayAsYouGo`,
  `reads`, `directDebit`, `agreements`, `openingMeterReading`, `complaints`,
  `meterAppointment`, `billGeneration`, `brokerRenewal`, `flexMarketSubscription`,
  `smartCharging`, `securityDeposit`, `directDebitSetup`, `supply`. Observed
  values include `reads: submittedRecently`, `directDebit: activeFixed`,
  `agreements: unknown`, `openingMeterReading: allSubmitted`,
  `supply: onboardedRecently`, `billGeneration: noBillNewAccount`.
- `GET /api/v1/meterpoints/{meterpointId}/estimatedUsage` →
  `{meterpointId, meterpointType: "mpan"|"mprn", rates: [{usage, name}]}`. The web
  UI renders `usage` as annual kWh ("X kWh a year") and fetches it during
  onboarding / when there are no smart meters (`MeterpointEstimates.vue`,
  `useGetEstimatedAnnualEnergyUsage.ts`).
- `GET /api/v1/accounts/{accountId}/alerts-banners?alertTag=tariff` →
  `{alerts: [{name, severity, title, subtitle, isDismissible, tags, buttonText,
  buttonLink, actionTag, meterPoints}], marketingBanner}`. Observed one `info`
  tariff price-cap notice.
- Loyalty (no app source in the APK maps; `[har]` only):
  - `GET /api/v1/accounts/{accountId}/loyalty/status?entries=false&draws=false` →
    `{tenureInMonths, joinedDate, entries, enrolled, entriesBySource: {tenure,
    renewal, fixing, moveWithUs, soAnniversary, referAFriend}, excluded, draws,
    enrolledAt}`.
  - `GET /api/v1/loyalty/draw` → `{name, displayName, startDateTime,
    entryDeadlineDateTime, completionDateTime, status}`.
  - `GET /api/v1/accounts/{accountId}/loyalty/draw` → `{eligibleForDraw,
    alreadyEntered, rewards: [{name, quantity}], drawAllowsEntries}`.
- `GET /api/v1/config/featureFlags` (no auth) returns 22 boolean feature flags.

### Older gateway still live `[har]`

`https://portal-api-gateway.so.energy` still answers for the legacy `/myaccount`
pages, with different shapes from the v2 gateway:

- `GET /api/v1/status` → `userSignedIn, email, admin, accountUnlocked,
  accountRestricted, accountClosed, multipleAccounts, accountCanRenew,
  blacklistedVoucher, referDisabledGlobally, firstName, lastName,
  juniferAccountNumber, onVariableContract, smbpData{eligible, booked, failed,
  bookingData}, hasOutstandingDeposit`.
- `GET /api/v1/last_reading_status?meter_point_id={meterpointId}` →
  `submissionTime, meterReadingSubmissionStatus, submissionValues[{value, type,
  date, meterType}]` (both meters showed `SUBMITTED`).
- `GET /smart-meter/meter-point/meter-reading-frequency?mpxns={mpxn,mpxn}` →
  `{"frequency-consent": [{meter-point-id, frequency, mpxn, fromDt}]}`; both
  meters showed `Half-Hourly` from 2026-12-05.
- `POST /api/v1/auth/refresh` also exists here with a different response shape
  (`email, token, refresh_token, exp, refresh_token_exp, last_login_at`).

## Not yet wrapped

- `POST /api/v2/accounts/{accountId}/readings`: a paginated reading-history
  search. Its request body is not recovered and the app never calls it, so it is
  not wrapped.
- Write paths, never called by this library:
  - `POST …/submitReadings` and `POST …/submitReadingsWithoutMeterTechnicalDetails`
  - payments and Direct Debit set-up
  - `PATCH /api/v1/customers/{customerId}`, which sets `accountIDLastVisited`
  - renewals, quotes and preference updates
- Other reads (`/state`, `/alerts-banners`, `/unbilled`, `/bills`,
  `/bills/final`, `/transactions`, `/directDebits/current`,
  `/meterpoints/{id}/estimatedUsage`, `/meterpoints/{id}/averageHHConsumption`,
  `/meterpoints/{id}/averageHHConsumption/shiftedCustomerProfile`, and the
  legacy gateway routes above) are not wrapped yet.
