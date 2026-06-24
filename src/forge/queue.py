from .db import connect

def claim_job():
    """Grab the next pending job."""
    with connect() as conn:
        row = conn.execute(
            "SELECT id FROM jobs WHERE status = 'pending' ORDER BY created_at LIMIT 1"
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE jobs SET status = 'running', started_at = now() WHERE id = %s",
            (row["id"],),
        )
        conn.commit()
        return row["id"]
