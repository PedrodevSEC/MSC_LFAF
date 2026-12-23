from flask import Blueprint, current_app, jsonify

from models.map import Map
from models.map_scene import MapScene


maps_bp = Blueprint("maps", __name__, url_prefix="/maps")


@maps_bp.get("")
def list_maps():
    """Lista os quatro mapas do protocolo, sem dados de participantes."""
    maps = Map.protocol()
    return jsonify({"maps": [
        {
            "id": item.id,
            "section": item.session_number,
            "map_id": item.map_key,
            "name": item.name,
            "adaptation_available": item.map_key in current_app.config["MAP_PROFILES"],
        }
        for item in maps
    ]})


@maps_bp.get("/<map_key>/scenes")
def list_scenes(map_key):
    map_record = Map.query.filter_by(map_key=map_key).first()
    if map_record is None:
        return jsonify({"error": "Map not found"}), 404
    scenes = MapScene.query.filter_by(map_id=map_record.id).order_by(MapScene.stage_order).all()
    return jsonify({"map_id": map_key, "scenes": [scene.to_dict() for scene in scenes]})
