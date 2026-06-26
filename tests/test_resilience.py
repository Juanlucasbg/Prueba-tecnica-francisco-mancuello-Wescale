"""The unattended worker must survive transient failures in its own plumbing —
a DB blip while polling, or a broken alerting backend — without ever exiting."""
import forge.worker as worker_mod
from forge.qa import check
from forge.worker import Worker

from fakes import RaisingNotifier, SpyNotifier


def test_step_survives_db_error_while_polling(seeded_db, monkeypatch):
    # A DB blip during claim_job() must not escalate out of the loop.
    def boom():
        raise RuntimeError("connection reset by peer")

    monkeypatch.setattr(worker_mod, "claim_job", boom)
    monkeypatch.setattr(worker_mod.time, "sleep", lambda _s: None)
    spy = SpyNotifier()

    Worker(notifier=spy)._step()  # must not raise

    assert "worker_loop_error" in spy.events()


def test_step_survives_a_broken_notifier(seeded_db, monkeypatch):
    # Even if BOTH the work and the alerting fail, the worker stays alive.
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(worker_mod, "claim_job", boom)
    monkeypatch.setattr(worker_mod.time, "sleep", lambda _s: None)

    Worker(notifier=RaisingNotifier())._step()  # must not raise


def test_qa_rejects_explicit_zero_score():
    # An explicit score of 0.0 is real data, not "missing" — it must fail the
    # gate and must NOT silently fall through to self_confidence.
    assert check({"score": 0.0, "self_confidence": 0.9}) is False
    assert check({"self_confidence": 0.9}) is True
    assert check({}) is False
