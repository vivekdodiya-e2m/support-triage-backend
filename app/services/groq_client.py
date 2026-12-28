
import os

from dotenv import load_dotenv
from groq import Groq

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
    Send messages to Groq and return the assistant response.
    """

    response = groq_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=messages,
        max_completion_tokens=300
    )

    return response.choices[0].message.content or ""
