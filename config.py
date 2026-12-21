"""Configuration locale : aucune clé n'est affichée ou modifiée."""

import os
from pathlib import Path

from dotenv import load_dotenv


def get_api_key() -> str:
    """Charger le .env du projet, sans écraser les variables du processus."""
    load_dotenv(Path(__file__).resolve().parent / ".env", override=False)
    return os.getenv("YOUTUBE_API_KEY", "").strip()
