-- Forward-only and idempotent: migrate.py re-runs every *.sql on each invocation,
-- so every statement here must tolerate being applied more than once.

-- jobs: bounded retry, lease-based recovery of jobs orphaned by a crashed worker,
-- and the last error so a dead-lettered job is debuggable without reading logs.
ALTER TABLE jobs  ADD COLUMN IF NOT EXISTS attempts     INT NOT NULL DEFAULT 0;
ALTER TABLE jobs  ADD COLUMN IF NOT EXISTS locked_until TIMESTAMPTZ;
ALTER TABLE jobs  ADD COLUMN IF NOT EXISTS last_error   TEXT;
-- status (TEXT) gains the terminal value 'failed'; no DDL needed.

-- items: cost attribution, the real QA outcome (decoupled from the model's self-grade
-- in `score`), and the lifecycle that backs the human approval gate:
--   'new' -> 'rejected'                       (QA failed)
--          \-> 'ready' -> 'approved' -> 'published'   (QA passed, then human-gated)
ALTER TABLE items ADD COLUMN IF NOT EXISTS model     TEXT;
ALTER TABLE items ADD COLUMN IF NOT EXISTS cost_usd  REAL;
ALTER TABLE items ADD COLUMN IF NOT EXISTS qa_passed BOOLEAN;

-- priors: evidence counter so a niche is not promoted to the cheap model on a lucky
-- sample. `weight` is reused as a bounded EWMA of the QA pass rate, in [0, 1].
ALTER TABLE priors ADD COLUMN IF NOT EXISTS trials BIGINT NOT NULL DEFAULT 0;

-- Hot-path indexes. Immaterial at ~1k items/day, but correct and free.
CREATE INDEX IF NOT EXISTS idx_jobs_claimable ON jobs (created_at) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_jobs_lease     ON jobs (locked_until) WHERE status = 'running';
CREATE INDEX IF NOT EXISTS idx_items_status   ON items (status);
CREATE INDEX IF NOT EXISTS idx_items_created  ON items (created_at);
