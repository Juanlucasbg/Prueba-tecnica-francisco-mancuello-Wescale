import threading

from forge.queue import claim_job
from forge.testkit import enqueue_all, expire_lease, job_row


def test_claim_atomic_under_concurrency(seeded_db):
    enqueue_all()  # one job per seeded brief
    from forge.db import connect
    with connect() as conn:
        expected = conn.execute("SELECT count(*) AS n FROM jobs").fetchone()["n"]

    claimed = []
    lock = threading.Lock()

    def drain():
        while True:
            job_id = claim_job()
            if job_id is None:
                return
            with lock:
                claimed.append(job_id)

    threads = [threading.Thread(target=drain) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # No job is handed to two workers, and the queue drains completely.
    assert len(claimed) == len(set(claimed))  # no double-claim
    assert len(claimed) == expected           # nothing lost under contention


def test_claim_reclaims_expired_lease(seeded_db):
    enqueue_all()
    # Drain every job to 'running' so the only future candidate is the one we orphan.
    first = claim_job()
    assert first is not None
    assert job_row(first)["attempts"] == 1
    while claim_job() is not None:
        pass

    expire_lease(first)  # simulate a worker that died holding the lease

    again = claim_job()
    assert again == first  # the orphaned job is reclaimed, not lost
    assert job_row(first)["attempts"] == 2


def test_claim_skips_unexpired_lease(seeded_db):
    enqueue_all()
    claimed = set()
    while (job_id := claim_job()) is not None:
        claimed.add(job_id)

    # Every job is now 'running' with a live lease; a further claim returns nothing.
    assert claim_job() is None
    assert len(claimed) >= 1
