
import logging
from collections.abc import Iterator
from functools import lru_cache

from langchain_groq import ChatGroq

from app.core.config import settings


logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_primary_model() -> ChatGroq:
    """Initialize and cache the primary Groq model."""

    return ChatGroq(
        model=settings.GROQ_PRIMARY_MODEL,
        temperature=0.1,
        max_retries=settings.GROQ_PRIMARY_MAX_RETRIES,
        timeout=settings.GROQ_TIMEOUT_SECONDS,
        groq_api_key=settings.GROQ_API_KEY,
    )


@lru_cache(maxsize=1)
def get_fallback_model() -> ChatGroq:
    """Initialize and cache the fallback Groq model."""

    return ChatGroq(
        model=settings.GROQ_FALLBACK_MODEL,
        temperature=0.1,
        max_retries=settings.GROQ_FALLBACK_MAX_RETRIES,
        timeout=settings.GROQ_TIMEOUT_SECONDS,
        groq_api_key=settings.GROQ_API_KEY,
    )


def generate_response(prompt: str) -> str:
    """
    Generate a response using the primary model.
    If it fails, attempt generation using the fallback model.
    """

    try:
        response = get_primary_model().invoke(prompt)

    except Exception:
        logger.exception("Primary Groq model failed. Attempting fallback.")

        try:
            response = get_fallback_model().invoke(prompt)

        except Exception as exc:
            logger.exception("Fallback Groq model failed.")

            raise RuntimeError(
                "Both primary and fallback LLM models failed."
            ) from exc

    content = response.content

    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("LLM returned an empty or invalid response.")

    return content.strip()


def _extract_chunk_text(chunk: object) -> str:
    content = getattr(chunk, "content", "")

    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)

    return ""


def stream_response(prompt: str) -> Iterator[str]:
    """Stream response text chunks using the primary model with fallback."""

    emitted_any = False

    try:
        for chunk in get_primary_model().stream(prompt):
            text = _extract_chunk_text(chunk)
            if text:
                emitted_any = True
                yield text

        if not emitted_any:
            raise RuntimeError("LLM returned an empty or invalid response.")
        return

    except Exception as exc:
        if emitted_any:
            logger.exception("Primary Groq model stream interrupted.")
            raise RuntimeError(
                "Primary LLM model stream failed mid-response."
            ) from exc

        logger.exception("Primary Groq model stream failed. Attempting fallback.")

    fallback_emitted = False

    try:
        for chunk in get_fallback_model().stream(prompt):
            text = _extract_chunk_text(chunk)
            if text:
                fallback_emitted = True
                yield text

    except Exception as exc:
        logger.exception("Fallback Groq model stream failed.")
        raise RuntimeError(
            "Both primary and fallback LLM models failed."
        ) from exc

    if not fallback_emitted:
        raise RuntimeError("LLM returned an empty or invalid response.")
