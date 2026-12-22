"""Content-addressed local SQLite scenario editions; no external data is stored."""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, JsonValue

from .engine import ScenarioResult, canonical_bytes, simulate

_ID = re.compile(r"ed-[0-9a-f]{64}")
_MAX_RESULT = 128 * 1024


class EditionMeta(BaseModel):
    edition_id: str
    content_sha256: str
    created_at: str
    mode: Literal["hypothetical_simulation"]
    run_sha256: str


class StoredEdition(BaseModel):
    meta: EditionMeta
    result: ScenarioResult


class InputChange(BaseModel):
    old: JsonValue
    new: JsonValue


class EditionDiff(BaseModel):
    from_edition: str
    to_edition: str
    same_basis: bool
    input_changes: dict[str, InputChange]
    drift_delta_pct: float
    terminal_p50_delta: float | None
    limitations: list[str]


class EditionStore:
    """A local path supplied by the operator or service, never a request parameter."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=3)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("""CREATE TABLE IF NOT EXISTS scenario_editions (
                edition_id TEXT PRIMARY KEY, content_sha256 TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL, mode TEXT NOT NULL,
                run_sha256 TEXT NOT NULL, payload BLOB NOT NULL
            ) WITHOUT ROWID""")
            return conn
        except Exception:
            conn.close()
            raise

    @staticmethod
    def _metadata(row) -> EditionMeta:
        d = dict(row)
        if not _ID.fullmatch(d["edition_id"]) or d["edition_id"] != "ed-" + d["content_sha256"]:
            raise ValueError("Stored edition identity mismatch.")
        return EditionMeta.model_validate(d)

    def freeze(self, result: ScenarioResult | dict) -> EditionMeta:
        candidate = ScenarioResult.model_validate(
            result.model_dump() if isinstance(result, ScenarioResult) else result
        )
        actual = simulate(candidate.request)
        if candidate != actual:
            raise ValueError("Only verified deterministic scenario results can be frozen.")
        payload = canonical_bytes(actual.model_dump(mode="json"))
        digest = sha256(payload).hexdigest()
        identifier = "ed-" + digest
        created = datetime.now(UTC).isoformat()
        with closing(self._db()) as db, db:
            db.execute(
                """INSERT OR IGNORE INTO scenario_editions
                (edition_id,content_sha256,created_at,mode,run_sha256,payload)
                VALUES (?,?,?,?,?,?)""",
                (identifier, digest, created, actual.mode, actual.run_sha256, payload),
            )
        recorded = self.get(identifier)
        if recorded is None:
            raise ValueError("Stored edition could not be read.")
        return recorded.meta

    def list(self, limit: int = 20) -> list[EditionMeta]:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Edition list limit must be 1–100.")
        if not self.path.exists():
            return []
        with closing(self._db()) as db:
            rows = db.execute(
                """SELECT edition_id,content_sha256,created_at,mode,run_sha256
                FROM scenario_editions ORDER BY created_at DESC,edition_id DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        return [self._metadata(row) for row in rows]

    def get(self, edition_id: str) -> StoredEdition | None:
        if not isinstance(edition_id, str) or not _ID.fullmatch(edition_id):
            raise ValueError("Malformed edition ID.")
        if not self.path.exists():
            return None
        with closing(self._db()) as db:
            row = db.execute(
                """SELECT edition_id,content_sha256,created_at,mode,run_sha256,
                CASE WHEN length(payload)<=? THEN payload END AS payload
                FROM scenario_editions WHERE edition_id=?""",
                (_MAX_RESULT, edition_id),
            ).fetchone()
        if row is None:
            return None
        payload = row["payload"]
        meta = self._metadata(row)
        if not isinstance(payload, bytes) or sha256(payload).hexdigest() != meta.content_sha256:
            raise ValueError("Stored edition failed its content integrity check.")
        result = ScenarioResult.model_validate_json(payload)
        check = result.model_dump(mode="json", exclude={"run_sha256"})
        if (
            result.run_sha256 != meta.run_sha256
            or sha256(canonical_bytes(check)).hexdigest() != result.run_sha256
        ):
            raise ValueError("Stored edition failed its scenario integrity check.")
        return StoredEdition(meta=meta, result=result)

    def compare(self, a: str, b: str) -> EditionDiff:
        old, new = self.get(a), self.get(b)
        if old is None or new is None:
            raise KeyError("Requested edition not found.")
        left, right = old.result.request, new.result.request
        basis = (left.base_price, left.base_mode, left.horizon_months) == (
            right.base_price,
            right.base_mode,
            right.horizon_months,
        )
        x, y = left.model_dump(mode="json"), right.model_dump(mode="json")
        return EditionDiff(
            from_edition=a,
            to_edition=b,
            same_basis=basis,
            input_changes={k: InputChange(old=v, new=y[k]) for k, v in x.items() if y[k] != v},
            drift_delta_pct=new.result.effective_annual_drift_pct - old.result.effective_annual_drift_pct,
            terminal_p50_delta=new.result.fan[-1].p50 - old.result.fan[-1].p50 if basis else None,
            limitations=[
                "Differences are between hypothetical runs, not market changes or causal factor attribution.",
                "The drift difference is in annual percentage points.",
                "Terminal median differences are shown only for the same baseline, baseline mode and horizon; changing the seed or path count also changes Monte Carlo variation.",
            ],
        )
