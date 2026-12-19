"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BACKEND_DIR: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = Path(os.getenv("DATA_DIR", str(BACKEND_DIR / "data")))
BASE_IMAGES_DIR: Path = DATA_DIR / "base"
VARIANTS_DIR: Path = DATA_DIR / "variants"
DECOYS_DIR: Path = DATA_DIR / "decoys"
UPLOADS_DIR: Path = Path(os.getenv("UPLOADS_DIR", str(DATA_DIR / "uploads")))
GROUND_TRUTH_PATH: Path = DATA_DIR / "ground_truth.json"
EVAL_RESULTS_PATH: Path = DATA_DIR / "eval_results.json"
DB_PATH: Path = Path(os.getenv("DB_PATH", str(DATA_DIR / "duplens.db")))

# Default clustering threshold on the combined weighted Hamming distance (0..64).
# Chosen from threshold sweep on data/ground_truth.json (highest threshold with 0 false positives).
DEFAULT_THRESHOLD: float = float(os.getenv("DEFAULT_THRESHOLD", "10.0"))
CLUSTER_MODE: str = os.getenv("CLUSTER_MODE", "connected").strip().lower()
PHASH_WEIGHT: float = float(os.getenv("PHASH_WEIGHT", "0.6"))
DHASH_WEIGHT: float = float(os.getenv("DHASH_WEIGHT", "0.4"))
HASH_SIZE: int = int(os.getenv("HASH_SIZE", "8"))

# Upload & storage hardening limits.
ALLOWED_IMAGE_FORMATS: frozenset[str] = frozenset({"PNG", "JPEG", "WEBP", "BMP", "TIFF"})
MAX_UPLOAD_FILE_BYTES: int = int(os.getenv("MAX_UPLOAD_FILE_BYTES", str(20 * 1024 * 1024)))
MAX_FILES_PER_UPLOAD: int = int(os.getenv("MAX_FILES_PER_UPLOAD", "100"))
MAX_STORED_IMAGES: int = int(os.getenv("MAX_STORED_IMAGES", "1000"))
MAX_STORAGE_BYTES: int = int(os.getenv("MAX_STORAGE_BYTES", str(500 * 1024 * 1024)))

# Admin token for destructive endpoints (POST /reset). Disabled when empty.
ADMIN_TOKEN: str = os.getenv("ADMIN_TOKEN", "")

# CORS origins (prefer ALLOWED_ORIGINS, fallback to CORS_ORIGINS). Never allow wildcard "*".
_raw_origins = os.getenv("ALLOWED_ORIGINS") or os.getenv("CORS_ORIGINS") or "http://localhost:5173"
ALLOWED_ORIGINS: list[str] = [
    origin.strip()
    for origin in _raw_origins.split(",")
    if origin.strip() and origin.strip() != "*"
]
CORS_ORIGINS: list[str] = ALLOWED_ORIGINS

# Groq LLM configuration (Phase 2). Key stays on the backend only.
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
EXPLAIN_RATE_LIMIT_PER_MIN: int = int(os.getenv("EXPLAIN_RATE_LIMIT_PER_MIN", "30"))
ENABLE_VISION: bool = os.getenv("ENABLE_VISION", "false").strip().lower() in ("1", "true", "yes")


def ensure_directories() -> None:
    """Create required data and upload directories if they do not exist."""
    for directory in (DATA_DIR, BASE_IMAGES_DIR, VARIANTS_DIR, DECOYS_DIR, UPLOADS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
