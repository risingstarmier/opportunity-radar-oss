from __future__ import annotations

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(os.getenv("OPPORTUNITY_RADAR_ROOT") or Path(__file__).resolve().parents[2])
load_dotenv(PROJECT_ROOT / ".env", override=False)
CONFIG_DIR = PROJECT_ROOT / "config"
SOURCE_PACKS_DIR = CONFIG_DIR / "source-packs"
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DATABASE_URL = f"sqlite:///{DATA_DIR / 'opportunity_radar.db'}"


def database_url() -> str:
    return os.getenv("OPPORTUNITY_RADAR_DATABASE_URL", DEFAULT_DATABASE_URL)


def load_categories() -> list[dict[str, str]]:
    raw = yaml.safe_load((CONFIG_DIR / "categories.yaml").read_text(encoding="utf-8")) or {}
    return [
        {"key": str(item["key"]), "label": str(item["label"])}
        for item in raw.get("categories", [])
        if item.get("key") and item.get("label")
    ]


def category_map() -> dict[str, str]:
    return {item["key"]: item["label"] for item in load_categories()}


def load_external_links() -> list[dict[str, str]]:
    raw = yaml.safe_load((CONFIG_DIR / "external-links.yaml").read_text(encoding="utf-8")) or {}
    return [dict(item) for item in raw.get("links", []) if item.get("name") and item.get("url")]
