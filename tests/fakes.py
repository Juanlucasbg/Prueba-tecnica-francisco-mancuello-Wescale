"""Test doubles and helpers. Injecting these makes the worker deterministic,
instead of relying on the stub's 10%-of-the-time random failure."""
from forge.config import MODEL_CHEAP
from forge.db import connect


class ScriptedLLM:
    """An LLMClient whose behaviour is fully scripted.

    - confidence/cost_usd: what a successful call returns.
    - fail_times: raise on the first N calls, then succeed.
    - always_fail: raise on every call.
    Records every model it was asked to use, to assert the priors-driven choice.
    """

    def __init__(self, *, confidence=0.9, cost_usd=0.04, fail_times=0, always_fail=False):
        self.confidence = confidence
        self.cost_usd = cost_usd
        self.fail_times = fail_times
        self.always_fail = always_fail
        self.calls = 0
        self.models = []

    def generate(self, prompt, model, seed=None):
        self.calls += 1
        self.models.append(model)
        if self.always_fail or self.calls <= self.fail_times:
            raise RuntimeError("upstream model timeout")
        return {
            "content": f"[{model}] concept for: {prompt[:60]}",
            "self_confidence": self.confidence,
            "cost_usd": self.cost_usd,
        }


class SpyNotifier:
    def __init__(self):
        self.alerts = []

    def alert(self, event, **context):
        self.alerts.append((event, context))

    def events(self):
        return [event for event, _ in self.alerts]


class QualityVaryingLLM:
    """Models the real world the stub cannot: the cheap model is genuinely worse
    (its output fails QA) while the default model is good. This lets us prove the
    learning loop protects QUALITY — reverting a promoted niche when the cheap
    model starts failing — not just cost."""

    def __init__(self, cheap_model=MODEL_CHEAP, good_conf=0.9, bad_conf=0.3, cost_usd=0.04):
        self.cheap_model = cheap_model
        self.good_conf = good_conf
        self.bad_conf = bad_conf
        self.cost_usd = cost_usd
        self.models = []

    def generate(self, prompt, model, seed=None):
        self.models.append(model)
        conf = self.bad_conf if model == self.cheap_model else self.good_conf
        return {
            "content": f"[{model}] concept for: {prompt[:60]}",
            "self_confidence": conf,
            "cost_usd": self.cost_usd,
        }


class RaisingNotifier:
    """A notifier whose adapter is broken (e.g. a failing Slack call). The worker
    must survive it, so alerting can never become a single point of failure."""

    def alert(self, event, **context):
        raise RuntimeError("notifier backend unreachable")


class FixedClock:
    def __init__(self, dt):
        self._dt = dt

    def now(self):
        return self._dt


def enqueue_one(brief_id=1):
    """Enqueue exactly one job, so retry/failure tests are deterministic."""
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO jobs (brief_id) VALUES (%s) RETURNING id", (brief_id,)
        ).fetchone()
        conn.commit()
        return row["id"]


def drain(worker):
    """Claim and process until the queue is empty (honours requeues)."""
    from forge.queue import claim_job

    while (job_id := claim_job()) is not None:
        worker.process(job_id)


def one_item(brief_id=1):
    """The most recent item for a brief (ordered, so it's safe with >1 item)."""
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM items WHERE brief_id = %s ORDER BY id DESC", (brief_id,)
        ).fetchone()


def prior_for(niche):
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM priors WHERE niche = %s", (niche,)
        ).fetchone()
