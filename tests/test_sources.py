from base import Local

from datetime import datetime, timezone
from unittest.mock import patch
import json
from zipfile import ZipFile

from common import Problem, save
from documents import disclosures, statements
from engine import Profile, outcome
from market import Bar
from openings import first_cross
from scanner import daily, setups
from sample import sample_plan, sample_bars
from sources import get_reference, get_chart
from evaluate import aggregate


class Disclosures(Local):
    def feed(self):
        def row(n, typ="P"):
            return f"""<Member><First>Example</First><Last>Person{n}</Last><FilingType>{typ}</FilingType>
                      <Year>2025</Year><DocID>100000{n}</DocID><FilingDate>3/{n}/2025</FilingDate></Member>"""

        return "<FinancialDisclosure>" + row(2) + row(3) + row(1, "W") + "</FinancialDisclosure>"

    def test_index_filters_and_exclusive_cutoff(self):
        p = self.d / "index.xml"
        p.write_text(self.feed())
        self.assertEqual(len(disclosures(p, "2025-03-03")["filings"]), 1)
        self.assertEqual(disclosures(p, "2025-03-04", "perSON3")["filings"][0]["document"], "1000003")

    def test_zip_does_not_extract(self):
        p = self.d / "i.zip"
        with ZipFile(p, mode="w") as z:
            z.writestr("2025FD.xml", self.feed())
            z.writestr("other-data.bin", "other")
        self.assertEqual(len(disclosures(p, "2025-03-04")["filings"]), 2)
        self.assertEqual(list(self.d.iterdir()), [p])

    def test_malformed_xml(self):
        p = self.d / "index.xml"
        for bad in ("<xml>", "<!DOCTYPE table>", "<table/>", self.feed().replace("1000002", "bad")):
            p.write_text(bad)
            with self.assertRaises(Problem):
                disclosures(p, "2025-03-03")

    def test_as_of_fundamentals(self):
        def fact(year, n, filed):
            return {
                "start": f"{year}-01-01",
                "end": f"{year}-03-31",
                "val": n,
                "filed": filed,
                "accn": "X",
                "form": "10-Q",
            }

        items = [fact(2023, 100, "2023-04-20"), fact(2024, 125, "2024-04-22"), fact(2024, 110, "2024-07-14")]

        def item(key, x):
            return {key: {"units": {"USD": x}}}

        us = {**item("Revenues", items), **item("OperatingIncomeLoss", [fact(2024, 25, "2024-04-22")])}
        data = {"facts": {"us-gaap": us}}
        p = self.d / "facts.json"
        save(p, data)
        row = statements(p, "2024-07-14")["recent"][0]
        self.assertEqual(row["values"]["operating_profit_margin_pct"], 20)
        self.assertEqual(row["yoy_pct"]["sales"], 25)
        self.assertEqual(statements(p, "2024-07-15")["recent"][0]["values"]["sales"], 110)
        with self.assertRaises(Problem):
            statements(p, "2022-01-01")
        with self.assertRaises(Problem):
            statements(p, "2025-01-01", True)


class ScanAndForecast(Local):
    def make_chart(self):
        from zoneinfo import ZoneInfo

        stamps, q = [], {k: [] for k in ("open", "high", "low", "close", "volume")}
        for d, t, *vals in sample_bars(size=22):
            stamp = int(
                datetime.fromisoformat(d + "T" + t).replace(tzinfo=ZoneInfo("America/New_York")).timestamp()
            )
            stamps.append(stamp)
            for name, v in zip(q, vals, strict=True):
                q[name].append(v)
        m = {
            "currency": "USD",
            "exchangeTimezoneName": "America/New_York",
            "symbol": "FICT",
            "instrumentType": "EQUITY",
            "dataGranularity": "5m",
            "regularMarketTime": stamps[-1] + 300,
        }
        return {"chart": {"result": [{"timestamp": stamps, "indicators": {"quote": [q]}, "meta": m}]}}

    def test_quick_with_incomplete_bar(self):
        p = Profile.parse(sample_plan()["profile"])
        path = self.d / "market.json"
        data = self.make_chart()
        save(path, data)
        ts = data["chart"]["result"][0]["meta"]["regularMarketTime"]
        self.assertIsNone(first_cross(path, "FICT", p, datetime.fromtimestamp(ts - 1, timezone.utc)))
        w = first_cross(path, "FICT", p, datetime.fromtimestamp(ts, timezone.utc))
        self.assertEqual((w.asof, len(w.prior)), ("10:15", 22))
        with self.assertRaises(Problem):
            first_cross(path, "FICTB", p)
        doc = outcome(w, p, paths=100, validation=0)
        self.assertEqual(doc["levels"]["entry"], 101.5)

    def test_chart_time_boundary_not_last_print(self):
        data = self.make_chart()
        data["chart"]["result"][0]["meta"]["regularMarketTime"] -= 1
        path = self.d / "market.json"
        with patch("sources.read_url", return_value=json.dumps(data).encode()):
            get_chart("FICT", path)
        self.assertIsNone(first_cross(path, "FICT", Profile.parse(sample_plan()["profile"])))

    def test_daily_stale_short_and_breakout(self):
        days = [(f"2025-03-{i:02}", Bar(99, 101, 98, 100, 100)) for i in range(1, 25)]
        self.assertEqual(setups(days, "2025-03-25")["status"], "STALE")
        self.assertEqual(setups(days[-20:], "2025-03-24")["status"], "SHORT")
        days[-1] = ("2025-03-24", Bar(100, 111, 100, 110, 200))
        self.assertEqual(setups(days, "2025-03-24")["patterns"], "breakout")

    def test_daily_drops_future(self):
        p = self.d / "daily.csv"
        p.write_text(
            "symbol,date,open,high,low,close,volume\n"
            + "".join(f"FICT,2025-03-{i:02},100,101,99,100,1\n" for i in range(1, 26))
            + "FICT,2025-03-26,100,140,99,130,100\n"
        )
        self.assertEqual(daily(p, "2025-03-25", self.d / "out")["status"], {"NONE": 1})

    def test_paired_score_is_date_clustered(self):
        cases = [dict(date="2025-01-10", predicted=0.7, baseline=0.5, observed=1) for _ in range(3)]
        data = aggregate(cases)
        self.assertEqual(data["dates"], 1)
        self.assertEqual(data["difference"], -0.16)
        self.assertEqual(data["paired_block_interval"], [-0.16, -0.16])

    def test_reference_fails_closed(self):
        with patch("sources.read_url", return_value=b"untrusted"), self.assertRaises(Problem):
            get_reference(self.d / "ref")
