import os
import re
import threading
import time
from collections import deque
from datetime import UTC, datetime
from typing import Any

from dotenv import load_dotenv
from groq import APIConnectionError as GroqConnectionError
from groq import APIStatusError as GroqStatusError
from groq import APITimeoutError as GroqTimeoutError
from groq import Groq
from groq import RateLimitError as GroqRateLimitError
from openai import APIConnectionError as OpenAIConnectionError
from openai import APIStatusError as OpenAIStatusError
from openai import APITimeoutError as OpenAITimeoutError
from openai import OpenAI
from openai import RateLimitError as OpenAIRateLimitError

# Load backend environment variables
load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY")
NVIDIA_MODEL = os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-bolt-e4b")
NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")

if not GROQ_API_KEY and not NVIDIA_API_KEY:
    raise RuntimeError(
        "Either GROQ_API_KEY or NVIDIA_API_KEY must be set in your backend .env."
    )

# Disable implicit SDK retries so our retry/failover loop controls cooldowns.
groq_client = (
    Groq(api_key=GROQ_API_KEY, timeout=30.0, max_retries=0)
    if GROQ_API_KEY
    else None
)

nvidia_client = (
    OpenAI(
        base_url=NVIDIA_BASE_URL,
        api_key=NVIDIA_API_KEY,
        timeout=30.0,
        max_retries=0,
    )
    if NVIDIA_API_KEY
    else None
)

_METRICS_LOCK = threading.Lock()
_LLM_METRICS: dict[str, Any] = {
    "groq": {"calls": 0, "success": 0, "rate_limited": 0, "errors": 0, "last_used_at": None},
    "nvidia": {"calls": 0, "success": 0, "rate_limited": 0, "errors": 0, "last_used_at": None},
    "failovers": 0,
    "recent": deque(maxlen=20),
}


def _record_llm_event(provider: str, model: str, outcome: str) -> None:
    now = datetime.now(UTC).isoformat()
    with _METRICS_LOCK:
        bucket = _LLM_METRICS[provider]
        bucket["calls"] += 1
        if outcome == "success":
            bucket["success"] += 1
        elif outcome == "rate_limited":
            bucket["rate_limited"] += 1
        else:
            bucket["errors"] += 1
        bucket["last_used_at"] = now
        _LLM_METRICS["recent"].appendleft({
            "provider": provider,
            "model": model,
            "outcome": outcome,
            "timestamp": now,
        })


def get_llm_metrics() -> dict[str, Any]:
    with _METRICS_LOCK:
        return {
            "groq": {
                **_LLM_METRICS["groq"],
                "configured": groq_client is not None,
                "model": GROQ_MODEL,
            },
            "nvidia": {
                **_LLM_METRICS["nvidia"],
                "configured": nvidia_client is not None,
                "model": NVIDIA_MODEL,
            },
            "failovers": _LLM_METRICS["failovers"],
            "recent": list(_LLM_METRICS["recent"]),
        }


class LLMServiceBusyError(Exception):
    """Raised when all configured LLM providers are rate-limited or unavailable."""

    def __init__(
        self,
        message: str = "Support AI is currently busy. Please try again shortly.",
        retry_after: int = 3,
        status_code: int = 429,
    ):
        super().__init__(message)
        self.message = message
        self.retry_after = max(1, int(retry_after))
        self.status_code = status_code


def _extract_retry_after(exc: Exception, default: float = 2.0) -> float:
    """Extract Retry-After delay from HTTP headers or error text."""
    delay: float | None = None

    response = getattr(exc, "response", None)
    if response is not None:
        header_val = response.headers.get("retry-after")
        if header_val:
            try:
                delay = float(header_val)
            except ValueError:
                delay = None

    if delay is None:
        match = re.search(
            r"try again in\s+(\d+(?:\.\d+)?)\s*(ms|s)",
            str(exc),
            re.IGNORECASE,
        )
        if match:
            value = float(match.group(1))
            unit = match.group(2).lower()
            delay = value / 1000.0 if unit == "ms" else value

    if delay is None:
        delay = default

    return max(1.0, min(delay, 25.0))


