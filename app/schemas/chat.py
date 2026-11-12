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


Source = Literal["rule", "retrieval", "suggest", "fallback"]


class Suggestion(BaseModel):
    label: str = Field(description="Teks tombol saran")
    message: str = Field(description="Pertanyaan yang dikirim saat tombol diklik")


class ChatResponse(BaseModel):
    response: str
    category: Category
    session_id: str = Field(description="Simpan dan kirim lagi lewat header X-Session-ID")
    source: Source = Field(
        "rule",
        description="rule = dijawab rule-based; retrieval = dijawab dari pencarian data; "
                    "suggest = bot menawarkan saran; fallback = tidak paham",
    )
    references: list[str] = Field(default_factory=list, description="ID potongan data yang dipakai")
    suggestions: list[Suggestion] = Field(default_factory=list, description="Saran 'Maksud Anda...?'")


class HistoryItem(BaseModel):
    user: str
    bot: str
    category: Category
    timestamp: datetime


class HistoryResponse(BaseModel):
    history: list[HistoryItem]
