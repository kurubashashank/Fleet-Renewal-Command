"""Application configuration loaded safely from environment variables."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

RENEWAL_ROOT = Path(__file__).resolve().parents[2]
ROOT = RENEWAL_ROOT
_ENV_ASSIGNMENT = re.compile(r"^\s*[A-Za-z_][A-Za-z0-9_]*\s*=")
_env_path = RENEWAL_ROOT / ".env"
if _env_path.is_file():
    _env_lines = _env_path.read_text(encoding="utf-8").splitlines()
    _active_lines = [line for line in _env_lines if line.strip() and not line.lstrip().startswith("#")]
    if all(_ENV_ASSIGNMENT.match(line) for line in _active_lines):
        load_dotenv(_env_path, override=False)


@dataclass(frozen=True)
class Settings:
    """Typed application settings without exposing raw secrets in public summaries."""

    app_name: str = "Renewal Intelligence — WorkElate Challenge Console"
    app_version: str = "1.0.0"
    app_env: str = os.getenv("APP_ENV", "development")
    api_host: str = os.getenv("API_HOST", "127.0.0.1")
    api_port: int = int(os.getenv("API_PORT", "8000"))
    frontend_origin: str = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")

    xai_api_key: Optional[str] = os.getenv("XAI_API_KEY") or None
    grok_model: str = os.getenv("GROK_MODEL", "grok-4.7")

    gemini_api_key: Optional[str] = os.getenv("GEMINI_API_KEY") or None
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")

    llm_timeout_seconds: float = float(
        os.getenv("AI_TIMEOUT_SECONDS", os.getenv("LLM_TIMEOUT_SECONDS", "25"))
    )
    llm_max_retries: int = int(os.getenv("LLM_MAX_RETRIES", "1"))
    gemini_api_mode: str = os.getenv("GEMINI_API_MODE", "auto").strip().lower()

    renewal_root: Path = RENEWAL_ROOT
    data_root: Path = RENEWAL_ROOT / "data"
    outputs_root: Path = RENEWAL_ROOT / "outputs"

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origin.split(",") if origin.strip()]

    @property
    def ai_timeout_seconds(self) -> float:
        return min(max(self.llm_timeout_seconds, 5), 60)

    @property
    def normalized_gemini_api_mode(self) -> str:
        if self.gemini_api_mode in {"auto", "interactions", "generate_content"}:
            return self.gemini_api_mode
        return "auto"

    def sanitized_summary(self) -> dict:
        """Return configuration details safe for UI and API responses."""
        return {
            "app_name": self.app_name,
            "app_version": self.app_version,
            "app_env": self.app_env,
            "provider_priority": ["grok", "gemini"],
            "grok_configured": bool(self.xai_api_key),
            "grok_model": self.grok_model,
            "gemini_configured": bool(self.gemini_api_key),
            "gemini_model": self.gemini_model,
            "llm_timeout_seconds": self.llm_timeout_seconds,
            "llm_max_retries": self.llm_max_retries,
            "datasets": {
                "1000": str(self.data_root / "1000" / "renewal"),
                "10000": str(self.data_root / "10000" / "renewal"),
            },
        }


settings = Settings()
settings.outputs_root.mkdir(parents=True, exist_ok=True)
