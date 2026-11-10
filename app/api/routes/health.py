from datetime import datetime

from fastapi import APIRouter

from app.schemas.health import HealthResponse, KnowledgeBaseStatus
from app.services import knowledge_base as kb
from app.storage.conversation import conversation_store

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health_check():
    """Cek apakah server hidup + status data hasil sync API ICLabs"""
    meta = kb.KB.get("meta") or {}
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now(),
        active_sessions=conversation_store.count(),
        knowledge_base=KnowledgeBaseStatus(
            synced_at=meta.get("disinkron_pada"),
            failed_sources=meta.get("gagal") or {},
            sections={k: len(v) for k, v in kb.KB.items() if isinstance(v, (list, dict)) and k != "meta"},
        ),
    )
