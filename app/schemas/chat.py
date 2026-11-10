"""
Schema untuk endpoint chat & history.

Pydantic memakai class ini untuk memvalidasi request, membentuk response,
dan membuat dokumentasi otomatis di /docs.
"""
from datetime import datetime
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints

from app.core.config import settings

Category = Optional[Literal[
    "jadwal", "laboratorium", "aturan", "kontak", "pimpinan", "dokumen", "asisten", "greeting",
]]

Message = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=settings.max_input_length),
]


class ChatRequest(BaseModel):
    message: Message = Field(examples=["Jam berapa lab buka?"])


class ChatResponse(BaseModel):
    response: str
    category: Category
    session_id: str = Field(description="Simpan dan kirim lagi lewat header X-Session-ID")


class HistoryItem(BaseModel):
    user: str
    bot: str
    category: Category
    timestamp: datetime


class HistoryResponse(BaseModel):
    history: list[HistoryItem]
