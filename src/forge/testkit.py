import json
from pathlib import Path
from .db import connect

SEED = Path(__file__).resolve().parents[2] / "seed"

def reset_db():
    with connect() as conn:
        conn.execute("TRUNCATE items, jobs, priors RESTART IDENTITY CASCADE")
        conn.commit()

def load_briefs():
    briefs = json.loads((SEED / "briefs.json").read_text())
    with connect() as conn:
        for b in briefs:
            conn.execute(
                "INSERT INTO briefs (id, prompt, niche) VALUES (%s, %s, %s) ON CONFLICT (id) DO NOTHING",
                (b["id"], b["prompt"], b["niche"]),
            )
        conn.commit()

def enqueue_all():
    with connect() as conn:
        conn.execute("INSERT INTO jobs (brief_id) SELECT id FROM briefs")
        conn.commit()

def job_status(job_id):
    with connect() as conn:
        row = conn.execute("SELECT status FROM jobs WHERE id = %s", (job_id,)).fetchone()
        return row["status"] if row else None

def job_row(job_id):
    with connect() as conn:
        return conn.execute("SELECT * FROM jobs WHERE id = %s", (job_id,)).fetchone()

def expire_lease(job_id):
    """Force a claimed job's lease into the past so the next claim reclaims it."""
    with connect() as conn:
        conn.execute(
            "UPDATE jobs SET locked_until = now() - interval '1 hour' WHERE id = %s",
            (job_id,),
        )
        conn.commit()

def item_count():
    with connect() as conn:
        return conn.execute("SELECT count(*) AS n FROM items").fetchone()["n"]
