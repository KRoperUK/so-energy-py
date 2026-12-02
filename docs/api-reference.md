# API reference

> **Status: discovered from the app, not yet confirmed live.** Every fact carries
> its evidence:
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

Base URL: `https://portal-api-gateway-v2.so.energy` `[bundle]` (`src/api/client.ts`
reads it from `VITE_API_GATEWAY_2_URL`).

Every request carries these headers `[src]` (`src/api/client.ts`):

- `x-platform`: the Capacitor platform, `android`, `ios` or `web`.
- `x-app-version`: the app build, `202611.18.16` `[bundle]`.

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

The app reads these response fields `[src]` (`src/authentication/useAuthSession.ts`):

| Field | Meaning in the app |
| --- | --- |
| `accessToken` | bearer token |
| `accessTokenExpiry` | date; the app refreshes once now is past it |
| `sessionExpiry` | date; end of the refresh session |

Token lifetimes are set by the server only and are not hardcoded in the app `[src]`.

Errors are `response.data.errorCode`, a value of the app's `ErrorCode` enum
`[src]` (`src/api/model/errorCode.ts`):

- `invalidCredentials`: wrong email or password.
- `accountLocked`: the app shows "locked for 5 minutes due to multiple failed login
  attempts" `[src]`. How many failures trigger it is not known.

**A rejected login is never retried.**

### `POST /api/v1/auth/refresh`

Body (JSON): `{extendedSession}`. Sent with credentials. Returns the same response
as login `[src]` (`src/authentication/authenticationService.ts`). The request
carries no token in the body or headers, so the refresh token must travel in a
server-set cookie. That is inferred; the cookie's name is not in the client code
`[unverified]`. A client therefore needs a cookie jar for the gateway host.

### `POST /api/v1/auth/logout`

Bearer and credentials, no body `[src]`.

### Session errors on data calls

A `403` on a data call makes the app show a "log in again" dialog `[src]`
(`src/authentication/handleAuthErrorInterceptor.ts`). The app has no global `401`
handling `[src]`. Which status an expired token actually gets is `[unverified]`.

## Account model

1. `GET /api/v1/customers/me` returns `accountIDs` (list), `accountIDLastVisited`
   and `customerID` `[src]`. The app works on `accountIDLastVisited` `[src]`
   (`src/lib/useGetAccountId.ts`).
2. Every data call is scoped as `/api/v{1,2}/accounts/{accountId}/…`. Meter points
   for both fuels come from that account's `/meters` and `/agreements`.

## Data (all `GET`, Bearer)

| Path | Query | Model | Evidence |
| --- | --- | --- | --- |
| `/api/v1/customers/me` | — | `GetCustomerResponse` | `[src]` `api/customer/customer.ts` |
| `/api/v1/accounts/{accountId}` | — | `GetAccountResponse` | `[src]` `api/account/account.ts` |
| `/api/v1/accounts/{accountId}/agreements` | — | `AgreementsResponse[]` | `[src]` `api/account/account.ts` |
| `/api/v1/accounts/{accountId}/meters` | — | `MeterResponse[]` | `[src]` `api/account/account.ts` |
| `/api/v2/accounts/{accountId}/energyUsage` | `fromDate`, `toDate`, `granularity` | `EnergyUsageResponse` | `[src]` `api/energy-usage/energy-usage.ts` |
| `/api/v2/accounts/{accountId}/paymentScheduleDetails` | — | `PaymentScheduleDetails` | `[src]` `api/payments/payments.ts` |
| `/api/v2/accounts/{accountId}/transactions` | `offset`, `limit` | `GetTransactionsResponse` | `[src]` `api/payments/payments.ts` |
| `/api/v2/accounts/{accountId}/bills` | — | `BillSummary[]` | `[src]` `api/bill/bill.ts` |
| `/api/v2/accounts/{accountId}/bills/{billId}/download` | — | `BillFileLinkResponse` (`link`, `id`) | `[src]` `api/bill/bill.ts` |