def _call_provider(
    client: Any,
    model: str,
    messages: list[dict[str, Any]],
    *,
    temperature: float | None,
    max_completion_tokens: int,
    response_format: dict[str, Any] | None,
    is_nvidia: bool = False,
) -> str:
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
    }
    if is_nvidia:
        kwargs["max_tokens"] = max_completion_tokens
    else:
        kwargs["max_completion_tokens"] = max_completion_tokens
    if temperature is not None:
        kwargs["temperature"] = temperature
    if response_format is not None:
        kwargs["response_format"] = response_format

    try:
        response = client.chat.completions.create(**kwargs)
        return response.choices[0].message.content or ""
    except (GroqStatusError, OpenAIStatusError) as exc:
        # Retry without response_format if the provider rejects JSON mode
        # (e.g. Groq 400 json_validate_failed or NVIDIA unsupported json_object).
        if response_format is not None and exc.status_code == 400:
            kwargs.pop("response_format", None)
            response = client.chat.completions.create(**kwargs)
            return response.choices[0].message.content or ""
        raise


def call_chat_completion(
    messages: list[dict[str, Any]],
    *,
    temperature: float | None = None,
    max_completion_tokens: int = 300,
    response_format: dict[str, Any] | None = None,
    max_attempts: int = 3,
) -> str:
    """
    Call primary LLM (Groq) and automatically fail over to NVIDIA NIM
    on rate-limit (429), timeout, connection, or 5xx errors.
    """
    providers: list[tuple[str, Any, str, bool]] = []
    if groq_client is not None:
        providers.append(("groq", groq_client, GROQ_MODEL, False))
    if nvidia_client is not None:
        providers.append(("nvidia", nvidia_client, NVIDIA_MODEL, True))

    last_exc: Exception | None = None
    last_retry_after = 3
    last_status = 429

    for idx, (name, client, model, is_nvidia) in enumerate(providers):
        has_fallback = idx < len(providers) - 1
        attempts = 1 if has_fallback else max_attempts

        for attempt in range(attempts):
            try:
                result = _call_provider(
                    client,
                    model,
                    messages,
                    temperature=temperature,
                    max_completion_tokens=max_completion_tokens,
                    response_format=response_format,
                    is_nvidia=is_nvidia,
                )
                _record_llm_event(name, model, "success")
                return result

            except (GroqRateLimitError, OpenAIRateLimitError) as exc:
                last_exc = exc
                retry_after = _extract_retry_after(exc, default=2.0 * (attempt + 1))
                last_retry_after = round(retry_after)
                last_status = 429
                _record_llm_event(name, model, "rate_limited")
                if has_fallback:
                    with _METRICS_LOCK:
                        _LLM_METRICS["failovers"] += 1
                    break
                if attempt < attempts - 1:
                    time.sleep(retry_after)

            except (
                GroqTimeoutError,
                GroqConnectionError,
                OpenAITimeoutError,
                OpenAIConnectionError,
            ) as exc:
                last_exc = exc
                backoff = min(2.0 ** attempt, 8.0)
                last_retry_after = int(backoff)
                last_status = 503
                _record_llm_event(name, model, "error")
                if has_fallback:
                    with _METRICS_LOCK:
                        _LLM_METRICS["failovers"] += 1
                    break
                if attempt < attempts - 1:
                    time.sleep(backoff)

            except (GroqStatusError, OpenAIStatusError) as exc:
                if exc.status_code >= 500 or exc.status_code == 429:
                    last_exc = exc
                    retry_after = _extract_retry_after(exc, default=2.0 * (attempt + 1))
                    last_retry_after = round(retry_after)
                    last_status = 429 if exc.status_code == 429 else 503
                    _record_llm_event(
                        name,
                        model,
                        "rate_limited" if exc.status_code == 429 else "error",
                    )
                    if has_fallback:
                        with _METRICS_LOCK:
                            _LLM_METRICS["failovers"] += 1
                        break
                    if attempt < attempts - 1:
                        time.sleep(retry_after)
                else:
                    raise

    raise LLMServiceBusyError(
        message=(
            "AI support is currently experiencing high demand. "
            f"Please wait {last_retry_after}s and try again."
        ),
        retry_after=last_retry_after,
        status_code=last_status,
    ) from last_exc


def generate_response(messages: list[dict]) -> str:
    """Send messages to the configured LLM provider(s) and return the response."""
    return call_chat_completion(messages=messages, max_completion_tokens=300)
