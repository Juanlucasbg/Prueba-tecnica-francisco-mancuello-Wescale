from .db import connect

def update_priors(brief, gen_result):
    """Nudge our priors so we make more of what's working."""
    delta = gen_result["self_confidence"] - 0.5
    with connect() as conn:
        conn.execute(
            "INSERT INTO priors (niche, weight) VALUES (%s, 1.0 + %s) "
            "ON CONFLICT (niche) DO UPDATE SET weight = priors.weight + %s, updated_at = now()",
            (brief["niche"], delta, delta),
        )
        conn.commit()
