import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from gold_api import create_app
from gold_cache import Repository
from gold_models import Window
from gold_provider import DataUnavailable, WorldBankProvider
from gold_service import report

from .test_gold import workbook


class FixtureProvider:
    def __init__(self, ds):
        self.ds = ds
        self.calls = 0
        self.broken = False

    def fetch(self):
        self.calls += 1
        if self.broken:
            raise DataUnavailable("fixture upstream failed")
        return self.ds


class ProductChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        path = Path(self.tmp.name) / "fixture.xlsx"
        path.write_bytes(workbook())
        ds = WorldBankProvider().local(path)
        source = ds.source.model_copy(
            update={
                "mode": "live",
                "downloaded_at": datetime.now(UTC),
                "source_url": "https://thedocs.worldbank.org/fixture.xlsx",
            }
        )
        self.provider = FixtureProvider(ds.model_copy(update={"source": source}))
        self.path = Path(self.tmp.name) / "cache.json"
        self.repo = Repository(self.provider, self.path, ttl=timedelta(hours=1))
        self.client = TestClient(create_app(self.repo))
        self.addCleanup(self.client.close)

    def test_refresh_cache_offline_and_upstream_failure(self):
        self.assertEqual("live", self.repo.get().source.mode)
        self.assertEqual("fresh-cache", self.repo.get().source.mode)
        self.assertEqual("offline-cache", self.repo.get(offline=True).source.mode)
        self.provider.broken = True
        self.assertEqual("stale-cache", self.repo.get(refresh=True).source.mode)
        self.assertEqual(2, self.provider.calls)
        restarted = Repository(self.provider, self.path)
        self.assertEqual("offline-cache", restarted.get(offline=True).source.mode)

    def test_offline_miss_returns_503_without_network(self):
        self.assertEqual(503, self.client.get("/api/v1/source?offline=true").status_code)
        self.assertEqual(0, self.provider.calls)

    def test_invalid_cache_never_yielded_offline(self):
        self.path.write_bytes(b"broken")
        with self.assertRaises(DataUnavailable):
            self.repo.get(offline=True)
        self.assertEqual("live", self.repo.get().source.mode)

    def test_report_csv_validation_and_openapi(self):
        resp = self.client.get("/api/v1/report?start=2025-02&end=2025-04")
        self.assertEqual(200, resp.status_code, resp.text)
        data = resp.json()
        self.assertEqual(3, data["correlations"]["silver"]["paired_months"])
        self.assertEqual(100, data["history"][0]["indexed_first_observation"]["gold"])
        self.assertEqual(422, self.client.get("/api/v1/report?start=2025-13").status_code)
        self.assertEqual(422, self.client.get("/api/v1/report?months=0").status_code)
        self.assertEqual(422, self.client.get("/api/v1/report?start=2025-04&end=2025-01").status_code)
        csv = self.client.get("/api/v1/report.csv?offline=true")
        self.assertEqual(200, csv.status_code)
        self.assertIn("workbook_sha256", csv.text)
        self.assertIn("USD per barrel", csv.text)
        self.assertIn("/api/v1/report", self.client.get("/openapi.json").json()["paths"])

    def test_quality_detects_boundaries_workbook_gaps_and_missing_pairs(self):
        ds = self.provider.ds
        prices = {k: dict(v) for k, v in ds.prices.items()}
        del prices["2025-03"]
        del prices["2025-02"]["silver"]
        self.provider.ds = ds.model_copy(update={"prices": prices})
        response = self.client.get("/api/v1/quality?start=2024-12&end=2025-06")
        self.assertEqual(200, response.status_code, response.text)
        data = response.json()
        self.assertEqual(7, data["calendar_months"])
        self.assertEqual(
            [{"start": "2024-12", "end": "2024-12"}, {"start": "2025-05", "end": "2025-06"}],
            data["outside_workbook"],
        )
        self.assertEqual([{"start": "2025-03", "end": "2025-03"}], data["internal_workbook_gaps"])
        self.assertEqual(3, data["assets"]["gold"]["quotes"]["available"])
        self.assertEqual(1, data["assets"]["gold"]["adjacent_returns"]["available"])
        self.assertEqual(2, data["assets"]["silver"]["quotes"]["available"])
        self.assertEqual(
            {"available": 0, "missing": [{"start": "2024-12", "end": "2025-06"}]},
            data["assets"]["silver"]["gold_paired_returns"],
        )
        self.assertEqual(1, data["assets"]["brent"]["gold_paired_returns"]["available"])

    def test_quality_trailing_calendar_and_entirely_outside_windows(self):
        trailing = self.client.get("/api/v1/quality?months=3&end=2025-04").json()
        self.assertEqual("2025-02", trailing["requested_start"])
        self.assertEqual(3, trailing["assets"]["gold"]["adjacent_returns"]["available"])
        outside = self.client.get("/api/v1/quality?months=3&end=2025-12&offline=true").json()
        self.assertEqual("offline-cache", outside["source"]["mode"])
        self.assertEqual(0, outside["assets"]["gold"]["quotes"]["available"])
        self.assertEqual([{"start": "2025-10", "end": "2025-12"}], outside["outside_workbook"])
        self.assertEqual(422, self.client.get("/api/v1/quality?start=0001-01&end=2025-01").status_code)
        self.assertEqual(422, self.client.get("/api/v1/quality?start=2025-04&end=2025-01").status_code)

    def test_window_preceding_return_and_partial_data(self):
        result = report(self.provider.ds, Window(start="2025-02", end="2025-02"))
        self.assertAlmostEqual(10, result.history[0].mom_pct["gold"])
        self.assertIsNone(result.coverage["gold"].monthly_stdev_pct)
        self.assertIsNone(result.correlations["silver"].pearson_r)

    def test_over_age_and_edition_downgrade(self):
        ds = self.provider.ds
        self.repo.get()
        source = ds.source.model_copy(update={"latest_observation": "2025-03"})
        self.provider.ds = ds.model_copy(
            update={"prices": {k: v for k, v in ds.prices.items() if k != "2025-04"}, "source": source}
        )
        self.assertEqual("2025-04", self.repo.get(refresh=True).source.latest_observation)
        old = ds.source.model_copy(update={"downloaded_at": datetime.now(UTC) - timedelta(days=91)})
        self.repo._write(ds.model_copy(update={"source": old}))
        with self.assertRaises(DataUnavailable):
            self.repo.get(offline=True)


if __name__ == "__main__":
    unittest.main()
