"""Runtime settings, read from environment variables (or a .env file next to the backend)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:  # optional dependency
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except Exception:  # pragma: no cover
    pass


def _bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None or val == "":
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _verify_ssl():
    """True / False / path to a CA bundle (corporate CAs are common on Data Center)."""
    val = os.getenv("BITBUCKET_VERIFY_SSL", "true").strip()
    if val.lower() in {"0", "false", "no", "off"}:
        return False
    if val.lower() in {"1", "true", "yes", "on", ""}:
        return True
    return val  # treat as CA bundle path


@dataclass
class Settings:
    # Bitbucket Data Center
    bitbucket_base_url: str = os.getenv("BITBUCKET_BASE_URL", "").rstrip("/")
    bitbucket_token: str = os.getenv("BITBUCKET_TOKEN", "")  # HTTP access token (Bearer)
    bitbucket_username: str = os.getenv("BITBUCKET_USERNAME", "")
    bitbucket_password: str = os.getenv("BITBUCKET_PASSWORD", "")
    verify_ssl: object = None
    request_timeout: float = float(os.getenv("BITBUCKET_TIMEOUT", "60"))
    max_concurrency: int = int(os.getenv("BITBUCKET_MAX_CONCURRENCY", "6"))

    # Analysis limits
    context_lines: int = int(os.getenv("DIFF_CONTEXT_LINES", "5"))
    max_files: int = int(os.getenv("MAX_FILES", "300"))
    max_source_bytes: int = int(os.getenv("MAX_SOURCE_BYTES", "200000"))  # per file embedded in handoff
    include_full_source: bool = _bool("INCLUDE_FULL_SOURCE", True)

    # Explanation (LLM) — "none" | "anthropic" | "openai"
    llm_provider: str = os.getenv("LLM_PROVIDER", "none").strip().lower()
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    anthropic_model: str = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    anthropic_base_url: str = os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    llm_max_prompt_chars: int = int(os.getenv("LLM_MAX_PROMPT_CHARS", "120000"))
    llm_timeout: float = float(os.getenv("LLM_TIMEOUT", "180"))

    # Web
    cors_origins: str = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")

    def __post_init__(self):
        if self.verify_ssl is None:
            self.verify_ssl = _verify_ssl()

    @property
    def llm_enabled(self) -> bool:
        if self.llm_provider == "anthropic":
            return bool(self.anthropic_api_key)
        if self.llm_provider == "openai":
            return bool(self.openai_api_key) or "localhost" in self.openai_base_url
        return False


settings = Settings()
