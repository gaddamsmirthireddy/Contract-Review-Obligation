"""
graph/llm.py
────────────
Configurable LLM client wrapper for the LangGraph nodes.

Reads from environment variables (backend .env only — never exposed to UI/logs):
  • LLM_PROVIDER : "openai" (default) | "ollama" | "gemini"
  • LLM_API_KEY  : API key for hosted provider
  • LLM_MODEL    : model name (e.g. "gpt-4o-mini")

Provides `invoke_llm_json(prompt, system_prompt)` which parses JSON responses
robustly and raises `LLMInvocationError` on failure so graph nodes can route
controlled errors to the manual-review path.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Callable

from dotenv import load_dotenv
from loguru import logger

load_dotenv()


class LLMInvocationError(RuntimeError):
    """Raised when the configured LLM fails, times out, or returns unparseable output."""


def _build_default_client():
    """Instantiate the configured LangChain chat model from environment variables."""
    provider = os.getenv("LLM_PROVIDER", "openai").lower()
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    api_key = os.getenv("LLM_API_KEY", "")

    if provider == "openai":
        if not api_key or api_key.startswith("sk-..."):
            raise LLMInvocationError(
                "LLM_API_KEY is not configured. Set a valid key in backend .env."
            )
        from langchain_openai import ChatOpenAI  # type: ignore

        return ChatOpenAI(
            model=model,
            api_key=api_key,
            temperature=0.0,
            timeout=30,
        )

    if provider == "gemini":
        if not api_key or api_key.startswith("sk-...") or api_key.startswith("AIza..."):
            raise LLMInvocationError(
                "LLM_API_KEY is not configured for Gemini. Set a valid Google AI Studio key in .env."
            )
        from langchain_google_genai import ChatGoogleGenerativeAI  # type: ignore

        gemini_model = "gemini-3.8-flash" if model.startswith("gpt-") else model
        return ChatGoogleGenerativeAI(
            model=gemini_model,
            google_api_key=api_key,
            temperature=0.0,
            timeout=30,
        )

    if provider == "groq":
        if not api_key or api_key.startswith("gsk_..."):
            raise LLMInvocationError(
                "LLM_API_KEY is not configured for Groq. Set a valid Groq key in .env."
            )
        from langchain_openai import ChatOpenAI  # type: ignore

        groq_model = (
            "openai/gpt-oss-20b"
            if (not model or model.startswith("gpt-") or model.startswith("gemini-") or model.startswith("llama-"))
            else model
        )
        return ChatOpenAI(
            model=groq_model,
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1",
            temperature=0.0,
            max_tokens=4096,
            timeout=30,
        )

    raise LLMInvocationError(f"Unsupported LLM_PROVIDER: '{provider}'.")


# Optional override for deterministic unit testing without live API calls
_custom_llm_caller: Callable[[str, str], str] | None = None


def set_llm_caller(caller: Callable[[str, str], str] | None) -> None:
    """Inject a custom (system_prompt, user_prompt) -> str callable (useful for tests)."""
    global _custom_llm_caller
    _custom_llm_caller = caller


def _is_transient_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(tok in msg for tok in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "RATE LIMIT", "TIMEOUT"))


def invoke_llm_text(system_prompt: str, user_prompt: str) -> str:
    """
    Invoke the configured LLM and return raw text.
    Retries transient 503/429 errors with exponential backoff before raising LLMInvocationError.
    """
    if _custom_llm_caller is not None:
        try:
            return _custom_llm_caller(system_prompt, user_prompt)
        except LLMInvocationError:
            raise
        except Exception as exc:
            logger.error(f"LLM invocation failed: {type(exc).__name__}: {exc}")
            raise LLMInvocationError(f"LLM invocation failed: {exc}") from exc

    from langchain_core.messages import HumanMessage, SystemMessage  # type: ignore

    client = _build_default_client()
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]

    max_attempts = 3
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            response = client.invoke(messages)
            content = response.content
            if isinstance(content, list):
                parts: list[str] = []
                for part in content:
                    if isinstance(part, dict):
                        if part.get("type") == "thinking":
                            continue
                        if "text" in part:
                            parts.append(str(part["text"]))
                    else:
                        parts.append(str(part))
                content = "".join(parts)
            text = str(content).strip()
            if not text:
                raise RuntimeError("Empty response content from LLM.")
            return text
        except Exception as exc:
            last_exc = exc
            if attempt < max_attempts and _is_transient_error(exc):
                delay = 2 ** (attempt - 1)  # 1s, 2s
                logger.warning(
                    f"Transient LLM error (attempt {attempt}/{max_attempts}), retrying in {delay}s: {exc}"
                )
                time.sleep(delay)
                continue
            break

    logger.error(f"LLM invocation failed: {type(last_exc).__name__}: {last_exc}")
    raise LLMInvocationError(f"LLM invocation failed: {last_exc}") from last_exc


def _extract_json_block(text: str) -> str:
    """Extract JSON object/array from raw text or markdown code fences."""
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if fenced:
        return fenced.group(1).strip()
    stripped = text.strip()
    # If there is leading/trailing prose, find the outermost JSON object or array
    obj_start = stripped.find("{")
    arr_start = stripped.find("[")
    candidates = [i for i in (obj_start, arr_start) if i != -1]
    if candidates:
        start = min(candidates)
        end_char = "}" if stripped[start] == "{" else "]"
        end = stripped.rfind(end_char)
        if end > start:
            return stripped[start : end + 1]
    return stripped


def invoke_llm_json(system_prompt: str, user_prompt: str) -> Any:
    """
    Invoke the LLM and parse its output as JSON.
    Raises LLMInvocationError if invocation fails or JSON is invalid.
    """
    raw = invoke_llm_text(system_prompt, user_prompt)
    cleaned = _extract_json_block(raw)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.error(f"LLM returned invalid JSON: {exc}")
        raise LLMInvocationError(f"LLM returned invalid JSON: {exc}") from exc

