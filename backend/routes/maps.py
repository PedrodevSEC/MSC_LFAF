from flask import Blueprint, current_app, jsonify

from models.map import Map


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
