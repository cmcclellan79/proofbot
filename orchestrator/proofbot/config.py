"""Settings, all from environment variables (set in deploy.yaml)."""
import os


def _int(key: str, default: int) -> int:
    return int(os.environ.get(key, default))


def _float(key: str, default: float) -> float:
    return float(os.environ.get(key, default))


DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://proofbot:proofbot@db:5432/proofbot")

# Public API auth. The API refuses to start without it.
API_TOKEN = os.environ.get("API_TOKEN", "")

# Prover model (vLLM, OpenAI-compatible)
PROVER_URL = os.environ.get("PROVER_URL", "http://prover:8000/v1")
PROVER_MODEL = os.environ.get("PROVER_MODEL", "deepseek-ai/DeepSeek-Prover-V2-7B")
PROVER_PROMPT_STYLE = os.environ.get("PROVER_PROMPT_STYLE", "deepseek")  # deepseek | kimina
if PROVER_PROMPT_STYLE not in ("deepseek", "kimina"):
    raise ValueError(f"PROVER_PROMPT_STYLE must be deepseek or kimina, got {PROVER_PROMPT_STYLE!r}")
PROVER_TEMPERATURE = _float("PROVER_TEMPERATURE", 0.8)
PROVER_TOP_P = _float("PROVER_TOP_P", 0.95)
PROVER_MAX_TOKENS = _int("PROVER_MAX_TOKENS", 8192)

# Lean checker (Kimina Lean Server)
LEAN_URL = os.environ.get("LEAN_URL", "http://lean:8000")
LEAN_API_KEY = os.environ.get("LEAN_API_KEY", "")
CHECK_TIMEOUT_S = _int("CHECK_TIMEOUT_S", 60)

# Search budgets per mode
MODES = {
    "assurance": {
        "max_attempts": _int("ASSURANCE_MAX_ATTEMPTS", 256),
        "timeout_s": _int("ASSURANCE_TIMEOUT_S", 1800),
    },
    "bulk": {
        "max_attempts": _int("BULK_MAX_ATTEMPTS", 16),
        "timeout_s": _int("BULK_TIMEOUT_S", 120),
    },
}

# Start a fresh attempt (no repair context) every N attempts, for search diversity.
RESTART_EVERY = _int("RESTART_EVERY", 4)

# Jobs each worker replica runs at once.
WORKER_CONCURRENCY = _int("WORKER_CONCURRENCY", 8)
