from __future__ import annotations

import os
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv

from .runtime import prepare_packs

PROJECT_ROOT = Path(os.getenv("OPPORTUNITY_RADAR_ROOT") or Path(__file__).resolve().parents[2])
CONFIG_DIR = PROJECT_ROOT / "config"
DESKTOP_HOME = os.environ.get("OPPORTUNITY_RADAR_DESKTOP_HOME")
DESKTOP_DPAPI = bool(DESKTOP_HOME and sys.platform == "win32")
DESKTOP_PROTECTED = bool(DESKTOP_HOME and sys.platform in {"win32", "darwin"})
if DESKTOP_HOME:
    profile = Path(DESKTOP_HOME)
    if not profile.is_absolute():
        raise RuntimeError("桌面数据路径必须是绝对路径。")
    SOURCE_PACKS_DIR = prepare_packs(PROJECT_ROOT, profile)
    DATA_DIR = profile / "data"
else:
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    SOURCE_PACKS_DIR = CONFIG_DIR / "source-packs"
    DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DATABASE_URL = f"sqlite:///{DATA_DIR / 'opportunity_radar.db'}"


def database_url() -> str:
    if DESKTOP_HOME:
        return DEFAULT_DATABASE_URL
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
