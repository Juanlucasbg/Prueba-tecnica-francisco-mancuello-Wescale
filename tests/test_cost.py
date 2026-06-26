from datetime import datetime, timezone

import pytest

import forge.worker as worker_mod
from forge.config import DAILY_BUDGET_USD
from forge.db import connect
from forge.queue import claim_job
from forge.testkit import job_row
from forge.worker import Worker

from fakes import FixedClock, ScriptedLLM, SpyNotifier, enqueue_one, one_item


def test_cost_and_model_are_recorded(seeded_db):
    enqueue_one()
    Worker(llm=ScriptedLLM(confidence=0.9, cost_usd=0.04), notifier=SpyNotifier()).process(
        claim_job()
    )
    item = one_item()
    assert item["model"] == "big"
    assert item["cost_usd"] == pytest.approx(0.04)


def test_budget_guard_trips_at_the_ceiling(seeded_db):
    worker = Worker(llm=ScriptedLLM(), notifier=SpyNotifier())
    assert worker._over_budget() is False

    with connect() as conn:
        conn.execute(
            "INSERT INTO items (brief_id, content, cost_usd) VALUES (1, 'spend', %s)",
            (DAILY_BUDGET_USD,),
        )
        conn.commit()

    assert worker._over_budget() is True


def test_step_pauses_and_alerts_when_over_budget(seeded_db, monkeypatch):
    # End-to-end: when the day's spend hits the ceiling, a worker tick alerts and
    # does NOT process the waiting job — it pauses instead of spending more.
    with connect() as conn:
        conn.execute(
            "INSERT INTO items (brief_id, content, cost_usd) VALUES (1, 'spend', %s)",
            (DAILY_BUDGET_USD,),
        )
        conn.commit()
    job_id = enqueue_one(brief_id=1)
    monkeypatch.setattr(worker_mod.time, "sleep", lambda _s: None)
    spy = SpyNotifier()
    llm = ScriptedLLM()

    # Fixed clock (the seam exists for exactly this) avoids any midnight/TZ edge.
    Worker(llm=llm, notifier=spy, clock=FixedClock(datetime.now(timezone.utc)))._step()

    assert "budget_exhausted" in spy.events()
    assert job_row(job_id)["status"] == "pending"  # untouched
    assert llm.calls == 0  # the guard prevented any generation attempt
