BEGIN;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='30s';
CREATE TABLE IF NOT EXISTS public.baseline_attempts (
 id SERIAL PRIMARY KEY,
 session_id INTEGER NOT NULL REFERENCES public.sessions(id),
 attempt_key VARCHAR(100) NOT NULL UNIQUE,
 status VARCHAR(30) NOT NULL DEFAULT 'pending',
 protocol_version VARCHAR(80) NOT NULL DEFAULT 'session-fc-v1',
 created_at TIMESTAMP NOT NULL DEFAULT now(),
 started_at TIMESTAMP, completed_at TIMESTAMP, exposed_at TIMESTAMP,
 exposure_after_sample_id INTEGER,
 duration_seconds INTEGER NOT NULL, min_samples INTEGER NOT NULL,
 max_gap_seconds DOUBLE PRECISION NOT NULL, sample_count INTEGER NOT NULL DEFAULT 0,
 mean_bpm DOUBLE PRECISION, reason VARCHAR(200),
 last_received_at TIMESTAMP, last_capture_at TIMESTAMP, last_bpm DOUBLE PRECISION
);
CREATE INDEX IF NOT EXISTS ix_baseline_attempts_session_id ON public.baseline_attempts(session_id);
CREATE TABLE IF NOT EXISTS public.baseline_samples (
 attempt_id INTEGER NOT NULL REFERENCES public.baseline_attempts(id),
 heart_rate_id INTEGER NOT NULL REFERENCES public.heart_rates(id),
 received_at TIMESTAMP NOT NULL,
 PRIMARY KEY (attempt_id,heart_rate_id)
);
COMMIT;
