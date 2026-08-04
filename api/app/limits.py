"""How fast a caller may write.

A fixed window per (caller, bucket), counted in memory. That is a real ceiling
and an honest one: this process only knows its own traffic, so on Cloud Run
with N instances the effective limit is N times what is written here. It stops
a script from a single connection, which is the threat that exists today; it is
not a defence against a distributed one.

  # ponytail: in-memory, per-process. The upgrade trigger is more than one
  # instance in production — at which point this becomes a Redis INCR with the
  # same interface, or moves out to Cloud Armor entirely. `RateLimiter` is the
  # seam, the same way `Dispatcher` and `EventBus` are.

The numbers are set far above what a person in a workshop does. A participant
hammering Vote is an excited participant; throwing them out of a session they
travelled to attend is a worse outcome than the load they generate.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

# WRONG-code guesses from one address before it has to wait. Only failures are
# counted: a room of forty arriving together share one office NAT, and charging
# them for getting it right would lock the last arrivals out of the workshop.
# A correct code is not an attack.
#
# 32^6 is a billion codes. Even at this rate a script needs millennia, so the
# number is set by what a person with a typo does, not by the search space.
JOIN_ATTEMPTS = 30
JOIN_WINDOW_SECONDS = 60

# Writes per minute from one seat, or one staff member. Contributing steadily
# through a session is a handful a minute; this is two a second.
PARTICIPANT_WRITES = 120
WRITE_WINDOW_SECONDS = 60


@dataclass
class Decision:
    allowed: bool
    retry_after: int


class RateLimiter:
    """Fixed window. Simple enough to reason about at three in the morning.

    A sliding window would be fairer at the boundary — a caller can spend two
    windows' worth across a window edge. At these limits that is 240 writes in
    a moment instead of 120, which stops a script just as dead.
    """

    def __init__(self) -> None:
        self._counts: dict[tuple[str, str], tuple[int, float]] = {}
        self._lock = threading.Lock()

    def check(self, bucket: str, caller: str, limit: int, window: int) -> Decision:
        key = (bucket, caller)
        now = time.monotonic()
        with self._lock:
            count, started = self._counts.get(key, (0, now))
            if now - started >= window:
                count, started = 0, now
            count += 1
            self._counts[key] = (count, started)
        if count > limit:
            return Decision(allowed=False, retry_after=max(1, int(window - (now - started))))
        return Decision(allowed=True, retry_after=0)

    def exhausted(self, bucket: str, caller: str, limit: int, window: int) -> bool:
        """Has this caller already spent its allowance? Does not spend any."""
        key = (bucket, caller)
        now = time.monotonic()
        with self._lock:
            count, started = self._counts.get(key, (0, now))
            if now - started >= window:
                return False
            return count >= limit

    def reset(self) -> None:
        """Between tests. Never called in a running process."""
        with self._lock:
            self._counts.clear()


_limiter = RateLimiter()


def get_limiter() -> RateLimiter:
    return _limiter


# --- applying it -------------------------------------------------------------

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

# Writes the worker makes to itself. Rate-limiting the job pipeline would mean
# a busy workshop throttling its own agents.
EXEMPT_PREFIXES = ("/api/v1/internal/",)


def caller_and_bucket(request) -> tuple[str, str, int, int]:  # type: ignore[no-untyped-def]
    """Who is writing, and which allowance they are spending.

    Identity before address, always. Keying on IP alone would put a whole
    room behind one office NAT into a single bucket — forty people sharing one
    allowance, which is the opposite of the intent.
    """
    address = request.client.host if request.client else "unknown"

    if request.url.path == "/api/v1/join":
        # Pre-auth by definition: there is no identity yet, only an address.
        return "join", address, JOIN_ATTEMPTS, JOIN_WINDOW_SECONDS

    cookie = request.cookies.get("__Host-participant")
    if cookie:
        return "participant", cookie, PARTICIPANT_WRITES, WRITE_WINDOW_SECONDS

    staff = request.headers.get("X-Dev-User")
    if staff:
        return "staff", staff, PARTICIPANT_WRITES, WRITE_WINDOW_SECONDS

    return "anonymous", address, PARTICIPANT_WRITES, WRITE_WINDOW_SECONDS


def _refused(retry_after: int):  # type: ignore[no-untyped-def]
    from app.envelope import fail

    response = fail(
        "too_many_requests",
        "That is faster than a person. Wait a moment and try again.",
        429,
    )
    response.headers["Retry-After"] = str(retry_after)
    return response


async def rate_limit_middleware(request, call_next):  # type: ignore[no-untyped-def]
    """Reads are never limited — the participant UI polls, and throttling that
    would break the product to no purpose. Only writes spend an allowance."""
    if request.method not in WRITE_METHODS or request.url.path.startswith(EXEMPT_PREFIXES):
        return await call_next(request)

    bucket, caller, limit, window = caller_and_bucket(request)
    limiter = get_limiter()

    if bucket == "join":
        # Charged on failure only. Forty people arriving together are one
        # address with forty correct codes; a script is one address with forty
        # wrong ones. Only the second should run out of road.
        if limiter.exhausted(bucket, caller, limit, window):
            return _refused(window)
        response = await call_next(request)
        if response.status_code >= 400:
            limiter.check(bucket, caller, limit, window)
        return response

    decision = limiter.check(bucket, caller, limit, window)
    if decision.allowed:
        return await call_next(request)
    return _refused(decision.retry_after)
