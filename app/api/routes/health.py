from datetime import datetime

from fastapi import APIRouter

from app.schemas.health import HealthResponse
from app.storage.conversation import conversation_store

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health_check():
    """Cek apakah server hidup"""
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now(),
        active_sessions=conversation_store.count(),
    )
