from forge.config import MAX_ATTEMPTS
from forge.queue import claim_job
from forge.testkit import item_count, job_row
from forge.worker import Worker

from fakes import ScriptedLLM, SpyNotifier, drain, enqueue_one, one_item, prior_for


def test_retry_then_success(seeded_db):
    job_id = enqueue_one()  # brief 1 -> niche 'guitar'
    llm = ScriptedLLM(fail_times=1, confidence=0.9)
    drain(Worker(llm=llm, notifier=SpyNotifier()))

    row = job_row(job_id)
    assert row["status"] == "done"
    assert row["attempts"] == 2  # failed once, then succeeded
    assert llm.calls == 2
    assert item_count() == 1


def test_retry_exhausts_to_failed(seeded_db):
    job_id = enqueue_one()
    llm = ScriptedLLM(always_fail=True)
    spy = SpyNotifier()
    drain(Worker(llm=llm, notifier=spy))

    row = job_row(job_id)
    assert row["status"] == "failed"  # dead-lettered, not silently 'done'
    assert row["attempts"] == MAX_ATTEMPTS
    assert row["last_error"]  # captured for debugging
    assert item_count() == 0  # nothing half-written
    assert "job_dead_lettered" in spy.events()  # we find out it broke


def test_qa_rejects_low_quality(seeded_db):
    enqueue_one()
    drain(Worker(llm=ScriptedLLM(confidence=0.3), notifier=SpyNotifier()))  # below 0.5

    item = one_item()
    assert item["status"] == "rejected"
    assert item["qa_passed"] is False

    prior = prior_for("guitar")
    assert prior["trials"] == 1  # the rejection still counts as evidence
    assert prior["weight"] == 0.0  # but the signal is negative


def test_qa_pass_marks_ready_and_positive_signal(seeded_db):
    enqueue_one()
    drain(Worker(llm=ScriptedLLM(confidence=0.9), notifier=SpyNotifier()))

    item = one_item()
    assert item["status"] == "ready"  # passed QA, awaiting human approval
    assert item["qa_passed"] is True

    assert prior_for("guitar")["weight"] == 1.0


def test_qa_failure_is_not_a_job_error(seeded_db):
    # A weak generation is a product outcome, not an infra failure: the job
    # completes (no retry), only the item is rejected.
    job_id = enqueue_one()
    drain(Worker(llm=ScriptedLLM(confidence=0.3), notifier=SpyNotifier()))

    row = job_row(job_id)
    assert row["status"] == "done"
    assert row["attempts"] == 1  # not retried
