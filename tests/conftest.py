from __future__ import annotations

import os
import tempfile
from pathlib import Path

_DB = Path(tempfile.mkdtemp(prefix="opportunity_radar_pytest_")) / "test.db"
os.environ["OPPORTUNITY_RADAR_DATABASE_URL"] = f"sqlite:///{_DB}"
