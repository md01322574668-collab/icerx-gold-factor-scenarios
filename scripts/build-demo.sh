#!/usr/bin/env sh
# Build the complete static Pages directory; old hashed bundles are removed.
set -eu
cd "$(dirname "$0")/.."
(cd web && npm ci --no-audit --no-fund && VITE_STATIC_DEMO=true npm run build)
python - <<'PY'
from pathlib import Path
import shutil
import tempfile

source = Path("web/dist")
target = Path("docs/demo")
if not (source / "index.html").is_file():
    raise SystemExit("Demo build did not produce index.html")
with tempfile.TemporaryDirectory(dir=target.parent, prefix=".demo-build-") as tmp:
    stage = Path(tmp) / "demo"
    shutil.copytree(source, stage)
    if target.exists():
        shutil.rmtree(target)
    stage.rename(target)
PY
