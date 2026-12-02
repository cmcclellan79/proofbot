CREATE TABLE IF NOT EXISTS jobs (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    mode          text NOT NULL CHECK (mode IN ('assurance', 'bulk')),
    header        text NOT NULL DEFAULT 'import Mathlib',
    statement     text NOT NULL,
    status        text NOT NULL DEFAULT 'queued'
                  CHECK (status IN ('queued', 'running', 'verified', 'draft', 'failed')),
    attempts      int  NOT NULL DEFAULT 0,
    max_attempts  int  NOT NULL,
    timeout_s     int  NOT NULL,
    best_code     text,
    last_feedback text,
    created_at    timestamptz NOT NULL DEFAULT now(),
    started_at    timestamptz,
    finished_at   timestamptz
);

-- Queue order: assurance jobs first, then oldest first.
CREATE INDEX IF NOT EXISTS jobs_queue_idx
    ON jobs (status, (mode = 'assurance') DESC, created_at);
