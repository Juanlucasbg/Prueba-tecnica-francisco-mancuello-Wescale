from forge.config import PROMOTE_THRESHOLD
from forge.db import connect
from forge.generate import choose_model
from forge.queue import claim_job
from forge.worker import Worker

from fakes import (
    QualityVaryingLLM,
    ScriptedLLM,
    SpyNotifier,
    enqueue_one,
    one_item,
    prior_for,
)


def _set_prior(niche, weight, trials):
    with connect() as conn:
        conn.execute(
            "INSERT INTO priors (niche, weight, trials) VALUES (%s, %s, %s) "
            "ON CONFLICT (niche) DO UPDATE SET weight = %s, trials = %s",
            (niche, weight, trials, weight, trials),
        )
        conn.commit()


def test_cold_niche_uses_default_model(seeded_db):
    with connect() as conn:
        assert choose_model(conn, "guitar") == "big"


def test_proven_niche_is_promoted_to_cheap_model(seeded_db):
    _set_prior("guitar", weight=0.95, trials=50)  # enough evidence + high pass rate
    with connect() as conn:
        assert choose_model(conn, "guitar") == "small"


def test_low_passrate_stays_on_default_model(seeded_db):
    _set_prior("guitar", weight=0.4, trials=50)  # enough evidence, poor pass rate
    with connect() as conn:
        assert choose_model(conn, "guitar") == "big"


def test_insufficient_evidence_stays_on_default_model(seeded_db):
    _set_prior("guitar", weight=0.99, trials=3)  # great rate, too few trials
    with connect() as conn:
        assert choose_model(conn, "guitar") == "big"


def test_priors_drive_the_worker_model_choice(seeded_db):
    # This is the closed loop: what learning wrote actually changes generation.
    _set_prior("guitar", weight=0.95, trials=50)
    enqueue_one()  # brief 1 -> guitar
    llm = ScriptedLLM(confidence=0.9)
    Worker(llm=llm, notifier=SpyNotifier()).process(claim_job())
    assert llm.models[-1] == "small"


def test_loop_reverts_to_protect_quality(seeded_db):
    # The payoff of closing the loop: when the cheap model is genuinely worse for
    # a niche, the loop detects it via QA and reverts to the safe model — so the
    # loop protects QUALITY, not just cost. (The stub can't show this because its
    # quality is independent of the model; this fake makes the cheap model worse.)
    _set_prior("guitar", weight=PROMOTE_THRESHOLD + 0.05, trials=50)  # promoted niche
    with connect() as conn:
        assert choose_model(conn, "guitar") == "small"

    llm = QualityVaryingLLM()  # 'small' fails QA, 'big' passes
    worker = Worker(llm=llm, notifier=SpyNotifier())

    # First job runs on the promoted (cheap) model and fails the gate.
    enqueue_one(brief_id=1)  # guitar
    worker.process(claim_job())
    assert llm.models[-1] == "small"
    assert one_item(brief_id=1)["status"] == "rejected"

    # The loop reacted: the failing niche is demoted back to the safe model.
    with connect() as conn:
        assert choose_model(conn, "guitar") == "big"

    # And the next generation passes again — quality recovered on its own.
    enqueue_one(brief_id=1)
    worker.process(claim_job())
    assert llm.models[-1] == "big"
    with connect() as conn:
        latest = conn.execute(
            "SELECT status FROM items WHERE brief_id = 1 ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert latest["status"] == "ready"


def test_learning_uses_qa_outcome_not_self_confidence(seeded_db, monkeypatch):
    # Force a high self-grade but a failing QA gate. If learning keyed on the
    # model's self_confidence the prior would rise; it must instead fall, proving
    # the signal is the real QA outcome.
    monkeypatch.setattr("forge.qa.check", lambda item: False)
    enqueue_one()
    llm = ScriptedLLM(confidence=0.95)  # the model is sure of itself...
    Worker(llm=llm, notifier=SpyNotifier()).process(claim_job())

    assert prior_for("guitar")["weight"] == 0.0  # ...but the gate said no
