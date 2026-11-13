from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class KnowledgeBaseStatus(BaseModel):
    synced_at: Optional[str] = None       # waktu sync terakhir yang berhasil ditulis
    failed_sources: dict[str, str] = {}   # sumber yang gagal pada sync terakhir
    sections: dict[str, int] = {}         # jumlah data per bagian


class RetrievalStatus(BaseModel):
    method: str                           # "hybrid" (BM25 + Gemma) atau "bm25"
    embedding: dict = {}                  # state: idle | loading | ready | failed


class HealthResponse(BaseModel):
    status: str
    timestamp: datetime
    active_sessions: int
    knowledge_base: KnowledgeBaseStatus
    retrieval: RetrievalStatus
