from forge.queue import claim_job
from forge.testkit import enqueue_all, item_count
from forge.worker import process

def test_pipeline_processes_jobs(seeded_db):
    enqueue_all()
    processed = 0
    while True:
        job_id = claim_job()
        if job_id is None:
            break
        process(job_id)
        processed += 1
    assert processed >= 1
    assert item_count() >= 1
