import unittest

from config.map_profiles import BASEMENT, NIGHT_ROOM, catalog_version, load_map_profiles, resolve_map_command


class MapCatalogTests(unittest.TestCase):
    def test_all_integrated_maps_have_ready_commands(self):
        profiles = load_map_profiles()
        maps = {
            "spider_puzzles_01": (3, 5),
            "spider_room_01": (3, 5),
            "spider_greenhouse_01": (1, 3),
            "spider_maze_01": (3, 6),
            BASEMENT: (2, 4),
        }
        fields = {"count", "scale_multiplier", "minimum_player_distance_m", "movement_speed_mps"}
        for map_id, (lower_count, higher_count) in maps.items():
            profile = profiles[map_id]
            for action, expected_level, count in (
                ("reduce_intensity", 0, lower_count), ("increase_intensity", 2, higher_count),
            ):
                with self.subTest(map_id=map_id, action=action):
                    level, command = resolve_map_command(profile, action)
                    self.assertEqual(level, expected_level)
                    self.assertEqual(command["command"], "set_spider_parameters")
                    self.assertEqual(set(command["parameters"]), fields)
                    self.assertEqual(command["parameters"]["count"], count)
                    self.assertEqual(command["transition_seconds"], 2)
            self.assertIsNone(resolve_map_command(profile, "reduce_intensity", 0))
            self.assertIsNone(resolve_map_command(profile, "increase_intensity", 2))
            self.assertIsNone(resolve_map_command(profile, "maintain"))
        self.assertEqual(resolve_map_command(profiles[NIGHT_ROOM], "reduce_intensity"),
                         (0, {"command": "reduce_intensity"}))
        self.assertIsNone(resolve_map_command(profiles[NIGHT_ROOM], "increase_intensity"))

    def test_basement_only_changes_count_even_with_a_legacy_applied_command(self):
        basement = load_map_profiles()[BASEMENT]
        for level, count in enumerate((2, 3, 4)):
            self.assertEqual(basement["levels"][level], {
                "count": count, "scale_multiplier": 1,
                "minimum_player_distance_m": 1, "movement_speed_mps": .08,
            })
        previous_parameters = {
            "count": 2, "scale_multiplier": .85,
            "minimum_player_distance_m": 1.3, "movement_speed_mps": .06,
        }
        _, result = resolve_map_command(
            basement, "increase_intensity", 0, current_parameters=previous_parameters
        )
        self.assertEqual(result["parameters"], {**previous_parameters, "count": 3})
        self.assertEqual(catalog_version(basement), catalog_version(load_map_profiles()[BASEMENT]))
        changed = {**basement, "initial_level": 0}
        self.assertNotEqual(catalog_version(basement), catalog_version(changed))
