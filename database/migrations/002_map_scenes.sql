BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

CREATE TABLE IF NOT EXISTS public.map_scenes (
    id SERIAL PRIMARY KEY,
    map_id INTEGER NOT NULL REFERENCES public.maps(id),
    scene_key VARCHAR(100) NOT NULL,
    unity_scene_name VARCHAR(150) NOT NULL,
    stage_order INTEGER NOT NULL,
    phase VARCHAR(50) NOT NULL,
    CONSTRAINT uq_map_scene_key UNIQUE (map_id, scene_key),
    CONSTRAINT uq_map_scene_order UNIQUE (map_id, stage_order),
    CONSTRAINT uq_map_scene_name UNIQUE (map_id, unity_scene_name),
    CONSTRAINT ck_map_scene_order CHECK (stage_order > 0)
);

INSERT INTO public.map_scenes (map_id, scene_key, unity_scene_name, stage_order, phase)
SELECT id, 'basement_intro', 'Sala TV - Porao Adaptativo', 1, 'preparation'
FROM public.maps WHERE map_key = 'spider_basement_01'
ON CONFLICT DO NOTHING;

INSERT INTO public.map_scenes (map_id, scene_key, unity_scene_name, stage_order, phase)
SELECT id, 'basement', 'Porao Adaptativo', 2, 'exposure'
FROM public.maps WHERE map_key = 'spider_basement_01'
ON CONFLICT DO NOTHING;

ALTER TABLE public.game_events ADD COLUMN IF NOT EXISTS scene_id INTEGER;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.game_events'::regclass
          AND conname = 'fk_game_events_scene_id'
    ) THEN
        ALTER TABLE public.game_events ADD CONSTRAINT fk_game_events_scene_id
            FOREIGN KEY (scene_id) REFERENCES public.map_scenes(id);
    END IF;
    IF (SELECT count(*) FROM public.map_scenes AS s
        JOIN public.maps AS m ON m.id=s.map_id
        WHERE m.map_key='spider_basement_01') <> 2 THEN
        RAISE EXCEPTION 'Expected two basement scenes';
    END IF;
END $$;
COMMIT;

SELECT m.map_key, s.scene_key, s.unity_scene_name, s.stage_order, s.phase
FROM public.map_scenes AS s JOIN public.maps AS m ON m.id=s.map_id
WHERE m.map_key='spider_basement_01' ORDER BY s.stage_order;
