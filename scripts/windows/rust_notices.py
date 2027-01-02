"""Collect local crate notices for a locked Windows build, without downloading sources."""

import argparse
import os
import sys
import tomllib
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Output notices file path")
    parser.add_argument(
        "--lockfile",
        type=Path,
        default=Path("src-tauri/Cargo.lock"),
        help="Path to src-tauri/Cargo.lock",
    )
    parser.add_argument(
        "--cargo-home",
        type=Path,
        default=Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo")),
        help="Cargo home directory containing registry/src",
    )
    args = parser.parse_args(argv)

    registry = args.cargo_home / "registry/src"
    entries = []
    for crate in tomllib.loads(args.lockfile.read_text("utf8"))["package"]:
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
        sys.exit(f"Missing local Cargo sources in {registry}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n\n".join(entries) + "\n", "utf8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
