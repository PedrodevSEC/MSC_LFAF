BEGIN;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='30s';
CREATE TABLE IF NOT EXISTS public.session_closures (
 session_id INTEGER PRIMARY KEY REFERENCES public.sessions(id),
 requested_at TIMESTAMP NOT NULL DEFAULT now(),
 app_ready BOOLEAN NOT NULL DEFAULT FALSE,
 unity_ready BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE IF NOT EXISTS public.measurement_batches (
 session_id INTEGER NOT NULL REFERENCES public.sessions(id),
 batch_id VARCHAR(100) NOT NULL,
 payload JSON NOT NULL,
 received INTEGER NOT NULL,
 PRIMARY KEY (session_id,batch_id)
);
COMMIT;
