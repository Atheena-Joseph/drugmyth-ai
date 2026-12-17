"""Minimal GroqCloud GPT-OSS 120B connectivity probe (requires GROQ_API_KEY in .env)."""

import os
import sys

from dotenv import load_dotenv
from groq import Groq


def main() -> int:
    load_dotenv("../.env")
    load_dotenv()
    api_key = os.getenv("GROQ_API_KEY") or os.getenv("LLM_API_KEY") or ""
    if not api_key:
        print("GROQ_API_KEY is not set in .env or environment.", file=sys.stderr)
        return 1

    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    client = Groq(api_key=api_key)
    completion = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "Respond briefly."},
            {"role": "user", "content": "Confirm that the text service is available."},
        ],
    )
    print(f"Model: {model}")
    print(completion.choices[0].message.content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
