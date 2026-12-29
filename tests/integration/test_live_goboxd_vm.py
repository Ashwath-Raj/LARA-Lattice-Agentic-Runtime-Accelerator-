import os

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("LARA_RUN_REAL_SANDBOX_TESTS") != "true",
    reason="Requires an explicitly provisioned isolated VM running goboxd with nsjail/cgroups/network isolation",
)


@pytest.fixture
def client(monkeypatch):
    from backend.app.adapters.goboxd import GoboxdClient
    from backend.app.core.config import settings

    if os.environ.get("GOBOXD_KILL_SWITCH", "true").lower() != "false":
        pytest.fail("Live sandbox checks require explicit GOBOXD_KILL_SWITCH=false")
    monkeypatch.setattr(settings, "GOBOXD_KILL_SWITCH", False)
    return GoboxdClient(
        base_url=os.environ["GOBOXD_BASE_URL"],
        auth_token=os.environ["GOBOXD_INTERNAL_AUTH_TOKEN"],
        ca_cert_path=os.getenv("GOBOXD_TLS_CA_CERT_PATH"),
        client_cert_path=os.getenv("GOBOXD_TLS_CLIENT_CERT_PATH"),
        client_key_path=os.getenv("GOBOXD_TLS_CLIENT_KEY_PATH"),
    )


@pytest.mark.asyncio
async def test_live_vm_goboxd_execution(client):
    info = await client.get_info()
    assert info["nsjail"]["version"] != ""
    assert len(info["languages"]) > 0


@pytest.mark.asyncio
async def test_live_vm_nsjail_network_isolation_blocked(client):
    """Verify that untrusted python code cannot make outbound network requests inside nsjail."""
    payload = {
        "language": "py3",
        "source": "import urllib.request; urllib.request.urlopen('https://example.com', timeout=2)",
        "tests": [{"stdin": "", "expected_stdout": ""}],
    }
    res = await client.execute_run(payload)
    # The execution should fail inside jail due to lack of network namespace / loopback only
    assert res["status"] in ["runtime_error", "time_exceeded"]
