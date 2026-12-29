"""Bounded client for a separately provisioned goboxd isolation service."""

import asyncio
import json
import re
import ssl
from typing import Any
from urllib.parse import urlsplit

import httpx

from backend.app.core.config import settings
from backend.app.core.errors import SandboxError, SandboxTimeoutError, SandboxUnavailableError


def _invalid():
    return SandboxError("Invalid response from sandbox", code="GOBOXD_INVALID_SCHEMA")


def _output(record: dict) -> dict:
    if not isinstance(record, dict):
        raise _invalid()
    # Only pass through documented program results. Daemon diagnostics, paths and
    # private request metadata never become part of a workbench response.
    result = {}
    for key in (
        "status",
        "exit_code",
        "signal",
        "time_ms",
        "wall_time_ms",
        "memory_kb",
        "passed",
        "verdict",
    ):
        value = record.get(key)
        if isinstance(value, (int, float, bool)):
            result[key] = value
        elif isinstance(value, str) and len(value) <= 64:
            result[key] = value
    limit = settings.SANDBOX_MAX_OUTPUT_BYTES
    for field in ("stdout", "stderr"):
        if field not in record:
            continue
        if not isinstance(record[field], str):
            raise _invalid()
        encoded = record[field].encode("utf-8", errors="replace")
        if len(encoded) > limit:
            marker = "... [TRUNCATED_OUTPUT_LIMIT]"
            result[field] = encoded[: limit - len(marker)].decode("utf-8", errors="ignore") + marker
        else:
            result[field] = encoded.decode("utf-8")
    return result


class GoboxdClient:
    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
        auth_token: str | None = None,
        ca_cert_path: str | None = None,
        client_cert_path: str | None = None,
        client_key_path: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.base_url = (base_url or settings.GOBOXD_BASE_URL).rstrip("/")
        self.timeout = timeout or settings.GOBOXD_TIMEOUT_SECONDS
        self.auth_token = auth_token or settings.GOBOXD_INTERNAL_AUTH_TOKEN
        self.ca_cert_path = ca_cert_path or settings.GOBOXD_TLS_CA_CERT_PATH
        self.client_cert_path = client_cert_path or settings.GOBOXD_TLS_CLIENT_CERT_PATH
        self.client_key_path = client_key_path or settings.GOBOXD_TLS_CLIENT_KEY_PATH
        self.transport = transport

    def _get_ssl_context(self) -> ssl.SSLContext | None:
        url = urlsplit(self.base_url)
        if not url.hostname or url.username or url.password or url.query or url.fragment:
            raise SandboxUnavailableError("Invalid sandbox configuration")
        if url.scheme != "https":
            if (
                url.scheme != "http"
                or settings.production
                or url.hostname not in {"127.0.0.1", "localhost", "::1"}
                or any((self.ca_cert_path, self.client_cert_path, self.client_key_path))
            ):
                raise SandboxUnavailableError("The sandbox requires HTTPS")
            return None
        if bool(self.client_cert_path) != bool(self.client_key_path):
            raise SandboxUnavailableError("Incomplete sandbox client certificate pair")
        try:
            context = ssl.create_default_context(cafile=self.ca_cert_path)
            if self.client_cert_path:
                context.load_cert_chain(self.client_cert_path, self.client_key_path, password=b"")
            return context
        except (ValueError, OSError):
            raise SandboxUnavailableError("Sandbox TLS configuration unavailable") from None

    def _get_auth_headers(self) -> dict[str, str]:
        if not self.auth_token:
            raise SandboxError(
                "Missing sandbox credentials", code="AUTH_TOKEN_MISSING", status_code=503
            )
        return {
            "Authorization": f"Bearer {self.auth_token}",
            "Accept-Encoding": "identity",
            "User-Agent": "LARA-Runtime-ToolGateway/2.0",
        }

    async def _request(self, path: str, payload=None) -> dict[str, Any]:
        if settings.GOBOXD_KILL_SWITCH:
            raise SandboxError("Sandbox disabled", code="KILL_SWITCH_ACTIVE", status_code=403)
        timeout = self.timeout if payload is not None else min(3.0, self.timeout)
        max_bytes = 65536 + (22 * settings.SANDBOX_MAX_OUTPUT_BYTES if payload is not None else 0)
        try:
            async with (
                asyncio.timeout(timeout),
                httpx.AsyncClient(
                    transport=self.transport,
                    verify=self._get_ssl_context() or True,
                    timeout=timeout,
                    follow_redirects=False,
                    trust_env=False,
                ) as client,
                client.stream(
                    "POST" if payload is not None else "GET",
                    self.base_url + path,
                    headers=self._get_auth_headers(),
                    json=payload,
                ) as response,
            ):
                status = response.status_code
                if status == 503 and path == "/readyz":
                    return {"status": "degraded"}
                if status == 429:
                    raise SandboxUnavailableError("Sandbox is busy", code="GOBOXD_RATE_LIMITED")
                if status == 503:
                    raise SandboxUnavailableError()
                if status in {401, 403}:
                    # A failed daemon credential must not sign the workbench user out.
                    raise SandboxError(
                        "The sandbox rejected its service credentials", code="GOBOXD_UNAUTHORIZED"
                    )
                if status == 400:
                    raise SandboxError(
                        "Sandbox rejected this request",
                        code="GOBOXD_VALIDATION_ERROR",
                        status_code=422,
                    )
                if status != 200:
                    raise SandboxError("Unexpected sandbox service response")
                if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise _invalid()
                body = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=16384):
                    if len(body) + len(chunk) > max_bytes:
                        raise SandboxError("Sandbox response too large", code="GOBOXD_OUTPUT_LIMIT")
                    body.extend(chunk)
            data = json.loads(body)
            if not isinstance(data, dict):
                raise _invalid()
            return data
        except (httpx.TimeoutException, TimeoutError):
            raise SandboxTimeoutError() from None
        except (httpx.HTTPError, OSError):
            raise SandboxUnavailableError() from None
        except (ValueError, RecursionError):
            raise SandboxError(
                "Invalid sandbox response", code="GOBOXD_MALFORMED_RESPONSE"
            ) from None

    async def check_health(self) -> dict[str, Any]:
        return await self._request("/readyz")

    async def get_info(self) -> dict[str, Any]:
        return await self._request("/info")

    async def execute_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        data = await self._request("/run", payload)
        status = data.get("status")
        if not isinstance(status, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", status):
            raise _invalid()
        results = data.get("tests", [])
        if not isinstance(results, list) or len(results) > 10:
            raise _invalid()
        return {
            "status": status,
            "build": _output(data["build"]) if data.get("build") is not None else None,
            "tests": [_output(row) for row in results],
        }
