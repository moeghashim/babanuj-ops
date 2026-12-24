---
name: verify
description: Prove that a change or a data refresh in babanuj-ops worked. Use after you edit a sync script or a schedule, after "update the dashboard", and before you say that any task here is done.
---

# Verify babanuj-ops

An exit code of 0 is not proof here. Prove the result from the data.

## 1. Tests (always, works anywhere)

```sh
python3 -m unittest discover -s tests
```

If you changed a script, also compile it with the Python that launchd uses:
`/usr/bin/python3 -m py_compile <script>`. It is Python 3.9 on the Mac.

## 2. Data freshness (needs the Mac)

```sh
bin/run-sync.sh check-freshness.py; echo "exit $?"; tail -23 logs/check-freshness.py.log
```

- `exit 0`: every table and channel is as new as its schedule promises.
- `exit 1`: something is late. The line names the script to run.
  A `data` line can also be late because that channel had no ads on those days. Check before you report a fault.
- `exit 2`: the check could not run. Report "not verified", never "fresh".

This check is read-only. In a cloud session there is no database access: run step 1
and say that step 2 was not done.

## 3. The change itself

Pick the row that fits, and show the output as evidence.

| You changed | Prove it with |
|---|---|
| A sync script | Run it with the shortest window (`--days 2` where it has one). Read its log. Then select the new rows. |
| How a number is calculated | Compare the old and new result for the same day, and one day against the source (Seller Central, Shopify or the ads console). |
| A schedule in `launchd/` | `plutil -lint <file>`, update `TABLES` in `check-freshness.py`, then `launchctl print` after it is installed. |
| Data that the dashboard shows | Look at the page on the dashboard, not only at the table. |

Running a sync script writes to the production database. See `docs/SECURITY.md` first.

## If something is late

1. Read `logs/<script name with extension>.log` from the last `=====` line.
2. Fix the cause. Do not only run it again.
3. Run the script, then run step 2 again.

## Report

Give the newest day per data source, what is still late, and what you did not check.
