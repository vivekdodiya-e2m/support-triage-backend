import os
import re
import time
from typing import Any

from dotenv import load_dotenv
from groq import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    Groq,
    RateLimitError,
)

# Load backend environment variables
load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not GROQ_API_KEY:
    raise RuntimeError(
        "GROQ_API_KEY is missing. Check your backend .env file."
    )

# Use a configurable model
GROQ_MODEL = os.getenv(
    "GROQ_MODEL",
    "openai/gpt-oss-20b"
)

# Disable implicit SDK retries so our retry loop controls Retry-After cooldowns.
groq_client = Groq(
    api_key=GROQ_API_KEY,
    timeout=30.0,
    max_retries=0
)


class LLMServiceBusyError(Exception):
    """Raised when the LLM provider is rate-limited or temporarily unavailable."""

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
    """Extract Retry-After delay from HTTP headers or Groq error text."""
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

    # Keep waits bounded so HTTP workers never hang indefinitely.
    return max(1.0, min(delay, 25.0))


def call_chat_completion(
    messages: list[dict[str, Any]],
    *,
    temperature: float | None = None,
    max_completion_tokens: int = 300,
    response_format: dict[str, Any] | None = None,
    max_attempts: int = 3,
) -> str:
    """
    Call Groq chat completions with controlled retry & cooldown handling
    for rate limits (429), timeouts, connection issues, and 5xx errors.
    """
    kwargs: dict[str, Any] = {
        "model": GROQ_MODEL,
        "messages": messages,
        "max_completion_tokens": max_completion_tokens,
    }
    if temperature is not None:
        kwargs["temperature"] = temperature
    if response_format is not None:
        kwargs["response_format"] = response_format

    for attempt in range(max_attempts):
        try:
            response = groq_client.chat.completions.create(**kwargs)
            return response.choices[0].message.content or ""

        except RateLimitError as exc:
            retry_after = _extract_retry_after(exc, default=2.0 * (attempt + 1))
            if attempt == max_attempts - 1:
                raise LLMServiceBusyError(
                    message=(
                        "AI support is currently experiencing high demand. "
                        f"Please wait {int(round(retry_after))}s and try again."
                    ),
                    retry_after=int(round(retry_after)),
                    status_code=429,
                ) from exc
            time.sleep(retry_after)

        except (APITimeoutError, APIConnectionError) as exc:
            backoff = min(2.0 ** attempt, 8.0)
            if attempt == max_attempts - 1:
                raise LLMServiceBusyError(
                    message="AI support timed out while responding. Please try again.",
                    retry_after=int(backoff),
                    status_code=503,
                ) from exc
            time.sleep(backoff)

        except APIStatusError as exc:
            if exc.status_code >= 500 or exc.status_code == 429:
                retry_after = _extract_retry_after(exc, default=2.0 * (attempt + 1))
                if attempt == max_attempts - 1:
                    raise LLMServiceBusyError(
                        message="AI support is temporarily busy. Please try again shortly.",
                        retry_after=int(round(retry_after)),
                        status_code=429 if exc.status_code == 429 else 503,
                    ) from exc
                time.sleep(retry_after)
            else:
                raise

    raise LLMServiceBusyError()


def generate_response(messages: list[dict]) -> str:
    """Send messages to Groq and return the assistant response."""
    return call_chat_completion(messages=messages, max_completion_tokens=300)
