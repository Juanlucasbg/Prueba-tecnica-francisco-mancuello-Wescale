from .config import EWMA_ALPHA


def record_outcome(conn, niche: str, passed: bool) -> None:
    """Update the per-niche prior from a REAL outcome (the QA gate), not the model's
    self-grade. `weight` is a bounded EWMA of the pass rate in [0, 1]: the first
    observation seeds it, later ones blend in with EWMA_ALPHA. LEAST/GREATEST keep
    it in range so it can never drift unbounded the way the old additive nudge did.
    Does NOT commit — the caller owns the per-job transaction."""
    outcome = 1.0 if passed else 0.0
    conn.execute(
        "INSERT INTO priors (niche, weight, trials) VALUES (%s, %s, 1) "
        "ON CONFLICT (niche) DO UPDATE SET "
        "  weight = LEAST(1.0, GREATEST(0.0, "
        "             (1 - %s) * priors.weight + %s * EXCLUDED.weight)), "
        "  trials = priors.trials + 1, "
        "  updated_at = now()",
        (niche, outcome, EWMA_ALPHA, EWMA_ALPHA),
    )
