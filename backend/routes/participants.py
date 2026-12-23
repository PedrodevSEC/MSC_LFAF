from flask import Blueprint, jsonify, request
from app.extensions import db
from models.phobia import Phobia
from models.user import User

participants_bp = Blueprint("participants", __name__)


@participants_bp.post("/participants")
def register():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("name"), str) or not 1 <= len(data["name"].strip()) <= 150:
        return jsonify({"error": "Provide participant name"}), 400
    if type(data.get("age")) is not int or not 1 <= data["age"] <= 120:
        return jsonify({"error": "Provide age from 1 to 120"}), 400
    name = data["name"].strip()
    if User.query.filter_by(name=name).first():
        return jsonify({"error": "Name already registered; use the existing participant"}), 409
    phobia = Phobia.query.filter_by(name="Aracnofobia").first()
    if phobia is None:
        phobia = Phobia(name="Aracnofobia")
        db.session.add(phobia)
    user = User(name=name, age=data["age"], phobia=phobia)
    db.session.add(user)
    db.session.commit()
    return jsonify({"user_id": user.id, "user_name": user.name}), 201
