"""
Pydantic schemas: "kontrak" bentuk data request & response API.

FastAPI memakai class ini untuk:
- memvalidasi body request secara otomatis (pesan kosong, terlalu panjang, bukan teks -> ditolak)
- membentuk response JSON
- membuat dokumentasi otomatis di /docs
"""
from datetime import datetime
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints

from app.config import settings

Category = Optional[Literal["jadwal", "aturan", "spesifikasi", "greeting"]]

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


class HealthResponse(BaseModel):
    status: str
    timestamp: datetime
    active_sessions: int


class ErrorResponse(BaseModel):
    error: str
