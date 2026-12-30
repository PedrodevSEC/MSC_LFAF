import hashlib
import json
import math
import os


MAPA_ARAC_TAREFAS = "mapa_arac_tarefas"
NIGHT_ROOM = "spider_night_room_01"
BASEMENT = "spider_basement_01"


def spider_parameters(count, scale, distance, speed):
    return {
        "count": count,
        "scale_multiplier": scale,
        "minimum_player_distance_m": distance,
        "movement_speed_mps": speed,
    }


def spider_profile(initial_level, *levels):
    return {
        "command": "set_spider_parameters",
        "initial_level": initial_level,
        "levels": levels,
    }


def basement_profile():
    profile = spider_profile(1, *(spider_parameters(count, 1, 1, .08) for count in (2, 3, 4)))
    profile["adjustable_parameter"] = "count"
    return profile


def catalog_version(profile):
    """Fingerprint também cobre perfis configurados pelo ambiente."""
    if profile is None:
        return None
    snapshot = json.dumps(profile, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(snapshot.encode("utf-8")).hexdigest()


def load_map_profiles():
    # Cada perfil começa na configuração da cena. Os demais níveis são
    # valores de ensaio e ficam dentro dos limites do executor correspondente.
    profiles = {
        # Na bancada, as rotas controlam a proximidade. O catálogo só muda
        # a quantidade e mantém os demais parâmetros da cena inicial.
        "spider_puzzles_01": spider_profile(
            1, *(spider_parameters(count, 1, 0, .075) for count in (3, 4, 5))
        ),
        "spider_room_01": spider_profile(
            1, spider_parameters(3, .85, .6, .08),
            spider_parameters(5, 1, 0, .10),
            spider_parameters(5, 1.2, 0, .12),
        ),
        "spider_greenhouse_01": spider_profile(
            1, spider_parameters(1, .85, 1.5, .06),
            spider_parameters(2, 1, 1.2, .08),
            spider_parameters(3, 1.15, 1, .10),
        ),
        "spider_maze_01": spider_profile(
            1, spider_parameters(3, .85, 1.5, .06),
            spider_parameters(5, 1, 1.2, .08),
            spider_parameters(6, 1.15, 1, .10),
        ),
        BASEMENT: basement_profile(),
        NIGHT_ROOM: {"actions": {"reduce_intensity": "reduce_intensity"}},
    }

    raw = os.getenv("ARAC_TAREFAS_LEVELS")
    if raw is None:
        return profiles

    levels = json.loads(raw)
    initial_level = int(os.getenv("ARAC_TAREFAS_INITIAL_LEVEL", "0"))
    required = {"count", "scale_multiplier", "minimum_player_distance_m"}
    if not isinstance(levels, list) or not 0 <= initial_level < len(levels):
        raise ValueError("ARAC_TAREFAS_LEVELS must contain the initial level")

    normalized = []
    for level in levels:
        if not isinstance(level, dict) or level.keys() not in (
            required, required | {"movement_speed_mps"}
        ):
            raise ValueError("Each spider level must define count, scale and minimum distance")
        if type(level["count"]) is not int or level["count"] < 0:
            raise ValueError("Spider count must be a nonnegative integer")
        for field in ("scale_multiplier", "minimum_player_distance_m"):
            value = level[field]
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{field} must be a positive finite number")
        speed = level.get("movement_speed_mps", .08)
        if type(speed) not in (int, float) or not math.isfinite(speed) or speed < 0:
            raise ValueError("movement_speed_mps must be a nonnegative finite number")
        normalized.append({**level, "movement_speed_mps": speed})

    profiles[MAPA_ARAC_TAREFAS] = spider_profile(initial_level, *normalized)
    return profiles


def resolve_map_command(profile, action, current_level=None, *, current_parameters=None):
    """Resolve a intenção do agente no comando executável do mapa."""
    if not profile or action not in ("increase_intensity", "reduce_intensity"):
        return None
    if "actions" in profile:
        command = profile["actions"].get(action)
        return (0, {"command": command}) if command else None

    level = profile["initial_level"] if current_level is None else current_level
    step = 1 if action == "increase_intensity" else -1
    candidate = level + step
    if not 0 <= candidate < len(profile["levels"]):
        return None
    parameters = profile["levels"][candidate].copy()
    adjustable = profile.get("adjustable_parameter")
    if adjustable and current_parameters:
        # Uma sessão iniciada com o catálogo anterior pode já ter outros
        # valores em vigor. A troca de quantidade preserva esses valores.
        for field in parameters.keys() & current_parameters.keys():
            if field != adjustable:
                parameters[field] = current_parameters[field]
    return candidate, {
        "command": profile["command"],
        "parameters": parameters,
        "transition_seconds": 2,
    }
