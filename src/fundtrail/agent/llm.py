"""The chat model, reached through OpenRouter."""
import os
from pathlib import Path

from langchain_openai import ChatOpenAI

BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "anthropic/claude-opus-5.6"


def load_env(path: Path = Path(".env")) -> dict[str, str]:
    """The shell environment, filled in from .env where the shell says nothing."""
    values = {}
    if path.exists():
        for line in path.read_text().splitlines():
            name, separator, value = line.strip().partition("=")
            if separator and not name.startswith("#"):
                values[name.strip()] = value.strip().strip("\"'")
    return {**values, **os.environ}


def openrouter_model(env: dict[str, str]) -> ChatOpenAI:
    key = env.get("OPENROUTER_API_KEY")
    if not key:
        raise SystemExit("set OPENROUTER_API_KEY in your shell or in a .env file in this folder")
    return ChatOpenAI(model=env.get("FUNDTRAIL_MODEL") or DEFAULT_MODEL, api_key=key,
                      base_url=BASE_URL, max_tokens=4000, timeout=90, max_retries=2)
