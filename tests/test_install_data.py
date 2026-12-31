from unittest.mock import Mock

import pytest

from opportunity_radar import maintenance


def test_verified_backup_keeps_customizations(tmp_path):
    for name in ("data", "source-packs"):
        (tmp_path / name).mkdir()
    (tmp_path / "opportunity-radar.cmd").write_text("legacy")
    (tmp_path / "data" / "sample.db").write_bytes(b"synthetic")
    (tmp_path / "source-packs" / "custom.yaml").write_text("sources: []")
    maintenance.backup(tmp_path)
    maintenance.backup(tmp_path)
    saves = list((tmp_path / "upgrade-backups").iterdir())
    assert len(saves) == 2
    for save in saves:
        assert (save / "data" / "sample.db").read_bytes() == b"synthetic"
        assert (save / "source-packs" / "custom.yaml").is_file()
        assert not (save / "opportunity-radar.cmd").exists()


def test_copy_verification_failure_is_not_published(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    db = tmp_path / "data" / "sample.db"
    db.write_bytes(b"original")
    monkeypatch.setattr(maintenance, "digest", Mock(side_effect=[b"good", b"bad"]))
    with pytest.raises(OSError):
        maintenance.backup(tmp_path)
    assert not list((tmp_path / "upgrade-backups").iterdir())
    assert db.read_bytes() == b"original"


def test_redirected_user_folder_is_rejected(tmp_path):
    out = tmp_path / "outside"
    out.mkdir()
    try:
        (tmp_path / "data").symlink_to(out, target_is_directory=True)
    except OSError:
        pytest.skip("No permission to create a symlink")
    with pytest.raises(ValueError):
        maintenance.owned_folders(tmp_path, include_backups=True)
