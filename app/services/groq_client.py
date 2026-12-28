
import os
import time

from dotenv import load_dotenv
from groq import Groq, RateLimitError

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

# Shared client for all agents
groq_client = Groq(
    api_key=GROQ_API_KEY,
    timeout=30.0,
    max_retries=2
)


def generate_response(messages: list[dict]) -> str:
    """
    Send messages to Groq and return the assistant response,
    retrying automatically after the Retry-After cooldown on rate limits.
    """
    max_attempts = 3
    for attempt in range(max_attempts):
        try:
            response = groq_client.chat.completions.create(
                model=GROQ_MODEL,
                messages=messages,
                max_completion_tokens=300
            )
            return response.choices[0].message.content or ""
        except RateLimitError as exc:
            if attempt == max_attempts - 1:
                raise
            retry_after = 2.0
            if getattr(exc, "response", None) is not None:
                header_val = exc.response.headers.get("retry-after")
                if header_val:
                    try:
                        retry_after = max(1.0, float(header_val))
                    except ValueError:
                        retry_after = 2.0
            time.sleep(retry_after)
