"""Schedule logic for check-freshness.py. No network or credentials."""
import contextlib
import importlib.util
import io
import plistlib
import subprocess
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_freshness", ROOT / "check-freshness.py")
fresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fresh)

WED_NOON = datetime(2026, 12, 23, 12)
WED_EARLY = datetime(2026, 12, 23, 6)
GOOD_CHANNELS = {name: (True, 5) for name in fresh.CHANNELS}


def all_fresh(now):
    newest = {t: fresh.expected_day(now, days, hour, lag) for t, _, days, hour, lag, _ in fresh.TABLES}
    for name, _, _, lag in fresh.CHANNEL_DATA:
        newest[name] = fresh.expected_day(now, fresh.DAILY, fresh.CHANNEL_READY_HOUR, lag)
    return newest


def late(results):
    return [name for ok, name, _ in results if not ok]


class FreshnessTests(unittest.TestCase):
    def test_wed_sun_job_before_and_after_its_run(self):
        self.assertEqual(fresh.expected_day(WED_NOON, fresh.WED_SUN, 9, 1), date(2026, 12, 22))
        self.assertEqual(fresh.expected_day(WED_EARLY, fresh.WED_SUN, 9, 1), date(2026, 12, 19))

    def test_failed_ads_run_is_reported_the_same_day(self):
        newest = all_fresh(WED_NOON)
        newest["amazon_campaign_daily"] = date(2026, 12, 19)
        self.assertEqual(late(fresh.evaluate(WED_NOON, newest, GOOD_CHANNELS)), ["amazon_campaign_daily"])

    def test_all_fresh(self):
        self.assertEqual(late(fresh.evaluate(WED_NOON, all_fresh(WED_NOON), GOOD_CHANNELS)), [])

    def test_empty_table_and_bad_channels_are_late(self):
        newest = {**all_fresh(WED_NOON), "fba_inventory_daily": None}
        channels = {**GOOD_CHANNELS, "meta": (False, 2), "google": (True, 60)}
        del channels["gsc"]
        self.assertEqual(late(fresh.evaluate(WED_NOON, newest, channels)),
                         ["fba_inventory_daily", "meta", "google", "gsc"])

    def test_successful_run_with_an_old_report_is_late(self):
        newest = {**all_fresh(WED_NOON), "amazon_sb data": date(2026, 12, 10)}
        self.assertEqual(late(fresh.evaluate(WED_NOON, newest, GOOD_CHANNELS)), ["amazon_sb data"])

    def test_parse_psql_output(self):
        newest, channels = fresh.parse(
            "table|amazon_ad_daily|2026-12-22|\ntable|amazon_sales_daily||\nchannel|meta|false|3\n")
        self.assertEqual(newest, {"amazon_ad_daily": date(2026, 12, 22), "amazon_sales_daily": None})
        self.assertEqual(channels, {"meta": (False, 3)})

    def test_run_days_match_launchd(self):
        scheduled = {}
        for path in (ROOT / "launchd").glob("*.plist"):
            job = plistlib.loads(path.read_bytes())
            times = job.get("StartCalendarInterval", [])
            times = [times] if isinstance(times, dict) else times
            # launchd counts from Sunday = 0, Python from Monday = 0
            days = {(t["Weekday"] - 1) % 7 for t in times if "Weekday" in t}
            scheduled[job["ProgramArguments"][1]] = days or set(fresh.DAILY)
        for table, _, run_days, _, _, script in fresh.TABLES:
            if script in scheduled:
                with self.subTest(table=table):
                    self.assertEqual(set(run_days), scheduled[script])

    def test_query_is_read_only(self):
        self.assertTrue(fresh.build_sql().startswith("begin read only;"))

    def test_timeout_is_not_fresh_and_hides_the_destination(self):
        out = io.StringIO()
        error = subprocess.TimeoutExpired(["ssh", "root@example.invalid"], 90)
        with patch.object(fresh, "prod_psql", side_effect=error), contextlib.redirect_stdout(out):
            self.assertEqual(fresh.main(), 2)
        self.assertNotIn("example.invalid", out.getvalue())


if __name__ == "__main__":
    unittest.main()