### Agreements: the tariff

There is one agreement per fuel and meter point. The fields the app reads `[src]`
(`src/views/myaccount/tariff/components/agreements/TariffAgreementsDetails.vue`,
`src/lib/agreements.ts`):

- `fuelType`: `Electricity` or `Gas`.
- `isActive`, `startDate`, `endDate`. A null `endDate` means monthly rolling.
- `displayName`.
- `vatRate`: a fraction, so `0.05` means 5%.
- `tariffStandingRateInPence`: pence per day.
- `tariffRates[]`, each with `name`, `rateInPence` (pence per kWh), `startHour` and
  `endHour`.
- `meterpointID`.

The unit rates and the standing charge **include VAT**. The app shows "All rates
incl. VAT." and gets the ex-VAT figure as `amount / (1 + vatRate)` `[src]`.

### Energy usage

Parameters `[src]` (`src/views/myaccount/native/usage/components/NativeUsageGraph.vue`):

- `granularity`: one of `HH`, `DAY`, `WEEK`, `MONTH`, `YEAR`.
- `fromDate`, `toDate`: ISO 8601 UTC instants taken from Europe/London period
  boundaries. `toDate` is the start of the next period.

The response is a list of series `[src]` (`src/lib/useUsageGraph.ts`). Each series
has:

- `fuelType`: `ELECTRICITY` or `GAS`.
- `rateName`: `day`, `night` or `standard`.
- `values[]`, each with `startDate`, `endDate`, `kwh` and `cost`.

### Balance and Direct Debit

- `GetAccountResponse.balance` is in pounds. **Negative means in credit** `[src]`
  (`src/components/cards/native-balance-card/NativeBalanceCard.vue`).
- The next Direct Debit is `PaymentScheduleDetails.currentSchedule.nextPaymentAmountInPounds`
  and `.nextPaymentDate` `[src]`.

### Meters and latest readings

Each `MeterResponse` has these fields `[src]`:

- `isElectricity`, `isGas`, `isExportMeter`, `isSmartMeter`.
- `readFrequency`: `MONTHLY`, `DAILY` or `HALF_HOURLY`.
- `registers[]`, each with:
  - `registerID`.
  - `rateName`: `day`, `night` or `standard`.
  - `lastNonEstimatedReading`, with `value`, `readingDate` and `submittedDate`.
  - `lastSmartReading`.

## Data quirks

- **Pence and pounds are mixed.** Tariff fields named `…InPence` are in pence. In
  energy usage, `cost` is in pence: the app divides it by 100 for display. Fields
  named `…InPounds` and the account `balance` are in pounds `[src]`.
- **Timezone.** Usage `startDate` and `endDate` are converted to Europe/London for
  display. A clock-change day has 46 or 50 half-hours, and the app pads the
  missing hour in spring `[src]` (`src/lib/useUsageGraph.ts`).
- A null `kwh` or `cost` means no data for that slot `[src]`.
- **Not yet known** `[unverified]`:
  - whether usage `cost` includes VAT or the standing charge;
  - whether gas `kwh` is already converted from m³ (the app labels both fuels kWh);
  - how far back usage goes. The app only looks back 14 days to find the last day
    with data `[src]` (`src/views/myaccount/energy-usage/useDaysMissing.ts`).

## Not yet wrapped

- `POST /api/v2/accounts/{accountId}/readings`: a paginated reading-history
  search. Its request body is not recovered and the app never calls it, so it is
  not wrapped.
- Write paths, never called by this library:
  - `POST …/submitReadings` and `POST …/submitReadingsWithoutMeterTechnicalDetails`
  - payments and Direct Debit set-up
  - `PATCH /api/v1/customers/{customerId}`, which sets `accountIDLastVisited`
  - renewals, quotes and preference updates
- Other reads (`/state`, `/alerts-banners`, `/unbilled`, `/meterpoints/{id}/estimatedUsage`,
  `/meterpoints/{id}/averageHHConsumption`, `/directDebits/current`) are not needed
  yet.
