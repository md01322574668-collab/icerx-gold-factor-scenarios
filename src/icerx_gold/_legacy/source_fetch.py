import csv
import io
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen


def _verify_https_origin(url, allowed_hosts):
    destination = urlsplit(url)
    if (
        destination.scheme != "https"
        or destination.hostname not in allowed_hosts
        or destination.port not in (None, 443)
        or destination.username
        or destination.password
    ):
        raise ValueError("Source URL is outside the selected official HTTPS origins.")


class RestrictedRedirect(HTTPRedirectHandler):
    def __init__(self, allowed_hosts):
        self.allowed_hosts = allowed_hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _verify_https_origin(newurl, self.allowed_hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def retrieve(url, source_file=None, *, timeout=30, allowed_hosts=None):
    cap = 25 * 1024 * 1024
    if source_file:
        with Path(source_file).open("rb") as handle:
            data = handle.read(cap + 1)
        meta = {"mode": "local snapshot, not live", "expected_source_url": url}
    else:
        request = Request(url, headers={"User-Agent": "icerx-public-research/2.0"})
        if allowed_hosts:
            _verify_https_origin(url, allowed_hosts)
            response_context = build_opener(RestrictedRedirect(allowed_hosts)).open(request, timeout=timeout)
        else:
            response_context = urlopen(request, timeout=timeout)
        with response_context as response:
            data = response.read(cap + 1)
            meta = {
                "mode": "live download",
                "source_url": response.url,
                "last_modified": response.headers.get("Last-Modified"),
                "downloaded_utc": datetime.now(UTC).isoformat(),
            }
    if not data or len(data) > cap:
        raise ValueError("Source is empty or exceeds the 25 MiB input limit")
    return data, meta


def csv_rows(data, required):
    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    missing = set(required) - set(rows.fieldnames or [])
    if missing:
        raise ValueError(f"Source CSV missing expected columns: {', '.join(sorted(missing))}")
    return rows
