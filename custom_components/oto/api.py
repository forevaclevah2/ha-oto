"""Async client for OtO's (undocumented) cloud backend."""

from __future__ import annotations

import logging
import time
from typing import Any

import aiohttp

from .const import EMS, FIREBASE_API_KEY, IDENTITY_TOOLKIT, SCHEDULER, SECURE_TOKEN

_LOGGER = logging.getLogger(__name__)
TIMEOUT = aiohttp.ClientTimeout(total=20)


AUTH_ERRORS = {
    "EMAIL_NOT_FOUND",
    "INVALID_PASSWORD",
    "INVALID_LOGIN_CREDENTIALS",
    "INVALID_EMAIL",
    "USER_DISABLED",
}


async def _json(r: aiohttp.ClientResponse, what: str) -> Any:
    try:
        return await r.json(content_type=None)
    except ValueError as err:
        raise OtoApiError(f"{what}: response was not JSON (HTTP {r.status})") from err


class OtoAuthError(Exception):
    """Sign-in rejected."""


def _expect_list(data: Any, what: str) -> list[dict[str, Any]]:
    """An unexpected body is an error: an empty list would read as "everything was deleted"."""
    if not isinstance(data, list):
        raise OtoApiError(f"{what}: unexpected response")
    return data


class OtoApiError(Exception):
    """Any other API failure."""


class OtoClient:
    def __init__(self, session: aiohttp.ClientSession, email: str, password: str) -> None:
        self._session = session
        self._email = email
        self._password = password
        self._id_token: str | None = None
        self._refresh_token: str | None = None
        self._expiry = 0.0
        self.uid: str | None = None

    # ── auth ──────────────────────────────────────────────────────────────
    async def async_login(self) -> None:
        url = f"{IDENTITY_TOOLKIT}/accounts:signInWithPassword?key={FIREBASE_API_KEY}"
        body = {"email": self._email, "password": self._password, "returnSecureToken": True}
        async with self._session.post(url, json=body, timeout=TIMEOUT) as r:
            data = await _json(r, "sign-in")
            if r.status != 200:
                msg = str(((data or {}).get("error") or {}).get("message") or r.status)
                # Firebase answers 400 for bad logins and for rate limits; only the first needs a new password
                if r.status == 400 and msg.split(" ")[0] in AUTH_ERRORS:
                    raise OtoAuthError(msg)
                raise OtoApiError(f"sign-in: HTTP {r.status} {msg}")
        try:
            self._id_token = data["idToken"]
            self._refresh_token = data["refreshToken"]
            self.uid = data["localId"]
            self._expiry = time.monotonic() + int(data.get("expiresIn", 3600))
        except (KeyError, TypeError, ValueError) as err:
            raise OtoApiError("sign-in: unexpected response") from err

    async def _async_refresh(self) -> None:
        if not self._refresh_token:
            await self.async_login()
            return
        url = f"{SECURE_TOKEN}/token?key={FIREBASE_API_KEY}"
        form = {"grant_type": "refresh_token", "refresh_token": self._refresh_token}
        try:
            async with self._session.post(url, data=form, timeout=TIMEOUT) as r:
                if r.status != 200:
                    raise OtoApiError(f"refresh HTTP {r.status}")
                data = await r.json(content_type=None)
            self._id_token = data["id_token"]
            self._refresh_token = data["refresh_token"]
            self.uid = data["user_id"]
            self._expiry = time.monotonic() + int(data.get("expires_in", 3600))
        except (OtoApiError, aiohttp.ClientError, KeyError, ValueError):
            await self.async_login()

    async def _async_headers(self) -> dict[str, str]:
        if not self._id_token or time.monotonic() > self._expiry - 120:
            await self._async_refresh()
        return {"Authorization": f"Bearer {self._id_token}"}

    async def _async_get(self, url: str, what: str) -> Any:
        # EMS returns 400 if a GET carries Content-Type, so send none.
        # Errors name the call, not the URL: URLs carry the account and device IDs.
        for attempt in (1, 2):
            headers = await self._async_headers()
            async with self._session.get(url, headers=headers, timeout=TIMEOUT) as r:
                if r.status == 401 and attempt == 1:
                    self._id_token = None
                    continue
                if r.status != 200:
                    raise OtoApiError(f"{what}: HTTP {r.status}")
                return await _json(r, what)
        raise OtoApiError(f"{what}: unauthorized")

    # ── data ──────────────────────────────────────────────────────────────
    async def async_devices(self) -> list[dict[str, Any]]:
        await self._async_headers()
        data = await self._async_get(f"{EMS}/account/{self.uid}/devices", "devices")
        return _expect_list(data, "devices")

    async def async_zones(self, device_id: str) -> list[dict[str, Any]]:
        data = await self._async_get(f"{EMS}/account/{self.uid}/device/{device_id}/zones", "zones")
        return _expect_list(data, "zones")

    async def async_status(self, device_id: str) -> dict[str, Any]:
        data = await self._async_get(f"{EMS}/device/{device_id}/status", "status")
        return data if isinstance(data, dict) else {}

    async def async_events(self, start: str, end: str) -> list[dict[str, Any]]:
        """Run history (all devices). Range must be <= 90 days; ISO dates."""
        data = await self._async_get(f"{EMS}/account/{self.uid}/events?start={start}&end={end}", "events")
        ev = (data or {}).get("events") if isinstance(data, dict) else None
        return ev if isinstance(ev, list) else []

    # ── commands ──────────────────────────────────────────────────────────
    async def async_water_now(self, device_id: str, zone_id: str, depth_mm: float) -> dict[str, Any]:
        await self._async_headers()
        body = {"uid": self.uid, "deviceId": device_id, "zoneId": zone_id, "wateringQuantity": depth_mm}
        async with self._session.post(f"{SCHEDULER}/manual-start", json=body, timeout=TIMEOUT) as r:
            if r.status != 200:
                raise OtoApiError(f"manual-start: HTTP {r.status}")
            return await _json(r, "manual-start")

    async def async_resync(self, device_id: str) -> None:
        """Best-effort stop: regenerate and push the schedule (no real stop endpoint)."""
        headers = await self._async_headers()
        body = {"uid": self.uid, "deviceId": device_id, "shouldRegenerate": True}
        async with self._session.post(f"{SCHEDULER}/schedule", json=body, headers=headers, timeout=TIMEOUT) as r:
            if r.status != 200:
                raise OtoApiError(f"schedule push: HTTP {r.status}")
