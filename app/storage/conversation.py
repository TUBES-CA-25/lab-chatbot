"""
Penyimpanan riwayat percakapan (in-memory).

Dibungkus dalam class agar nanti mudah diganti database (Level 4) tanpa
mengubah router. Endpoint `def` di FastAPI berjalan di thread pool, jadi
akses ke dict bersama dilindungi Lock.
"""
from datetime import datetime
from threading import Lock

from app.core.config import settings
from app.schemas.chat import HistoryItem


class ConversationStore:
    def __init__(self, max_history: int):
        self._data: dict[str, list[HistoryItem]] = {}
        self._lock = Lock()
        self.max_history = max_history

    def append(self, session_id: str, user: str, bot: str, category: str | None) -> None:
        item = HistoryItem(user=user, bot=bot, category=category, timestamp=datetime.now())
        with self._lock:
            history = self._data.setdefault(session_id, [])
            history.append(item)
            del history[:-self.max_history]

    def get(self, session_id: str | None) -> list[HistoryItem]:
        with self._lock:
            return list(self._data.get(session_id, []))

    def clear(self, session_id: str | None) -> bool:
        with self._lock:
            return self._data.pop(session_id, None) is not None

    def count(self) -> int:
        return len(self._data)

    def reset(self) -> None:
        with self._lock:
            self._data.clear()


conversation_store = ConversationStore(settings.max_history)
