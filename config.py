# config.py
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# Load variables from the .env file (if exists)
env_path = BASE_DIR / ".env"
load_dotenv(env_path)

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{BASE_DIR / 'data.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
