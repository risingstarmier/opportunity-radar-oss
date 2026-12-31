from unittest.mock import patch

import pytest

from scripts import start


def test_launcher_stops_when_build_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(start, "FRONT", tmp_path)
    (tmp_path / "node_modules").mkdir()
    with patch.object(start.shutil, "which", return_value="npm"), patch.object(
        start.subprocess, "run", side_effect=start.subprocess.CalledProcessError(1, "npm")
    ), pytest.raises(start.subprocess.CalledProcessError):
        start.prepare_frontend()
    assert not (tmp_path / "dist" / ".build-id").exists()


def test_launcher_rebuilds_on_change(tmp_path, monkeypatch):
    monkeypatch.setattr(start, "FRONT", tmp_path)
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "dist" / "assets").mkdir(parents=True)
    (tmp_path / "dist" / "index.html").touch()
    (tmp_path / "dist" / "assets" / "a.js").touch()
    (tmp_path / "src").mkdir()
    with patch.object(start.shutil, "which", return_value="npm"), patch.object(
        start.subprocess, "run"
    ) as run:
        start.prepare_frontend()
        start.prepare_frontend()
        assert run.call_count == 2
        (tmp_path / "src" / "main.tsx").write_text("changed")
        start.prepare_frontend()
        assert run.call_count == 3
        (tmp_path / "package-lock.json").write_text("changed")
        start.prepare_frontend()
        assert run.call_count == 5


def test_browser_waits_for_server(monkeypatch):
    monkeypatch.delenv("RADAR_NO_BROWSER", raising=False)
    with patch.object(start, "ready", side_effect=[False, True]) as ready, patch.object(
        start.webbrowser, "open"
    ) as browser:
        start.open_when_ready()
        assert ready.call_count == 2
        browser.assert_called_once_with(start.URL)


def test_prepare_only_builds_frontend_without_serving(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(start, "ROOT", tmp_path)
    calls = []
    monkeypatch.setattr(start, "prepare_frontend", lambda: calls.append("prepared"))
    with patch.object(start.uvicorn, "run") as run:
        start.main(["--prepare-only"])
    assert calls == ["prepared"]
    assert run.call_count == 0
