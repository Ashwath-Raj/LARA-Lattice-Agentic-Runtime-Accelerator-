from unittest.mock import Mock, patch

import httpx
import pytest

from backend.app.adapters.goboxd import GoboxdClient
from backend.app.core.config import settings
from backend.app.core.errors import SandboxError, SandboxTimeoutError, SandboxUnavailableError

TOKEN = "example-only-not-a-service-key"


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setattr(settings, "GOBOXD_KILL_SWITCH", False)

    def build(handler, token=TOKEN):
        return GoboxdClient(
            base_url="https://sandbox.invalid",
            auth_token=token,
            transport=httpx.MockTransport(handler),
        )

    return build


async def test_goboxd_client_sends_bearer_token(service):
    def handle(req):
        assert req.headers["authorization"] == "Bearer " + TOKEN
        assert req.headers["user-agent"].startswith("LARA-Runtime")
        assert req.url.path == "/run"
        return httpx.Response(200, json={"status": "accepted", "tests": []})

    result = await service(handle).execute_run({"language": "py3"})
    assert result["status"] == "accepted"


async def test_goboxd_client_fails_closed_when_auth_token_missing(service):
    handler = Mock()
    with pytest.raises(SandboxError) as exc:
        await service(handler, token="").execute_run({})
    assert exc.value.code == "AUTH_TOKEN_MISSING"
    handler.assert_not_called()


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "GOBOXD_UNAUTHORIZED"),
        (403, "GOBOXD_UNAUTHORIZED"),
        (429, "GOBOXD_RATE_LIMITED"),
        (503, "SANDBOX_UNAVAILABLE"),
        (400, "GOBOXD_VALIDATION_ERROR"),
        (302, "SANDBOX_ERROR"),
    ],
)
async def test_daemon_error_stays_sanitised(service, status, code):
    with pytest.raises(SandboxError) as exc:
        await service(lambda req: httpx.Response(status, text="private diagnostic")).execute_run({})
    assert exc.value.code == code and "private diagnostic" not in str(exc.value)
    assert exc.value.status_code != 401


async def test_timeout_is_explicit(service):
    def handle(req):
        raise httpx.ReadTimeout("unavailable")

    with pytest.raises(SandboxTimeoutError):
        await service(handle).execute_run({})


async def test_goboxd_client_handles_malformed_json_response(service):
    with pytest.raises(SandboxError) as exc:
        await service(lambda req: httpx.Response(200, text="{bad")).execute_run({})
    assert exc.value.code == "GOBOXD_MALFORMED_RESPONSE"


async def test_goboxd_client_enforces_output_truncation_limits(service):
    oversized = "a" * (settings.SANDBOX_MAX_OUTPUT_BYTES + 100)
    data = {
        "status": "accepted",
        "build": {"stdout": oversized},
        "tests": [{"stderr": oversized, "private": "hidden"}],
    }
    result = await service(lambda req: httpx.Response(200, json=data)).execute_run({})
    for text in (result["build"]["stdout"], result["tests"][0]["stderr"]):
        assert len(text.encode()) <= settings.SANDBOX_MAX_OUTPUT_BYTES
        assert text.endswith("[TRUNCATED_OUTPUT_LIMIT]")
    assert "private" not in result["tests"][0]


async def test_goboxd_client_health_and_info(service):
    client = service(
        lambda req: (
            httpx.Response(503)
            if req.url.path == "/readyz"
            else httpx.Response(200, json={"languages": ["py3"]})
        )
    )
    assert (await client.check_health())["status"] == "degraded"
    assert (await client.get_info())["languages"] == ["py3"]


def test_goboxd_client_ssl_context_https():
    client = GoboxdClient(
        base_url="https://sandbox.invalid",
        ca_cert_path="ca.pem",
        client_cert_path="client.pem",
        client_key_path="client.key",
    )
    with patch("ssl.create_default_context") as context:
        assert client._get_ssl_context() == context.return_value
        context.assert_called_once_with(cafile="ca.pem")
        context.return_value.load_cert_chain.assert_called_once_with(
            "client.pem", "client.key", password=b""
        )
    with pytest.raises(SandboxUnavailableError):
        GoboxdClient(base_url="http://remote.invalid")._get_ssl_context()
