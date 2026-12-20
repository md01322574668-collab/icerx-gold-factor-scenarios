import csv
import io
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

def retrieve(url, source_file=None, *, timeout=30):
    cap = 25 * 1024 * 1024
    if source_file:
        with Path(source_file).open("rb") as handle:
            data = handle.read(cap + 1)
        meta = {"mode": "local snapshot, not live", "expected_source_url": url}
    else:
        request = Request(url, headers={"User-Agent": "icerx-public-research/0.2"})
        with urlopen(request, timeout=timeout) as response:
            data = response.read(cap + 1)
            meta = {"mode": "live download", "source_url": response.url,
                    "last_modified": response.headers.get("Last-Modified"),
                    "downloaded_utc": datetime.now(timezone.utc).isoformat()}
    if not data or len(data) > cap:
        raise ValueError("Source is empty or exceeds the 25 MiB input limit")
    return data, meta

def csv_rows(data, required):
    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    missing = set(required) - set(rows.fieldnames or [])
    if missing:
        raise ValueError(f"Source CSV missing expected columns: {', '.join(sorted(missing))}")
    return rows
