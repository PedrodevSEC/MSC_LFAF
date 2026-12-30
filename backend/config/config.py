import os

from dotenv import load_dotenv


load_dotenv()

database_url = os.getenv("DATABASE_URL")
if database_url and database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)


class Config:

    SQLALCHEMY_DATABASE_URI = database_url

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    ADAPTATION_WINDOW_SAMPLES = int(os.getenv("ADAPTATION_WINDOW_SAMPLES", "5"))
    ADAPTATION_ALLOW_INCREASE = (
        os.getenv("ADAPTATION_ALLOW_INCREASE", "true").lower() == "true"
    )

    AGENT_TRANSPORT = os.getenv("AGENT_TRANSPORT", "inline")
    REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    REDIS_STREAM_PREFIX = os.getenv("REDIS_STREAM_PREFIX", "lfaf:agents")

    BASELINE_PROTOCOL_ENABLED = os.getenv("BASELINE_PROTOCOL_ENABLED", "true").lower() == "true"
    BASELINE_DURATION_SECONDS = int(os.getenv("BASELINE_DURATION_SECONDS", "90"))
    BASELINE_MIN_SAMPLES = int(os.getenv("BASELINE_MIN_SAMPLES", "30"))
    BASELINE_MAX_GAP_SECONDS = float(os.getenv("BASELINE_MAX_GAP_SECONDS", "10"))
