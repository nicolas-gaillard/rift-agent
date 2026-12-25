"""Paths and model configuration."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RULES_DIR, CARDS_DIR = DATA_DIR / "rules", DATA_DIR / "cards"
DB_PATH, LOG_PATH, GOLDEN_PATH = (
    DATA_DIR / "riftbound.duckdb",
    ROOT / "logs" / "runs.jsonl",
    ROOT / "evals" / "golden.jsonl",
)

GO_BASE_URL = "https://opencode.ai/inference/go/openai/v1"
DEFAULT_MODEL = "deepseek-v4.1-flash"


def get_api_key() -> str:
    key = os.environ.get("OPENCODE_GO_API_KEY")
    if not key:
        try:
            lines = (ROOT / ".env").read_text().splitlines()
        except OSError:
            lines = []
        for line in lines:
            if line.strip().startswith("OPENCODE_GO_API_KEY="):
                key = line.split("=", 1)[1].strip().strip("\"'")
    if not key:
        raise RuntimeError("Set OPENCODE_GO_API_KEY in the environment or .env")
    return key


def get_model_name() -> str:
    return os.environ.get("RIFT_MODEL", DEFAULT_MODEL)


def rules_pdf(lang: str) -> Path:
    suffix = {"en": "En_EN.pdf", "fr": "fr_FR.pdf"}[lang]
    files = sorted(RULES_DIR.glob(f"*{suffix}"))
    if not files:
        raise FileNotFoundError(f"No rules PDF matching *{suffix} in {RULES_DIR}")
    return files[-1]
