import json
import tomllib
from pathlib import Path

from opportunity_radar import __version__
from opportunity_radar.api.main import app


def test_release_versions_agree():
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    package = json.loads(Path("frontend/package.json").read_text(encoding="utf-8"))
    lock = json.loads(Path("frontend/package-lock.json").read_text(encoding="utf-8"))
    assert project["project"]["version"] == app.version == __version__
    assert package["version"] == lock["version"] == lock["packages"][""]["version"] == __version__
    assert (
        tomllib.loads(Path("src-tauri/Cargo.toml").read_text())["package"]["version"] == __version__
    )
    assert (
        json.loads(Path("src-tauri/tauri.conf.json").read_text(encoding="utf8"))["version"]
        == __version__
    )
    nsi = Path("scripts/windows/setup.nsi").read_text(encoding="utf8")
    assert f"OpportunityRadar-{__version__}-x64.exe" in nsi
    assert f'"DisplayVersion" "{__version__}"' in nsi
    assert '!define PROFILE "OpportunityRadarBeta"\n !define LINK "${TITLE}"' in nsi
    cargo_lock = tomllib.loads(Path("src-tauri/Cargo.lock").read_text(encoding="utf8"))["package"]
    assert any(p["name"] == "opportunity-radar" and p["version"] == __version__ for p in cargo_lock)
