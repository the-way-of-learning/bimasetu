"""Central configuration, read from environment variables and `backend/.env`.

Every tunable lives here. The most important switch is `AI_PROVIDER`:

    AI_PROVIDER=gemini  -> Google Gemini (Flash for analysis, Live API for the
                           private voice assistant)
    AI_PROVIDER=mock    -> deterministic, key-free provider (offline demos,
                           unit tests)
    AI_PROVIDER=openai  -> placeholder; implement app/ai/openai/* to enable

If `gemini` is selected but no credentials are configured, the factory falls
back to `mock` and logs a loud warning, so the demo never crashes on stage.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"


class Settings(BaseSettings):
    """All runtime settings. Field names map to upper-case env variables."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # ---- Runtime -------------------------------------------------------------
    # development | staging | production. In production, missing AI
    # credentials fail startup instead of silently falling back to `mock`.
    environment: Literal["development", "staging", "production"] = "development"
    # DEBUG | INFO | WARNING | ERROR
    log_level: str = "INFO"
    # "text" for humans in a terminal, "json" for log collectors (Cloud
    # Logging, Loki, ELK). One JSON object per line.
    log_format: Literal["text", "json"] = "text"

    # ---- AI provider switch --------------------------------------------------
    ai_provider: Literal["gemini", "mock", "openai"] = "gemini"

    # ---- Google Gemini -------------------------------------------------------
    # Either an AI Studio key (GEMINI_API_KEY) or Vertex AI on Google Cloud
    # (GOOGLE_GENAI_USE_VERTEXAI=true + project/location, using ADC
    # credentials).
    gemini_api_key: str | None = None
    google_genai_use_vertexai: bool = False
    google_cloud_project: str | None = None
    google_cloud_location: str = "us-central1"
    # Model names change often — override them in .env. `uv run python -m
    # app.ai.gemini.check` lists the models your key can see.
    gemini_analysis_model: str = "gemini-2.5-flash"
    gemini_live_model: str = "gemini-2.5-flash-native-audio-preview-09-2025"
    gemini_insights_model: str = "gemini-2.5-flash"
    gemini_live_voice: str = "Puck"

    # ---- OpenAI (future) -----------------------------------------------------
    openai_api_key: str | None = None

    # ---- Cost meter (estimates, USD per 1M tokens; converted to INR) ---------
    usd_to_inr: float = 85.0
    price_analysis_input_per_m: float = 0.30
    price_analysis_audio_input_per_m: float = 1.00
    price_analysis_output_per_m: float = 2.50
    price_live_input_per_m: float = 3.00
    price_live_output_per_m: float = 12.00

    # ---- Voice activity detection on the listening stream --------------------
    vad_sample_rate: int = 16_000
    # Silence that closes an utterance.
    vad_end_silence_ms: int = 700
    # Force-cut long monologues so ticks stay "live".
    vad_max_utterance_ms: int = 12_000
    # Ignore clicks / bumps.
    vad_min_utterance_ms: int = 400
    # Absolute floor; an adaptive noise floor is tracked on top.
    vad_min_rms: float = 350.0

    # ---- Storage / web -------------------------------------------------------
    db_path: Path = BACKEND_DIR / "var" / "bimasetu.sqlite3"
    # Conversation audio, utterance clips and customer voice confirmations, one
    # folder per sale (see app/store/recordings.py). Lives next to the policy
    # files; git-ignored.
    recordings_dir: Path = DATA_DIR / "recordings"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    # Public base URL of the frontend, used to build the customer's WhatsApp/SMS
    # link.
    public_app_url: str = "http://localhost:5173"


@lru_cache
def get_settings() -> Settings:
    """Returns the cached settings singleton.

    Tests may call `get_settings.cache_clear()` to reload the environment.
    """
    return Settings()
