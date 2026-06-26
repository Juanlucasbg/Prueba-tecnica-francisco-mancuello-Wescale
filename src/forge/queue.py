from .config import LEASE_SECONDS
from .db import connect

# A single statement claims the next job and reclaims orphaned ones, so two
# workers can never hold the same job:
#   - FOR UPDATE SKIP LOCKED makes concurrent claims disjoint (fixes the race).
#   - the `locked_until < now()` arm reclaims jobs whose worker died mid-flight.
#   - attempts is incremented on every claim, which bounds even a poison job
#     that crashes the worker before any except block runs.
_CLAIM_SQL = """
UPDATE jobs
   SET status       = 'running',
       started_at   = now(),
       locked_until = now() + make_interval(secs => %(lease)s),
       attempts     = attempts + 1
 WHERE id = (
     SELECT id FROM jobs
      WHERE status = 'pending'
         OR (status = 'running' AND locked_until < now())
      ORDER BY created_at, id
        FOR UPDATE SKIP LOCKED
      LIMIT 1
 )
RETURNING id
"""


def claim_job(lease_seconds: int = LEASE_SECONDS):
    """Grab the next pending (or lease-expired) job, atomically. Returns id or None."""
    with connect() as conn:
        row = conn.execute(_CLAIM_SQL, {"lease": lease_seconds}).fetchone()
        conn.commit()
        return row["id"] if row else None
