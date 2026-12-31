"""Generate explicit removal instructions from a clean, trusted onedir build."""

from pathlib import Path

root = Path("dist/OpportunityRadar")
paths = sorted(root.rglob("*"), key=lambda p: (-len(p.parts), str(p)))
assert (root / "OpportunityRadar.exe").is_file()
assert (root / "_internal/frontend/dist/index.html").is_file()
with Path("build/runtime-files.nsh").open("w", encoding="utf-8-sig") as out:
    print("!macro RemoveRuntime Subdir", file=out)
    for p in paths:
        name = str(p.relative_to(root)).replace("/", "\\")
        if "$" in name or p.is_symlink() or p.suffix in {".db", ".log", ".env"}:
            raise ValueError(p)
        print(
            ("RMDir" if p.is_dir() else "Delete") + ' "$INSTDIR\\$' + "{Subdir}\\" + name + '"',
            file=out,
        )
    print('RMDir "$INSTDIR\\$' + '{Subdir}"', file=out)
    print("!macroend", file=out)
