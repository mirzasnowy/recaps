"""Finite connection budgets shared by all API processes."""

import anyio
from fastapi import Depends
from fastapi.responses import StreamingResponse

from app.deps import get_current_user
from app.errors import rate_limited
from app.models import User
from app.services.state import ConnectionLease

STREAM_TIMEOUT = 180


def stream_slot(user: User = Depends(get_current_user)):
    lease = ConnectionLease("http", str(user.id), 3, 24, STREAM_TIMEOUT + 15)
    if not lease.acquire():
        raise rate_limited()
    try:
        yield
    finally:
        lease.release()


class LimitedStream(StreamingResponse):
    async def __call__(self, scope, receive, send):
        # Include time spent waiting on a slow reader, even after the last query.
        with anyio.fail_after(STREAM_TIMEOUT):
            await super().__call__(scope, receive, send)
