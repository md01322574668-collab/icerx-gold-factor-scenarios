import io
import unittest
from zipfile import ZipFile

from gold_factor_scenarios import KNOWN, history, links, parse_prices


def workbook():
    output = io.BytesIO()
    xml = "<worksheet><sheetData>"
    for i, record in enumerate(
        [
            ["Period", "Gold", "Silver", "Crude oil, Brent", "Platinum"],
            ["2025M01", 100, 20, 80, 90],
            ["2025M02", 110, 22, 70, 93],
            ["2025M03", 121, 23, 75, 95],
            ["2025M04", 119, 22, 71, 92],
        ]
    ):
        xml += f'<row r="{i + 1}">'
        for j, v in enumerate(record):
            ref = f"{'ABCDE'[j]}{i + 1}"
            xml += (
                f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>'
                if isinstance(v, str)
                else f'<c r="{ref}"><v>{v}</v></c>'
            )
        xml += "</row>"
    with ZipFile(output, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", xml + "</sheetData></worksheet>")
    return output.getvalue()


class GoldTest(unittest.TestCase):
    def test_workbook_and_returns(self):
        report = history(parse_prices(workbook()), 3)
        self.assertEqual(report["history"][0]["mom_pct"]["gold"], 10.0)
        self.assertEqual(report["history"][-1]["gold_usd_per_troy_ounce"], 119.0)
        self.assertEqual(report["correlations"]["silver"]["paired_months"], 3)

    def test_gaps_not_treated_as_one_month(self):
        p = parse_prices(workbook())
        del p["2025-03"]
        self.assertEqual(history(p, 4)["history"][-1]["mom_pct"], {})

    def test_discovery_accepts_only_official_host(self):
        unrelated = KNOWN.replace("thedocs.worldbank.org", "evil.example")
        self.assertEqual(links(f"{unrelated} {KNOWN} {KNOWN}"), [KNOWN])
