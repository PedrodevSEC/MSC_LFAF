BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

CREATE TABLE IF NOT EXISTS public.maps (
    id SERIAL PRIMARY KEY,
    map_key VARCHAR(150) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    session_number INTEGER UNIQUE,
    CONSTRAINT ck_maps_session_number CHECK (session_number BETWEEN 1 AND 4)
);

INSERT INTO public.maps (map_key, name, session_number) VALUES
    ('spider_puzzles_01', 'Bancada de Puzzles', 1),
    ('spider_maze_01', 'Labirinto', 2),
    ('spider_night_room_01', 'Quarto à Noite', 3),
    ('spider_basement_01', 'Porão', 4)
ON CONFLICT (map_key) DO NOTHING;

-- Cadastros históricos ficam sem número no protocolo novo.
INSERT INTO public.maps (map_key, name)
SELECT DISTINCT map_name, map_name FROM public.sessions
ON CONFLICT (map_key) DO NOTHING;

ALTER TABLE public.sessions ADD COLUMN IF NOT EXISTS map_id INTEGER;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.sessions'::regclass
          AND conname = 'fk_sessions_map_id'
    ) THEN
        ALTER TABLE public.sessions ADD CONSTRAINT fk_sessions_map_id
            FOREIGN KEY (map_id) REFERENCES public.maps(id);
    END IF;
END $$;

UPDATE public.sessions AS s
SET map_id = m.id
FROM public.maps AS m
WHERE s.map_id IS NULL AND s.map_name = m.map_key;

CREATE INDEX IF NOT EXISTS ix_sessions_map_id ON public.sessions(map_id);

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM public.sessions AS s
        LEFT JOIN public.maps AS m ON m.id = s.map_id
        WHERE m.id IS NULL OR m.map_key <> s.map_name
    ) THEN
        RAISE EXCEPTION 'Session map links need review';
    END IF;
END $$;
COMMIT;

SELECT session_number, map_key, name FROM public.maps
WHERE session_number IS NOT NULL ORDER BY session_number;
SELECT count(*) AS total_sessions,
       count(map_id) AS linked_sessions
FROM public.sessions;
