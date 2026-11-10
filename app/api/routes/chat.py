"""
Endpoint percakapan: /api/chat dan /api/history
"""
import uuid

from fastapi import APIRouter, Depends

from app.api.deps import SessionId, rate_limiter
from app.core.logger import logger
from app.schemas.chat import ChatRequest, ChatResponse, HistoryResponse
from app.services.matcher import match_category
from app.services.privacy import hash_session, redact
from app.services.responder import generate_response, is_answered
from app.storage.conversation import conversation_store
from app.storage.question_log import question_log

# Semua endpoint di router ini kena rate limit
router = APIRouter(tags=["chat"], dependencies=[Depends(rate_limiter)])


@router.post("/chat", response_model=ChatResponse)
def chat(body: ChatRequest, session_id: SessionId):
    """
    Kirim pertanyaan ke bot.

    Request pertama tidak perlu `X-Session-ID`; server membuatkannya dan
    mengembalikannya di field `session_id`. Kirim ulang di header berikutnya
    agar riwayat tersimpan di sesi yang sama.

    Pertanyaan disimpan tanpa identitas untuk evaluasi (lihat docs/plan-pengumpulan-pertanyaan.md).
    """
    # body.message sudah divalidasi Pydantic: berupa teks, sudah di-strip, 1-500 karakter
    session_id = session_id or str(uuid.uuid4())

    category = match_category(body.message)
    bot_response = generate_response(category, body.message)
    answered = is_answered(category, bot_response)

    # Log aplikasi: tanpa teks pertanyaan & session id asli (privasi)
    sesi = hash_session(session_id)
    logger.info(f"[{sesi}] chat category={category} answered={answered} len={len(body.message)}")
    logger.debug(f"[{sesi}] message (redacted): {redact(body.message)}")

    question_log.record(question=body.message, category=category, answered=answered, session_id=session_id)
    conversation_store.append(session_id, body.message, bot_response, category)
    return ChatResponse(response=bot_response, category=category, session_id=session_id)


@router.get("/history", response_model=HistoryResponse)
def get_history(session_id: SessionId):
    """Riwayat percakapan untuk sesi di header `X-Session-ID`"""
    return HistoryResponse(history=conversation_store.get(session_id))


@router.delete("/history")
def clear_history(session_id: SessionId):
    """Hapus riwayat percakapan sesi ini"""
    if conversation_store.clear(session_id):
        logger.info(f"[{hash_session(session_id)}] Conversation history cleared")
    return {"success": True}
