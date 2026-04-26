import os
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")


class Settings:
    root_dir: Path = ROOT_DIR
    web_dir: Path = ROOT_DIR / "web"
    upload_dir: Path = ROOT_DIR / "uploads"

    database_path: Path = ROOT_DIR / os.getenv(
        "DATABASE_PATH", "data/ai_market_matrix.sqlite3"
    )
    default_provider: str = os.getenv("AI_PROVIDER", "demo").strip().lower() or "demo"

    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-5.2")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip(
        "/"
    )
    openai_enable_web_search: bool = os.getenv(
        "OPENAI_ENABLE_WEB_SEARCH", "true"
    ).lower() in {"1", "true", "yes", "on"}

    deepseek_api_key: str = os.getenv("DEEPSEEK_API_KEY", "")
    deepseek_model: str = os.getenv("DEEPSEEK_MODEL", "deepseek-reasoner")
    deepseek_base_url: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip(
        "/"
    )

    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-pro")
    gemini_base_url: str = os.getenv(
        "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
    ).rstrip("/")

    claude_api_key: str = os.getenv("CLAUDE_API_KEY", os.getenv("ANTHROPIC_API_KEY", ""))
    claude_model: str = os.getenv(
        "CLAUDE_MODEL", os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
    )
    claude_base_url: str = os.getenv("CLAUDE_BASE_URL", "https://api.anthropic.com").rstrip(
        "/"
    )

    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "25"))
    max_extracted_chars: int = int(os.getenv("MAX_EXTRACTED_CHARS", "160000"))
    ai_timeout_seconds: int = int(os.getenv("AI_TIMEOUT_SECONDS", "180"))


settings = Settings()
settings.upload_dir.mkdir(parents=True, exist_ok=True)
settings.database_path.parent.mkdir(parents=True, exist_ok=True)
