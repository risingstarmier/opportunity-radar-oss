"""Generate SHA256SUMS.txt and verify release artifacts before publishing to GitHub."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", nargs="+", type=Path, help="Built release files (.exe, .dmg, .json)")
    parser.add_argument("-o", "--output", type=Path, default=Path("dist/SHA256SUMS.txt"))
    parser.add_argument("--manifest", type=Path, help="Optional release-manifest.json to cross-check")
    args = parser.parse_args(argv)

    lines = []
    by_name: dict[str, str] = {}
    for artifact in args.artifacts:
        if not artifact.is_file():
            sys.exit(f"Missing artifact: {artifact}")
        digest = sha256_file(artifact)
        by_name[artifact.name] = digest.lower()
        lines.append(f"{digest}  {artifact.name}")

    if args.manifest and args.manifest.is_file():
        data = json.loads(args.manifest.read_text(encoding="utf-8"))
        for pkey, entry in (data.get("assets") or {}).items():
            fname = entry.get("filename")
            expected = str(entry.get("sha256") or "").lower()
            if fname in by_name and by_name[fname] != expected:
                sys.exit(f"SHA-256 mismatch between manifest ({pkey}) and file {fname}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {args.output} ({len(lines)} artifacts verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
