import hashlib
import random
import time

# Per-call cost by model. The cheap one is plenty for this job,
# but nothing in the code makes that choice.
COST_BY_MODEL = {"big": 0.04, "small": 0.002}

def generate(prompt: str, model: str = "big", seed=None) -> dict:
    """Local stand-in for our model. No network, no keys. Returns the content, the
    model's OWN confidence in itself, and the cost. Sometimes fails or returns weak output."""
    h = int(hashlib.sha256(f"{prompt}:{seed}".encode()).hexdigest(), 16)
    rng = random.Random(h)
    time.sleep(0.05)
    if rng.random() < 0.10:
        raise RuntimeError("upstream model timeout")
    confidence = round(rng.uniform(0.3, 0.98), 2)  # the model grading itself
    content = f"[{model}] concept for: {prompt[:60]}"
    return {"content": content, "self_confidence": confidence, "cost_usd": COST_BY_MODEL[model]}
