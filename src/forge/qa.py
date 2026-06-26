from .config import QA_THRESHOLD


def check(item) -> bool:
    """The quality gate: an item passes if its signal meets the threshold.
    Prefer a graded `score` when present, else the model's self-confidence."""
    score = item.get("score")
    if score is None:
        score = item.get("self_confidence")
    return (score if score is not None else 0.0) >= QA_THRESHOLD
