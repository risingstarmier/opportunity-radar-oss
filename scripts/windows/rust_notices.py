"""Collect local crate notices for a locked Windows build, without downloading sources."""

import os
import sys
import tomllib
from pathlib import Path

registry = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo")) / "registry/src"
entries = []
for crate in tomllib.loads(Path("src-tauri/Cargo.lock").read_text("utf8"))["package"]:
    full = f"{crate['name']}-{crate['version']}"
    folder = next(registry.glob("*/" + full), None)
    if not folder:
        continue  # The portable lock includes crates for other operating systems.
    info = tomllib.loads((folder / "Cargo.toml").read_text("utf8"))["package"]
    entries.append(f"{full}  {info.get('license', '')}  https://crates.io/crates/{crate['name']}")
    for path in sorted(folder.iterdir()):
        if path.is_file() and path.name.upper().startswith(
            ("LICENSE", "LICENCE", "COPYING", "NOTICE")
        ):
            entries.append(path.read_text("utf8", errors="replace"))
if not any(item.startswith("tauri-2.") for item in entries):
    sys.exit("Missing local Cargo sources")
Path(sys.argv[1]).write_text("\n\n".join(entries), "utf8")
