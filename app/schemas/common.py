from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Bentuk semua response error API"""
    error: str
