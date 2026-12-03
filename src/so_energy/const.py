"""Constants for the So Energy customer API gateway.

Read from the So Energy Android app (``energy.so.app`` 202611.18.16). These are
app-shipped values, not user secrets. See ``docs/api-reference.md``.
"""

from __future__ import annotations

BASE_URL = "https://portal-api-gateway-v2.so.energy"

# Sent on every call by the app's axios client (src/api/client.ts).
PLATFORM = "android"
APP_VERSION = "202611.18.16"

# The Android WebView's origin (capacitor.config.json server.hostname).
ORIGIN = "https://app.so.energy"
