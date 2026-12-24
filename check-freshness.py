#!/usr/bin/env python3
"""check-freshness.py - is the dashboard data as new as the schedule promises?

  bin/run-sync.sh check-freshness.py      # output goes to logs/check-freshness.py.log

Read-only. Compares the newest day in each table and marketing channel with the day
its last scheduled run should have delivered, and checks each channel's last result.
Exit codes: 0 = all fresh, 1 = something is late, 2 = the check could not run.

When you change a schedule in launchd/, change TABLES here too.
"""
import subprocess
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from lib.amazon_sync import prod_psql

LOCAL = ZoneInfo("America/Chicago")  # the Mac that runs launchd
DAILY = (0, 1, 2, 3, 4, 5, 6)        # Monday is 0
WED_SUN = (2, 6)

# table, date column, run days, hour the run should be finished, days behind the run,
# script that refreshes it
TABLES = [
    ("amazon_campaign_daily", "date", DAILY, 9, 1, "amazon-archive.py"),
    ("amazon_ad_daily", "date", DAILY, 9, 1, "amazon-archive.py"),
    ("amazon_search_term_daily", "date", WED_SUN, 10, 1, "amazon-keyword-archive.py"),
    ("amazon_target_daily", "date", WED_SUN, 10, 1, "amazon-keyword-archive.py"),
    ("amazon_sales_daily", "date", DAILY, 9, 1, "amazon-sales-archive.py"),
    ("fba_inventory_daily", "snapshot_date", DAILY, 9, 0, "amazon-fba-inventory.py"),
    ("amazon_campaign_snapshot", "snapshot_date", DAILY, 9, 0, "amazon-state-snapshot.py"),
    ("shopify_channel_sales_daily", "date", DAILY, 7, 1, "shopify-channel-sales.py"),
]

# name, table, filter, days behind the 06:00 run-marketing-sync.sh run.
# A successful run is not enough: when an Amazon ads report is late, the sync loads
# the last saved report again and still records ok. Days without ads can have no row,
# so a channel that is switched off shows as late.
CHANNEL_DATA = [
    # An Amazon report can arrive one run after it was requested, and the next request
    # waits one more run, so three days behind is normal.
    ("amazon_sp data", "channel_metrics_daily", "channel_key = 'amazon_sp'", 3),
    ("amazon_sb data", "channel_metrics_daily", "channel_key = 'amazon_sb'", 3),
    ("amazon_sd data", "channel_metrics_daily", "channel_key = 'amazon_sd'", 3),
    ("meta data", "channel_metrics_daily", "channel_key = 'meta'", 1),
    ("google_ads data", "channel_metrics_daily", "channel_key = 'google_ads'", 1),
    ("gsc data", "seo_metrics_daily", "true", 4),  # Google publishes 2-3 days late
    ("amazon_seller data", "marketplace_metrics_daily", "platform = 'amazon'", 1),
]
CHANNEL_READY_HOUR = 7

# run-marketing-sync.sh exits 0 when one channel fails; sync_runs has the result.
CHANNELS = ("amazon_ads", "meta", "google", "gsc", "amazon_seller")
CHANNEL_MAX_HOURS = 27  # daily at 06:00, plus time to finish


def expected_day(now, run_days, ready_hour, lag_days):
    """Newest day the last finished scheduled run should have delivered."""
    day = now.date()
    if now.hour < ready_hour:
        day -= timedelta(days=1)
    while day.weekday() not in run_days:
        day -= timedelta(days=1)
    return day - timedelta(days=lag_days)


def build_sql():
    sources = [(table, table, column, "true") for table, column, *_ in TABLES]
    sources += [(name, table, "date", where) for name, table, where, _ in CHANNEL_DATA]
    tables = " union all ".join(
        f"select 'table', '{name}', coalesce(max({column})::text, ''), '' from {table} where {where}"
        for name, table, column, where in sources)
    names = ",".join(f"'{name}'" for name in CHANNELS)
    channels = (
        "select distinct on (source) 'channel', source, ok::text, "
        "round(extract(epoch from now() - finished_at) / 3600)::text "
        f"from sync_runs where source in ({names}) order by source, finished_at desc")
    return f"begin read only;\n{tables};\n{channels};\ncommit;\n"


def parse(output):
    newest, channels = {}, {}
    for line in output.strip().splitlines():
        kind, name, value, hours = line.split("|")
        if kind == "table":
            newest[name] = date.fromisoformat(value) if value else None
        else:
            channels[name] = (value == "true", int(hours))
    return newest, channels


def evaluate(now, newest, channels):
    """Return [(ok, name, detail)] for every table and channel."""
    results = []
    checks = [(table, *rest) for table, _, *rest in TABLES]
    checks += [(name, DAILY, CHANNEL_READY_HOUR, lag_days, "run-marketing-sync.sh")
               for name, _, _, lag_days in CHANNEL_DATA]
    for name, run_days, ready_hour, lag_days, script in checks:
        want = expected_day(now, run_days, ready_hour, lag_days)
        have = newest.get(name)
        ok = have is not None and have >= want
        detail = f"newest {have or 'none'}, expected {want}"
        results.append((ok, name, detail if ok else f"{detail}; run {script}"))
    for name in CHANNELS:
        if name not in channels:
            results.append((False, name, "no run recorded"))
            continue
        succeeded, hours = channels[name]
        ok = succeeded and hours <= CHANNEL_MAX_HOURS
        detail = f"last run {'ok' if succeeded else 'FAILED'}, {hours} h ago"
        results.append((ok, name, detail if ok else f"{detail}; run run-marketing-sync.sh"))
    return results


def main():
    now = datetime.now(LOCAL)
    try:
        newest, channels = parse(prod_psql(build_sql(), timeout=90))
    except (KeyError, OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        # Keep the type only for timeouts: their text contains the SSH destination.
        reason = "timed out" if isinstance(error, subprocess.TimeoutExpired) else error
        print(f"CANNOT CHECK: {type(error).__name__}: {reason}")
        return 2
    results = evaluate(now, newest, channels)
    for ok, name, detail in results:
        print(f"{'fresh' if ok else 'LATE ':5}  {name:28} {detail}")
    late = sum(not ok for ok, _, _ in results)
    print(f"RESULT: {'all fresh' if not late else f'{late} of {len(results)} late'}")
    return 1 if late else 0


if __name__ == "__main__":
    sys.exit(main())
