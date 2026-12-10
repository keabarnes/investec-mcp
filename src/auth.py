"""A shared bearer token for the HTTP transports.

When MCP_AUTH_TOKEN is set, every HTTP request must carry
`Authorization: Bearer <token>`; anything else gets 401 before it reaches the
MCP app. This suits a single owner whose clients can send a fixed header,
such as a Claude custom connector with a request header.

Serving beyond this machine without a token is refused at startup: binding to
a non-loopback HOST, or accepting ALLOWED_HOSTS from a reverse proxy, both mean
other machines can reach the server, and it holds banking credentials.
"""
import hmac
import os

from starlette.types import ASGIApp, Receive, Scope, Send

_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def auth_token_from_env() -> str | None:
    """MCP_AUTH_TOKEN, or None when unset or blank."""
    token = os.getenv("MCP_AUTH_TOKEN", "").strip()
    return token or None


def require_token_beyond_localhost(host: str, token: str | None) -> None:
    """Refuse to serve other machines without a token."""
    behind_proxy = bool(os.getenv("ALLOWED_HOSTS", "").strip())
    if token is None and (host not in _LOOPBACK or behind_proxy):
        raise SystemExit(
            "investec-mcp: MCP_AUTH_TOKEN must be set when HOST is not loopback "
            "or ALLOWED_HOSTS is set, since other machines can then reach the server"
        )


class BearerAuth:
    """ASGI middleware: 401 unless the request carries the expected bearer token."""

    def __init__(self, app: ASGIApp, token: str):
        self.app = app
        self.expected = f"Bearer {token}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            supplied = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(supplied, self.expected):
                await send({
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [(b"content-type", b"text/plain"), (b"www-authenticate", b"Bearer")],
                })
                await send({"type": "http.response.body", "body": b"unauthorized\n"})
                return
        await self.app(scope, receive, send)
