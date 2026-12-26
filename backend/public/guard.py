"""Protection for a site anyone can reach: a request allowance per visitor and the usual security headers."""

import os
import time
from collections import OrderedDict
from threading import Lock

from starlette.types import ASGIApp, Message, Receive, Scope, Send

BURST = 150  # requests a visitor can make at once (a stock page makes about 20)
REFILL = 3.0  # requests a second after that
MAX_VISITORS = 20_000

CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://s3.tradingview.com; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https://s3.tradingview.com; font-src 'self' data:; connect-src 'self'; "
    "frame-src https://s.tradingview.com https://www.tradingview.com https://www.tradingview-widget.com; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
HEADERS = [
    (b"content-security-policy", CSP.encode()),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
    (b"strict-transport-security", b"max-age=31536000"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
]


class Allowance:
    """A token bucket per visitor, held in memory: right for the single process this site runs as."""

    def __init__(self, burst: float = BURST, refill: float = REFILL, clock=time.monotonic):
        self.burst, self.refill, self.clock = burst, refill, clock
        self._d: OrderedDict[str, tuple[float, float]] = OrderedDict()
        self._lock = Lock()

    def take(self, who: str) -> float:
        """0 if the request may go ahead, otherwise the seconds until the next one may."""
        now = self.clock()
        with self._lock:
            left, at = self._d.pop(who, (self.burst, now))
            left = min(self.burst, left + (now - at) * self.refill)
            wait = 0.0 if left >= 1 else (1 - left) / self.refill
            self._d[who] = (left if wait else left - 1, now)
            while len(self._d) > MAX_VISITORS:
                self._d.popitem(last=False)
        return wait


def visitor(scope: Scope) -> str:
    """The caller's address. Behind a host's proxy (TRUST_PROXY=1) it is the last X-Forwarded-For entry, the one the
    proxy added itself; earlier entries can be made up by the caller."""
    if os.environ.get("TRUST_PROXY") == "1":
        for name, value in scope.get("headers", []):
            if name == b"x-forwarded-for":
                return value.decode("latin-1").split(",")[-1].strip()
    client = scope.get("client")
    return client[0] if client else "unknown"


class Guard:
    def __init__(self, app: ASGIApp, allowance: Allowance | None = None):
        self.app, self.allowance = app, allowance or Allowance()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), *HEADERS]
            await send(message)

        if scope["path"].startswith("/api/") and scope["path"] != "/api/health":
            wait = self.allowance.take(visitor(scope))
            if wait:
                body = b'{"detail":"Too many requests. Try again in a moment."}'
                head = [(b"content-type", b"application/json"), (b"retry-after", str(int(wait) + 1).encode())]
                await with_headers({"type": "http.response.start", "status": 429, "headers": head})
                return await send({"type": "http.response.body", "body": body})
        return await self.app(scope, receive, with_headers)
