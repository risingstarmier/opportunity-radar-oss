"""Collect notices from the Windows build environment and the npm production lock."""

import json
import sys
from importlib import metadata
from pathlib import Path

sections = ["Opportunity Radar | Third-party notices\nIncludes runtime and build dependencies."]


def include(title, path):
    sections.append(f"--- {title} ---\n\n{path.read_text(encoding='utf-8-sig').strip()}")


base = Path(sys.base_prefix)
include("Python and bundled libraries", base / "LICENSE.txt")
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

lock = json.loads(Path("frontend/package-lock.json").read_text(encoding="utf8"))
for name, package in lock["packages"].items():
    if name and not package.get("dev"):
        include(f"{name[13:]} {package['version']}", Path("frontend") / name / "LICENSE")

Path("dist/OpportunityRadar/THIRD-PARTY-NOTICES.txt").write_text(
    "\n\n".join(sections) + "\n", encoding="utf8"
)
