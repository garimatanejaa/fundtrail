"""The chat model: OpenRouter by default, or any OpenAI-compatible endpoint."""
import os
from pathlib import Path

from langchain_openai import ChatOpenAI

OPENROUTER_URL = "https://openrouter.ai/api/v1"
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


def chat_model(env: dict[str, str]) -> ChatOpenAI:
    url = env.get("FUNDTRAIL_BASE_URL")
    model = env.get("FUNDTRAIL_MODEL")
    key = env.get("FUNDTRAIL_API_KEY")
    if url:
        if not model:
            raise SystemExit("set FUNDTRAIL_MODEL to a model your FUNDTRAIL_BASE_URL serves")
        # Never fall back to the OpenRouter key: it must not reach another provider.
        key = key or "not-needed"  # local servers ignore it, the client requires one
    else:
        url, model = OPENROUTER_URL, model or DEFAULT_MODEL
        key = key or env.get("OPENROUTER_API_KEY")
        if not key:
            raise SystemExit("set OPENROUTER_API_KEY in your shell or in a .env file in this folder,"
                             " or FUNDTRAIL_BASE_URL for another provider")
    return ChatOpenAI(model=model, api_key=key, base_url=url,
                      max_tokens=4000, timeout=90, max_retries=2)
