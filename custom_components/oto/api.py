"""Async client for OtO's (undocumented) cloud backend."""
from __future__ import annotations

import logging
import time
from typing import Any

import aiohttp

from .const import EMS, FIREBASE_API_KEY, IDENTITY_TOOLKIT, SCHEDULER, SECURE_TOKEN

_LOGGER = logging.getLogger(__name__)
TIMEOUT = aiohttp.ClientTimeout(total=20)


class OtoAuthError(Exception):
    """Sign-in rejected."""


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
            data = await r.json(content_type=None)
            if r.status != 200:
                msg = (data or {}).get("error", {}).get("message", r.status)
                if r.status == 400:
                    raise OtoAuthError(str(msg))
                raise OtoApiError(f"sign-in HTTP {r.status}: {msg}")
        self._id_token = data["idToken"]
        self._refresh_token = data["refreshToken"]
        self.uid = data["localId"]
        self._expiry = time.monotonic() + int(data.get("expiresIn", 3600))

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
        except (OtoApiError, aiohttp.ClientError, KeyError):
            await self.async_login()

    async def _async_headers(self) -> dict[str, str]:
        if not self._id_token or time.monotonic() > self._expiry - 120:
            await self._async_refresh()
        return {"Authorization": f"Bearer {self._id_token}"}

    async def _async_get(self, url: str) -> Any:
        # EMS returns 400 if a GET carries Content-Type, so send none.
        for attempt in (1, 2):
            headers = await self._async_headers()
            async with self._session.get(url, headers=headers, timeout=TIMEOUT) as r:
                if r.status == 401 and attempt == 1:
                    self._id_token = None
                    continue
                if r.status != 200:
                    raise OtoApiError(f"GET {url.split('.app')[-1]} HTTP {r.status}: {(await r.text())[:200]}")
                return await r.json(content_type=None)
        raise OtoApiError("unauthorized")

    # ── data ──────────────────────────────────────────────────────────────
    async def async_devices(self) -> list[dict[str, Any]]:
        await self._async_headers()
        data = await self._async_get(f"{EMS}/account/{self.uid}/devices")
        return data if isinstance(data, list) else []

    async def async_zones(self, device_id: str) -> list[dict[str, Any]]:
        data = await self._async_get(f"{EMS}/account/{self.uid}/device/{device_id}/zones")
        return data if isinstance(data, list) else []

    async def async_status(self, device_id: str) -> dict[str, Any]:
        data = await self._async_get(f"{EMS}/device/{device_id}/status")
        return data if isinstance(data, dict) else {}

    async def async_events(self, start: str, end: str) -> list[dict[str, Any]]:
        """Run history (all devices). Range must be <= 90 days; ISO dates."""
        data = await self._async_get(f"{EMS}/account/{self.uid}/events?start={start}&end={end}")
        ev = (data or {}).get("events") if isinstance(data, dict) else None
        return ev if isinstance(ev, list) else []

    # ── commands ──────────────────────────────────────────────────────────
    async def async_water_now(self, device_id: str, zone_id: str, depth_mm: float) -> dict[str, Any]:
        await self._async_headers()
        body = {"uid": self.uid, "deviceId": device_id, "zoneId": zone_id, "wateringQuantity": depth_mm}
        async with self._session.post(f"{SCHEDULER}/manual-start", json=body, timeout=TIMEOUT) as r:
            if r.status != 200:
                raise OtoApiError(f"manual-start HTTP {r.status}: {(await r.text())[:200]}")
            return await r.json(content_type=None)

    async def async_resync(self, device_id: str) -> None:
        """Best-effort stop: regenerate and push the schedule (no real stop endpoint)."""
        headers = await self._async_headers()
        body = {"uid": self.uid, "deviceId": device_id, "shouldRegenerate": True}
        async with self._session.post(f"{SCHEDULER}/schedule", json=body, headers=headers, timeout=TIMEOUT) as r:
            if r.status != 200:
                raise OtoApiError(f"schedule push HTTP {r.status}: {(await r.text())[:200]}")
