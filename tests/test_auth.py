"""MCP_AUTH_TOKEN guards the HTTP transports, and is required beyond localhost."""
import pathlib
import sys

import pytest
from starlette.testclient import TestClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from auth import BearerAuth, auth_token_from_env, require_token_beyond_localhost  # noqa: E402

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}},
}
ACCEPT = {"Accept": "application/json, text/event-stream"}


@pytest.fixture
def main_module(monkeypatch):
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: None)
    for name in ("INVESTEC_CLIENT_ID", "INVESTEC_CLIENT_SECRET", "INVESTEC_API_KEY"):
        monkeypatch.setenv(name, "dummy")  # the server's lifespan builds the client
    import main

    return main


def status_for(main_module, headers):
    app = BearerAuth(main_module.http_app("streamable-http", "127.0.0.1", None), "s3cret")
    with TestClient(app, base_url="http://localhost:8050") as client:
        response = client.post("/mcp", json=INITIALIZE, headers={**ACCEPT, **headers})
    return response.status_code


def test_right_token_is_accepted(main_module):
    assert status_for(main_module, {"Authorization": "Bearer s3cret"}) == 200


@pytest.mark.parametrize("headers", [
    {},
    {"Authorization": "Bearer wrong"},
    {"Authorization": "s3cret"},
    {"Authorization": "Basic s3cret"},
    {"X-Api-Key": "s3cret"},
])
def test_anything_else_is_rejected(main_module, headers):
    assert status_for(main_module, headers) == 401


def test_blank_token_counts_as_unset(monkeypatch):
    monkeypatch.setenv("MCP_AUTH_TOKEN", "  ")
    assert auth_token_from_env() is None


def test_loopback_without_token_is_allowed(monkeypatch):
    monkeypatch.delenv("ALLOWED_HOSTS", raising=False)
    require_token_beyond_localhost("127.0.0.1", None)


@pytest.mark.parametrize("host, allowed_hosts", [("0.0.0.0", ""), ("127.0.0.1", "pi.example.ts.net")])
def test_serving_beyond_localhost_needs_a_token(monkeypatch, host, allowed_hosts):
    monkeypatch.setenv("ALLOWED_HOSTS", allowed_hosts)
    with pytest.raises(SystemExit):
        require_token_beyond_localhost(host, None)
    require_token_beyond_localhost(host, "s3cret")
