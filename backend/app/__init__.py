from flask import Flask
from dotenv import load_dotenv
from flasgger import Swagger

from config.config import Config
from config.map_profiles import load_map_profiles
from app.extensions import db


load_dotenv()


def create_app():

    app = Flask(__name__)

    app.config.from_object(Config)
    if app.config["AGENT_TRANSPORT"] not in ("inline", "redis"):
        raise ValueError("AGENT_TRANSPORT must be inline or redis")
    app.config["MAP_PROFILES"] = load_map_profiles()
    if app.config["ADAPTATION_WINDOW_SAMPLES"] < 1:
        raise ValueError("ADAPTATION_WINDOW_SAMPLES must be positive")
    app.config["SWAGGER"] = {
        "title": "LFAF API",
        "uiversion": 3,
        "openapi": "3.0.3",
        "specs": [
            {
                "endpoint": "apispec_1",
                "route": "/apispec_1.json",
                "rule_filter": lambda rule: True,
                "model_filter": lambda tag: True,
            }
        ],
    }

    Swagger(
        app,
        config={"specs_route": "/dev", "headers": []},
        template={
            "swagger": "2.0",
            "info": {
                "title": "LFAF API",
                "description": "API do projeto LFAF com documentação interativa.",
                "version": "1.0.0",
            },
            "schemes": ["http", "https"],
            "tags": [
                {"name": "Health", "description": "Health checks da aplicação."},
                {"name": "Sessions", "description": "Operações de sessões do usuário."},
                {"name": "Heart Rates", "description": "Recebimento e processamento de batimentos."},
            ],
        },
    )

    db.init_app(app)

    from models.baseline_attempt import BaselineAttempt, BaselineSample
    from models.session_closure import SessionClosure, MeasurementBatch
    from models.map import Map
    from models.map_scene import MapScene
    from models.user import User
    from models.phobia import Phobia
    from models.session import Session
    from models.heart_rate import HeartRate
    from models.game_event import GameEvent
    from models.adaptation_cycle import AdaptationCycle
    from models.agent_event import AgentEvent
    from models.adaptation_decision import AdaptationDecision

    with app.app_context():
        db.create_all()
        Map.seed_empty_catalog()
        MapScene.seed_basement()
        if app.config["BASELINE_PROTOCOL_ENABLED"]:
            from services.baseline_service import seed
            for active in Session.query.filter_by(ended_at=None).with_for_update().all():
                if active.map_name in ("spider_puzzles_01","spider_maze_01","spider_night_room_01","spider_basement_01"):
                    seed(active.id)
            db.session.commit()

    from routes.baseline import baseline_bp
    from routes.closures import closures_bp
    from routes.participants import participants_bp
    from routes.health import health_bp
    from routes.sessions import sessions_bp
    from routes.heart_rates import heart_rates_bp
    from routes.game_events import game_events_bp
    from routes.maps import maps_bp
    from routes.lobby import lobby_bp
    
    app.register_blueprint(baseline_bp)
    app.register_blueprint(closures_bp)
    app.register_blueprint(participants_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(sessions_bp)
    app.register_blueprint(heart_rates_bp)
    app.register_blueprint(game_events_bp)
    app.register_blueprint(maps_bp)
    app.register_blueprint(lobby_bp)

    from services.session_recovery import recovery_command
    app.cli.add_command(recovery_command)

    return app