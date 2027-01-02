"""Collect third-party notices from the active Python build environment and npm production lock."""

from __future__ import annotations

import argparse
import json
import sys
from importlib import metadata
from pathlib import Path


def collect_notices(output_path: Path) -> Path:
    sections = [
        "Opportunity Radar | Third-party notices\nIncludes runtime and build dependencies."
    ]

    def include(title: str, path: Path) -> None:
        if path.is_file():
            sections.append(f"--- {title} ---\n\n{path.read_text(encoding='utf-8-sig').strip()}")

    base = Path(sys.base_prefix)
    for py_lic in (base / "LICENSE.txt", base / "LICENSE", base / "share" / "doc" / "python3" / "copyright"):
        if py_lic.is_file():
            include("Python and bundled libraries", py_lic)
            break
    if (base / "tcl").is_dir():
        for path in sorted((base / "tcl").glob("*/license.terms")):
            include(path.parent.name, path)

    for dist in sorted(metadata.distributions(), key=lambda d: d.name.lower()):
        if dist.name == "opportunity-radar":
            continue
        for file in dist.files or ():
            if ".dist-info/" in str(file) and file.name.lower().startswith(
                ("license", "licence", "copying", "notice", "authors")
            ):
                include(f"{dist.name} {dist.version} / {file.name}", Path(dist.locate_file(file)))

    lock_path = Path("frontend/package-lock.json")
    if lock_path.is_file():
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        for name, package in lock.get("packages", {}).items():
            if name and not package.get("dev"):
                for lic_name in ("LICENSE", "LICENSE.md", "LICENSE.txt"):
                    cand = Path("frontend") / name / lic_name
                    if cand.is_file():
                        include(f"{name[13:]} {package.get('version', '')}", cand)
                        break

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    return output_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o",
        "--output",
        default="dist/OpportunityRadar/THIRD-PARTY-NOTICES.txt",
        help="Destination path for THIRD-PARTY-NOTICES.txt",
    )
    args = parser.parse_args(argv)
    collect_notices(Path(args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
