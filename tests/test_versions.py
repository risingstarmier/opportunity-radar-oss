import json
import tomllib
from pathlib import Path

from opportunity_radar import __version__
from opportunity_radar.api.main import app


def test_release_versions_agree():
    project = tomllib.loads(Path("pyproject.toml").read_text())
    package = json.loads(Path("frontend/package.json").read_text())
    lock = json.loads(Path("frontend/package-lock.json").read_text())
    assert project["project"]["version"] == app.version == __version__
    assert package["version"] == lock["version"] == lock["packages"][""]["version"] == __version__
