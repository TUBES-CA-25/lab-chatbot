"""
Router jawaban: rule-based dulu, retrieval hanya untuk pertanyaan yang tidak dikenali.

    matcher mengenali kategori         -> responder template          source="rule"
    tidak dikenali, retrieval yakin     -> jawaban rule-based chunk    source="retrieval"
    tidak dikenali, retrieval ragu      -> saran "Maksud Anda...?"     source="suggest"
    tidak dikenali, retrieval tidak ada -> "tidak paham" + saran topik source="fallback"

Titik ini juga tempat LLM disambungkan nanti (docs/plan-hybrid-rag.md).
"""
from dataclasses import dataclass, field
from typing import Literal

from app.core.config import settings
from app.core.logger import logger
from app.rag.fallback import ANSWER_PREFIX, SUGGEST_TEXT, Suggestion, retrieve
from app.services.matcher import match_category
from app.services.responder import generate_response, is_answered

Source = Literal["rule", "retrieval", "suggest", "fallback"]


@dataclass
class Answer:
    response: str
    category: str | None
    source: Source
    answered: bool
    references: list[str] = field(default_factory=list)
    suggestions: list[Suggestion] = field(default_factory=list)


def answer(question: str) -> Answer:
    category = match_category(question)
    if category is not None:
        response = generate_response(category, question)
        return Answer(response, category, "rule", is_answered(category, response))

    fallback = Answer(generate_response(None, question), None, "fallback", False)
    if not settings.retrieval_fallback_enabled:
        return fallback

    try:
        result = retrieve(question)
    except Exception as e:  # retrieval tidak boleh menggagalkan chat
        logger.error(f"Retrieval gagal: {e}", exc_info=True)
        return fallback
    logger.debug(f"retrieval method={result.method} mode={result.mode} "
                 f"confidence={result.confidence:.2f} refs={result.references}")

    if result.mode == "answer":
        response = generate_response(result.category, result.query)
        if is_answered(result.category, response):
            return Answer(ANSWER_PREFIX + response, result.category, "retrieval", True, result.references)

    if result.mode == "suggest" or result.suggestions:
        lines = "\n".join(f"• {s.label}" for s in result.suggestions)
        return Answer(f"{SUGGEST_TEXT}\n{lines}", None, "suggest", False,
                      result.references, result.suggestions)

    return fallback
