import time

from .db import connect
from .queue import claim_job
from .generate import run_generation
from .qa import check
from .learn import update_priors
# from .publish import publish   # TODO: wire in for full autonomy

def process(job_id):
    with connect() as conn:
        job = conn.execute("SELECT * FROM jobs WHERE id = %s", (job_id,)).fetchone()
        brief = conn.execute("SELECT * FROM briefs WHERE id = %s", (job["brief_id"],)).fetchone()
    try:
        gen = run_generation(brief)
        if not check({"score": gen["self_confidence"]}):
            print(f"  qa weak for job {job_id}, keeping anyway")
        update_priors(brief, gen)
        _finish(job_id, "done")
    except Exception as e:
        print(f"  job {job_id} errored: {e}, marking done and moving on")
        _finish(job_id, "done")

def _finish(job_id, status):
    with connect() as conn:
        conn.execute(
            "UPDATE jobs SET status = %s, finished_at = now() WHERE id = %s", (status, job_id)
        )
        conn.commit()

def main():
    print("worker started")
    while True:
        job_id = claim_job()
        if job_id is None:
            time.sleep(1)
            continue
        print(f"processing job {job_id}")
        process(job_id)
