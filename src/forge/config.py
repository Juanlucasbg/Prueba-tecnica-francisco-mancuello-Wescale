"""Single source of truth for tunable policy.

Everything is environment-overridable with a safe default, so behaviour can be
tuned per deployment without code changes and pinned deterministically in tests.
"""
import os


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def _float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


# --- Queue / reliability -------------------------------------------------
# How long a claimed job stays leased before another worker may reclaim it.
# Generation takes ~0.1s, so this is an enormous safety margin; its only job is
# to bound how long a job stays stuck after a worker is killed mid-flight.
LEASE_SECONDS = _int("FORGE_LEASE_SECONDS", 300)
# Total attempts before a job is dead-lettered to 'failed'.
MAX_ATTEMPTS = _int("FORGE_MAX_ATTEMPTS", 3)

# --- Quality gate --------------------------------------------------------
QA_THRESHOLD = _float("FORGE_QA_THRESHOLD", 0.5)

# --- Learning loop -------------------------------------------------------
# Smoothing factor for the per-niche EWMA pass rate stored in priors.weight.
EWMA_ALPHA = _float("FORGE_EWMA_ALPHA", 0.2)
# A niche must clear this pass rate AND have at least MIN_TRIALS of evidence
# before generation promotes it to the cheaper model.
PROMOTE_THRESHOLD = _float("FORGE_PROMOTE_THRESHOLD", 0.8)
MIN_TRIALS = _int("FORGE_MIN_TRIALS", 20)

# --- Models / cost -------------------------------------------------------
MODEL_DEFAULT = os.environ.get("FORGE_MODEL_DEFAULT", "big")
MODEL_CHEAP = os.environ.get("FORGE_MODEL_CHEAP", "small")
# Soft daily ceiling. When the day's spend reaches it, the worker pauses and
# alerts instead of generating more.
DAILY_BUDGET_USD = _float("FORGE_DAILY_BUDGET_USD", 50.0)


def _validate() -> None:
    """Fail loudly at import time on a misconfiguration, rather than behaving
    oddly at runtime (e.g. dead-lettering every job, or 'learning' that can never
    change the model choice because both models are the same)."""
    if MAX_ATTEMPTS < 1:
        raise ValueError(f"FORGE_MAX_ATTEMPTS must be >= 1, got {MAX_ATTEMPTS}")
    if not 0.0 <= EWMA_ALPHA <= 1.0:
        raise ValueError(f"FORGE_EWMA_ALPHA must be in [0, 1], got {EWMA_ALPHA}")
    if not 0.0 <= PROMOTE_THRESHOLD <= 1.0:
        raise ValueError(
            f"FORGE_PROMOTE_THRESHOLD must be in [0, 1], got {PROMOTE_THRESHOLD}"
        )
    if MIN_TRIALS < 0:
        raise ValueError(f"FORGE_MIN_TRIALS must be >= 0, got {MIN_TRIALS}")
    if DAILY_BUDGET_USD < 0:
        raise ValueError(
            f"FORGE_DAILY_BUDGET_USD must be >= 0, got {DAILY_BUDGET_USD}"
        )
    if MODEL_DEFAULT == MODEL_CHEAP:
        raise ValueError(
            "FORGE_MODEL_DEFAULT and FORGE_MODEL_CHEAP must differ, otherwise "
            f"priors can never change the model choice (both are '{MODEL_DEFAULT}')"
        )


_validate()
