"""Build reproducible UV-backed MCPB and output registry descriptor with its digest."""

from __future__ import annotations

import argparse
import hashlib
import json
import tomllib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]
REPO = "https://github.com/md01322574668-collab/icerx-gold-factor-scenarios"
SOURCES = {".py", ".md", ".html", ".mjs", ".css", ".json"}


def build(out: Path) -> tuple[Path, dict]:
    out.mkdir(parents=True, exist_ok=True)
    archive = out / f"goldmind-{VERSION}.mcpb"
    files = {
        "manifest.json": ROOT / "deploy/mcpb/manifest.json",
        "pyproject.toml": ROOT / "pyproject.toml",
        "uv.lock": ROOT / "uv.lock",
        "README.md": ROOT / "README.md",
        "LICENSE": ROOT / "LICENSE",
    }
    for path in (ROOT / "src").rglob("*"):
        if (
            path.is_file()
            and path.suffix in SOURCES
            and not any(part.endswith(("__pycache__", ".egg-info")) for part in path.parts)
        ):
            files[path.relative_to(ROOT).as_posix()] = path
    with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=9) as zf:
        for name, path in sorted(files.items()):
            info = ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes(), compresslevel=9)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    descriptor = {
        "$schema": "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
        "name": "io.github.md01322574668-collab/goldmind",
        "title": "GoldMind",
        "description": "Local hypothetical gold scenarios, evidence briefs and edition comparison.",
        "repository": {"url": REPO, "source": "github"},
        "version": VERSION,
        "websiteUrl": REPO,
        "packages": [
            {
                "registryType": "mcpb",
                "identifier": f"{REPO}/releases/download/v{VERSION}/{archive.name}",
                "fileSha256": digest,
                "transport": {"type": "stdio"},
            }
        ],
    }
    return archive, descriptor


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    archive, descriptor = build(args.out)
    (args.out / "server.json").write_text(json.dumps(descriptor, indent=2) + "\n", "utf-8")
    print(f"{archive}: {descriptor['packages'][0]['fileSha256']}")


if __name__ == "__main__":
    main()
