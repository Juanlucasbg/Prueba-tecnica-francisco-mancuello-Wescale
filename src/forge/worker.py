import logging
import time
from dataclasses import dataclass, field

from . import items, learn, qa
from .clock import Clock, SystemClock
from .config import DAILY_BUDGET_USD, MAX_ATTEMPTS
from .db import connect
from .generate import run_generation
from .llm import LLMClient, StubLLM
from .notify import LogNotifier, Notifier
from .queue import claim_job
# Publishing is deliberately NOT imported into the worker: nothing goes live
# without human approval, so it is reachable only through the review CLI.

log = logging.getLogger("forge")

IDLE_POLL_SECONDS = 1
BUDGET_PAUSE_SECONDS = 60


@dataclass
class Worker:
    """Orchestrates one job at a time. Collaborators are injected so the loop is
    testable with fakes and the live stub is just the default adapter."""

    llm: LLMClient = field(default_factory=StubLLM)
    notifier: Notifier = field(default_factory=LogNotifier)
    clock: Clock = field(default_factory=SystemClock)

    def process(self, job_id: int) -> None:
        with connect() as conn:
            job = conn.execute(
                "SELECT * FROM jobs WHERE id = %s", (job_id,)
            ).fetchone()
            brief = conn.execute(
                "SELECT * FROM briefs WHERE id = %s", (job["brief_id"],)
            ).fetchone()
        attempts = job["attempts"]

        # A job that has burned all its attempts — e.g. by crashing the worker
        # before reaching the except below, then being reclaimed past the limit —
        # is dead-lettered, never reprocessed. This is the poison-job backstop.
        if attempts > MAX_ATTEMPTS:
            self._fail(job_id, "exceeded max attempts before processing")
            self._safe_alert(
                "job_dead_lettered", job_id=job_id, attempts=attempts
            )
            return

        try:
            # One transaction per job: item insert, QA outcome, prior update and
            # job completion commit together, or roll back together. A crash in
            # the middle leaves no half-written item to be duplicated on reclaim.
            with connect() as conn:
                gen = run_generation(conn, brief, self.llm, attempts)
                passed = qa.check(gen)  # the gate now actually governs
                items.set_outcome(conn, gen["item_id"], passed)
                learn.record_outcome(conn, brief["niche"], passed)
                self._finish(conn, job_id, "done")
                conn.commit()
            if not passed:
                log.info(
                    "qa rejected job=%s item=%s score=%s",
                    job_id, gen["item_id"], gen["self_confidence"],
                )
        except Exception as e:
            self._handle_failure(job_id, attempts, e)

    def run(self) -> None:
        log.info("worker started")
        while True:
            self._step()

    def _step(self) -> None:
        """One iteration of the loop, extracted so its resilience is testable.
        Nothing — not a DB blip during polling, nor a failure while dead-lettering,
        nor even a throwing notifier — may kill the unattended worker. Orphaned
        jobs are reclaimed once their lease expires, and the poison-job guard
        stops one that keeps crashing."""
        try:
            if self._over_budget():
                self._safe_alert("budget_exhausted", limit_usd=DAILY_BUDGET_USD)
                time.sleep(BUDGET_PAUSE_SECONDS)
                return
            job_id = claim_job()
            if job_id is None:
                time.sleep(IDLE_POLL_SECONDS)
                return
            log.info("processing job=%s", job_id)
            self.process(job_id)
        except Exception as e:
            log.error("unhandled error in worker loop: %s", e)
            self._safe_alert("worker_loop_error", error=str(e))
            time.sleep(IDLE_POLL_SECONDS)

    def _safe_alert(self, event: str, **context) -> None:
        """Alerting must never be able to take the worker down: a broken notifier
        adapter (e.g. a failing Slack/PagerDuty call) is logged, not propagated."""
        try:
            self.notifier.alert(event, **context)
        except Exception as e:
            log.error("notifier failed for event=%s: %s", event, e)

    # --- failure handling ------------------------------------------------
    def _handle_failure(self, job_id: int, attempts: int, err: Exception) -> None:
        msg = f"{type(err).__name__}: {err}"
        if attempts >= MAX_ATTEMPTS:
            self._fail(job_id, msg)
            self._safe_alert(
                "job_dead_lettered", job_id=job_id, attempts=attempts, error=msg
            )
        else:
            self._requeue(job_id, msg)
            log.warning(
                "job=%s failed (attempt %s/%s), requeued: %s",
                job_id, attempts, MAX_ATTEMPTS, msg,
            )

    def _fail(self, job_id: int, error: str) -> None:
        with connect() as conn:
            conn.execute(
                "UPDATE jobs SET status = 'failed', finished_at = now(), "
                "last_error = %s WHERE id = %s",
                (error, job_id),
            )
            conn.commit()

    def _requeue(self, job_id: int, error: str) -> None:
        with connect() as conn:
            conn.execute(
                "UPDATE jobs SET status = 'pending', locked_until = NULL, "
                "last_error = %s WHERE id = %s",
                (error, job_id),
            )
            conn.commit()

    def _finish(self, conn, job_id: int, status: str) -> None:
        conn.execute(
            "UPDATE jobs SET status = %s, finished_at = now() WHERE id = %s",
            (status, job_id),
        )

    # --- cost control ----------------------------------------------------
    def _over_budget(self) -> bool:
        day_start = self.clock.now().replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        with connect() as conn:
            spent = conn.execute(
                "SELECT coalesce(sum(cost_usd), 0) AS s FROM items "
                "WHERE created_at >= %s",
                (day_start,),
            ).fetchone()["s"]
        return spent >= DAILY_BUDGET_USD


# --- module-level façade: preserves the public contract the scripts and the
# smoke test depend on (process(job_id), main()), backed by a default Worker.
_default_worker: Worker | None = None


def _worker() -> Worker:
    global _default_worker
    if _default_worker is None:
        _default_worker = Worker()
    return _default_worker


def process(job_id: int) -> None:
    _worker().process(job_id)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    Worker().run()
