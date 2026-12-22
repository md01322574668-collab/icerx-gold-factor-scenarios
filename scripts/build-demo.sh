#!/usr/bin/env sh
# Rebuild the private-data-free GitHub Pages artifact from the local frontend.
set -eu
cd "$(dirname "$0")/.."
(cd web && npm ci && VITE_STATIC_DEMO=true npm run build)
python - <<'PY'
from pathlib import Path
import shutil
root=Path("web/dist")
target=Path("docs/demo")
target.mkdir(parents=True,exist_ok=True)
for f in target.glob("assets/index-*"):
    if f.is_file() and f.suffix in {".js",".css"}:
        f.unlink()
shutil.copytree(root,target,dirs_exist_ok=True)
PY
