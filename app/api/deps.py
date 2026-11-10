"""
Dependencies: fungsi/objek yang dipasang ke endpoint lewat Depends().

FastAPI menjalankannya sebelum endpoint. Kalau dependency melempar
HTTPException, endpoint tidak dijalankan sama sekali.
"""
import uuid
from collections import deque
from threading import Lock
from time import monotonic
from typing import Annotated, Optional

from fastapi import Depends, Header, HTTPException, Request

from app.core.config import settings
from app.core.logger import logger


class RateLimiter:
    """Batasi jumlah request per IP dalam jendela waktu tertentu (sliding window)"""

    def __init__(self, max_requests: int, window_seconds: float = 60):
        self.max_requests = max_requests
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = Lock()

    def __call__(self, request: Request) -> None:
        if not settings.rate_limit:
            return

        ip = request.client.host if request.client else "unknown"
        now = monotonic()
        with self._lock:
            # buang catatan lama semua IP agar dict tidak terus membesar
            for key in list(self._hits):
                hits = self._hits[key]
                while hits and now - hits[0] >= self.window:
                    hits.popleft()
                if not hits:
                    del self._hits[key]

            hits = self._hits.setdefault(ip, deque())
            if len(hits) >= self.max_requests:
                logger.warning(f"Rate limit exceeded for IP: {ip}")
                raise HTTPException(429, "Terlalu banyak permintaan. Coba lagi nanti.")
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = RateLimiter(settings.max_requests)


def get_session_id(
    x_session_id: Annotated[Optional[str], Header(description="ID sesi dari response /api/chat")] = None,
) -> Optional[str]:
    """
    Baca session id dari header `X-Session-ID`.
    Hanya UUID yang valid diterima; selain itu dianggap belum punya sesi.
    """
    if not x_session_id:
        return None
    try:
        return str(uuid.UUID(x_session_id))
    except ValueError:
        return None


# Alias agar endpoint cukup menulis `session_id: SessionId`
SessionId = Annotated[Optional[str], Depends(get_session_id)]
