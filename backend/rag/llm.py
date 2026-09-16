"""
Central Groq chat-model configuration with automatic fallback to a live model.

Groq retires model IDs regularly (llama-3.1-8b-instant was decommissioned and now
returns model_not_found). Every LLM caller in the app goes through this module so a
retired ID degrades to the next working model instead of breaking chat, quiz, and
evaluation at once.
"""

import os
import re
from pathlib import Path
from typing import Any, List, Optional

from dotenv import load_dotenv
from langchain_groq import ChatGroq

_backend_dir = Path(__file__).resolve().parent.parent
load_dotenv(_backend_dir / ".env")

# Ordered preference list. First entry is the default; later entries are used only
# when an earlier one is retired or refuses the request.
# Qwen is the only model on this tier that accepts images, so it is the only one that can
# read a textbook page - and its daily allowance is separate from everything else's. Having
# it answer questions as well meant normal use ate the budget the page reader needed, and
# in practice most answers were already falling through to gpt-oss-120b. So answering leads
# with gpt-oss and Qwen keeps its allowance for the pages only it can read.
DEFAULT_CHAT_MODELS = (
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
)

class DailyLimitReached(RuntimeError):
    """The free tier's token allowance is spent for today, on every candidate model."""


class RequestTooLarge(RuntimeError):
    """The request exceeds what this tier allows in one call, prompt and reply together.

    This is not a fault in the model and trying a different one does not help - every model
    on the tier refuses the same request, and the weaker ones refuse it with less room to
    spare. The caller has to send less.
    """


# Groq errors that mean "wait", not "this is broken".
_RATE_LIMIT_MARKERS = ("rate limit", "429", "tokens per day", "tpd", "quota")
# Refused for size, not for load. The distinction matters: moving to the next model sends
# the same oversized request to a model with a smaller allowance, which is how a question
# that needed a shorter context got answered by the weakest model instead.
_TOO_LARGE_MARKERS = ("413", "request too large", "tokens per minute")

# Groq errors that mean "this model id is dead" rather than "this request was bad".
_MODEL_DEAD_MARKERS = (
    "model_not_found",
    "does not exist",
    "has been decommissioned",
    "decommissioned",
    "model_decommissioned",
)


# Some models emit their private reasoning before the answer. A student must never see it.
_REASONING_BLOCKS = (
    re.compile(r"<think>[\s\S]*?</think>", re.IGNORECASE),
    re.compile(r"<thinking>[\s\S]*?</thinking>", re.IGNORECASE),
    re.compile(r"<reasoning>[\s\S]*?</reasoning>", re.IGNORECASE),
)
# An unterminated block, which happens when the reply is cut short by the token limit.
_OPEN_REASONING = re.compile(r"<think(?:ing)?>[\s\S]*$", re.IGNORECASE)
_PLAN_PREAMBLE = re.compile(
    r"^\s*(?:here(?:'|’)?s|here is)\s+(?:a|my)\s+thinking process[\s\S]*?(?=\n\s*\n)",
    re.IGNORECASE,
)


# What it does: Removes a model's private reasoning from a reply.
# Parameters: text (str).
# Returns: str - the answer as the student should see it.
def strip_reasoning(text: str) -> str:
    cleaned = str(text or "")
    for pattern in _REASONING_BLOCKS:
        cleaned = pattern.sub("", cleaned)
    if "<think" in cleaned.lower():
        cleaned = _OPEN_REASONING.sub("", cleaned)
    cleaned = _PLAN_PREAMBLE.sub("", cleaned)
    return cleaned.strip()


# What it does: Builds the ordered list of chat models to try (env override first).
# Parameters: None (reads GROQ_CHAT_MODEL and GROQ_CHAT_MODEL_FALLBACKS from backend/.env).
# Returns: List[str] - model ids in the order they should be attempted.
def get_chat_model_candidates() -> List[str]:
    candidates: List[str] = []
    primary = os.getenv("GROQ_CHAT_MODEL", "").strip()
    if primary:
        candidates.append(primary)
    extra = os.getenv("GROQ_CHAT_MODEL_FALLBACKS", "").strip()
    if extra:
        candidates.extend([m.strip() for m in extra.split(",") if m.strip()])
    for model in DEFAULT_CHAT_MODELS:
        if model not in candidates:
            candidates.append(model)
    return candidates


# What it does: Reads the Groq API key and fails with an actionable message when missing.
# Parameters: None.
# Returns: str - the API key value.
def get_groq_api_key() -> str:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is missing in backend/.env. Get a free key at https://console.groq.com"
        )
    return api_key


# What it does: Creates a ChatGroq client for one specific model id.
# Parameters: model (str), temperature (float), max_tokens (int).
# Returns: ChatGroq - configured client.
def build_chat_client(model: str, temperature: float = 0.25, max_tokens: int = 4096) -> ChatGroq:
    try:
        return ChatGroq(
            model=model,
            groq_api_key=get_groq_api_key(),
            temperature=temperature,
            max_tokens=max_tokens,
        )
    except Exception as exc:
        raise RuntimeError(f"Failed to initialize Groq client for {model!r}: {exc}") from exc


# What it does: True when a Groq exception means the model id itself is gone.
# Parameters: exc (Exception).
# Returns: bool.
def _is_dead_model_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(marker in text for marker in _MODEL_DEAD_MARKERS)


# What it does: Sends messages to Groq, moving to the next model when one is retired.
# Parameters: messages (List[Any]) - LangChain message objects; temperature, max_tokens; models (Optional[List[str]]).
# Returns: str - assistant reply text.
def invoke_chat(
    messages: List[Any],
    *,
    temperature: float = 0.25,
    max_tokens: int = 4096,
    models: Optional[List[str]] = None,
) -> str:
    candidates = models or get_chat_model_candidates()
    errors: List[str] = []
    rate_limited = 0

    for model in candidates:
        try:
            client = build_chat_client(model, temperature=temperature, max_tokens=max_tokens)
            response = client.invoke(messages)
            content = strip_reasoning(str(getattr(response, "content", "") or ""))
            if content:
                if model != candidates[0]:
                    print(
                        f"[PakTutor LLM] primary model unavailable; answered with {model!r}.",
                        flush=True,
                    )
                return content
            errors.append(f"{model}: empty response")
        except Exception as exc:
            text = str(exc).lower()
            if any(marker in text for marker in _TOO_LARGE_MARKERS):
                raise RequestTooLarge(str(exc)) from exc
            errors.append(f"{model}: {exc}")
            if any(marker in str(exc).lower() for marker in _RATE_LIMIT_MARKERS):
                rate_limited += 1
                continue
            if _is_dead_model_error(exc):
                print(
                    f"[PakTutor LLM] model {model!r} is retired on Groq — trying next candidate.",
                    flush=True,
                )
                continue
            # Rate limits and transient errors: try the next model too, it may be free.
            continue

    if rate_limited and rate_limited == len(errors):
        # Every model refused for quota reasons, so this is a wait, not a fault.
        raise DailyLimitReached(
            "Groq's free allowance for today is used up on every available model."
        )

    raise RuntimeError(
        "All configured Groq chat models failed.\n  "
        + "\n  ".join(errors)
        + "\nSet GROQ_CHAT_MODEL in backend/.env to a live model id "
        "(see https://console.groq.com/docs/models)."
    )
