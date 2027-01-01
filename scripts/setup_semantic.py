"""Explicitly install the pinned multilingual E5 ONNX files outside the repository."""

import argparse
import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx

from opportunity_radar.semantic import FILES, REV


def download(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    for filename, digest in FILES.items():
        target = folder / Path(filename).name
        if target.exists():
            with target.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() == digest:
                    continue
            raise ValueError(f"Existing file differs, choose an empty folder: {target}")
        url = f"https://huggingface.co/Xenova/multilingual-e5-small/resolve/{REV}/{filename}"
        with NamedTemporaryFile(dir=folder, delete=False) as tmp:
            temp = Path(tmp.name)
        try:
            sha = hashlib.sha256()
            with (
                httpx.stream("GET", url, follow_redirects=True, timeout=90) as response,
                temp.open("wb") as f,
            ):
                response.raise_for_status()
                for block in response.iter_bytes(131072):
                    sha.update(block)
                    f.write(block)
            if sha.hexdigest() != digest:
                raise ValueError("Unexpected model file digest")
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
    print(f"OPPORTUNITY_RADAR_SEMANTIC_DIR={folder.resolve()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    download(parser.parse_args().folder)
