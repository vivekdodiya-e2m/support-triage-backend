
from app.services.groq_client import (
    groq_client,
    GROQ_MODEL
)


def test_groq_connection():

    print("Testing Groq API...")
    print(f"Model: {GROQ_MODEL}")

    response = groq_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a concise AI assistant. "
                    "Answer in one sentence."
                )
            },
            {
                "role": "user",
                "content": (
                    "Explain what a multi-agent AI system is."
                )
            }
        ],
        max_completion_tokens=150
    )

    answer = response.choices[0].message.content

    print("\n========== GROQ RESPONSE ==========")
    print(answer)
    print("===================================")

    print("\nModel used:", response.model)
    print("Groq API connection successful!")


if __name__ == "__main__":
    test_groq_connection()
