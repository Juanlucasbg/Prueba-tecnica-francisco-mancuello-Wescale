from .config import MIN_TRIALS, MODEL_CHEAP, MODEL_DEFAULT, PROMOTE_THRESHOLD
from .llm import LLMClient


def choose_model(conn, niche: str) -> str:
    """Read the learned priors and pick a model. This is the line that was missing:
    generation now *consumes* what learning produces, closing the loop.

    A niche is promoted to the cheaper model only once it has enough evidence
    (MIN_TRIALS) AND a proven pass rate (PROMOTE_THRESHOLD). Otherwise we stay on
    the safe default. If a promoted niche later regresses, its EWMA decays below
    the threshold and this falls back to the default automatically.
    """
    row = conn.execute(
        "SELECT weight, trials FROM priors WHERE niche = %s", (niche,)
    ).fetchone()
    if row and row["trials"] >= MIN_TRIALS and row["weight"] >= PROMOTE_THRESHOLD:
        return MODEL_CHEAP
    return MODEL_DEFAULT


def run_generation(conn, brief, llm: LLMClient, attempts: int = 1) -> dict:
    """Generate one item and insert it as 'new'. Does NOT commit — the caller owns
    the per-job transaction. `seed=attempts` makes each retry draw a fresh sample
    (the model is deterministic on prompt+seed, so without this a failing brief
    would fail identically forever)."""
    model = choose_model(conn, brief["niche"])
    out = llm.generate(brief["prompt"], model=model, seed=attempts)
    row = conn.execute(
        "INSERT INTO items (brief_id, content, score, status, model, cost_usd) "
        "VALUES (%s, %s, %s, 'new', %s, %s) RETURNING id",
        (brief["id"], out["content"], out["self_confidence"], model, out["cost_usd"]),
    ).fetchone()
    return {"item_id": row["id"], "model": model, **out}
