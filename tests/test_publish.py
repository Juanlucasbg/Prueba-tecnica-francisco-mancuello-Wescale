import pytest

from forge import items
from forge.db import connect
from forge.queue import claim_job
from forge.publish import NotApprovedError, publish
from forge.worker import Worker

from fakes import ScriptedLLM, SpyNotifier, drain, enqueue_one, one_item


def _status(item_id):
    with connect() as conn:
        return conn.execute(
            "SELECT status FROM items WHERE id = %s", (item_id,)
        ).fetchone()["status"]


def test_publish_requires_human_approval(seeded_db):
    enqueue_one()
    Worker(llm=ScriptedLLM(confidence=0.9), notifier=SpyNotifier()).process(claim_job())
    item_id = one_item()["id"]

    # 'ready' but not approved -> the gate refuses.
    with pytest.raises(NotApprovedError):
        publish(item_id)

    items.approve(item_id)  # a human approves
    publish(item_id)
    assert _status(item_id) == "published"


def test_approve_rejects_out_of_order_transition(seeded_db):
    enqueue_one()
    Worker(llm=ScriptedLLM(confidence=0.3), notifier=SpyNotifier()).process(claim_job())
    item_id = one_item()["id"]  # rejected by QA, not 'ready'

    with pytest.raises(ValueError):
        items.approve(item_id)  # cannot approve a rejected item


def test_worker_never_publishes(seeded_db):
    enqueue_one()
    drain(Worker(llm=ScriptedLLM(confidence=0.9), notifier=SpyNotifier()))
    with connect() as conn:
        statuses = [
            r["status"] for r in conn.execute("SELECT status FROM items").fetchall()
        ]
    assert "published" not in statuses  # autonomy stops at 'ready'
