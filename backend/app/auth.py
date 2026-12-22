"""A shared password for the whole app (HTTP basic auth), until real login arrives.

Off unless APP_PASSWORD is set. Any username is accepted; only the password is checked. The browser asks for
it once and then sends it with every request to the site, including the UI's own API calls, page images and
filled PDFs, so the frontend needs no changes.
"""

import base64
import binascii
import secrets

from starlette.types import ASGIApp, Receive, Scope, Send

# The load balancer's health check can't log in.
OPEN_PATHS = frozenset({"/api/health"})


class SharedPasswordMiddleware:
    def __init__(self, app: ASGIApp, password: str) -> None:
        self.app = app
        self.password = password.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in OPEN_PATHS or self._authorized(scope):
            await self.app(scope, receive, send)
            return
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"www-authenticate", b'Basic realm="PA Autofill", charset="UTF-8"'),
                    (b"content-type", b"text/plain; charset=utf-8"),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": b"Password required.\n"})

    def _authorized(self, scope: Scope) -> bool:
        for name, value in scope["headers"]:
            if name == b"authorization":
                scheme, _, encoded = value.partition(b" ")
                if scheme.lower() != b"basic":
                    return False
                try:
                    decoded = base64.b64decode(encoded.strip(), validate=True)
                except (binascii.Error, ValueError):
                    return False
                _, _, password = decoded.partition(b":")
                return secrets.compare_digest(password, self.password)
        return False
