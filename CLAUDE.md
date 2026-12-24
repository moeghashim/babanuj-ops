# babanuj-ops

Scheduled jobs that copy sales, stock and ads data into the Command Center database.
The dashboard reads that database. `README.md` explains the Amazon archive jobs.

**This repo is public.** Read `docs/SECURITY.md` before you commit or change anything live.

## Where things run

- **Moe's Mac:** `launchd/` starts the jobs through `bin/run-sync.sh`. Credentials and the SSH key are only there.
- **The server:** cron runs `run-shopify-sync.sh`.
- **A cloud session** can edit code and run tests. It cannot sync, and it cannot check live data.
- The dashboard app, ads strategy and targets are in other, private repos.

## "Update the dashboard"

Start these on the Mac. Run the ads archive in the background: it can take 80 minutes.

```sh
launchctl kickstart gui/$(id -u)/com.babanuj.marketing-sync
launchctl kickstart gui/$(id -u)/com.babanuj.campaign-budgets
bin/run-sync.sh amazon-archive.py --days 5
bin/run-sync.sh amazon-sales-archive.py --days 4
bin/run-sync.sh amazon-fba-inventory.py
```

Then use the `verify` skill. Report the newest day for each source.
Never run `apply-settings-worker.sh` or `bidding-strategy-review.py` as part of a sync.

## Things that will mislead you

- **Exit 0 can hide a failure.** `run-marketing-sync.sh` exits 0 when one channel fails. The result per channel is in the `sync_runs` table.
- **`psql` ignores SQL errors by default.** Each write must pass `-v ON_ERROR_STOP=1`. A test checks this. `apply-settings-worker.sh` is the one exception.
- **`cmd | tail` returns the exit code of `tail`.** Read the log.
- **Logs:** `bin/run-sync.sh` writes to `logs/<script name with extension>.log`. `run-marketing-sync.sh` then writes to `marketing-sync.log` in the repo root.
- **Search-term and target data is archived only on Wednesday and Sunday**, so it can be five days old with no failure.
- **`amazon-archive.py` is all or nothing.** If one report times out, it writes no data at all.
- **The scripts use fixed `~/babanuj-ops` paths.** A second checkout or worktree still loads code from there.

## Data rules

- Count Amazon sales from FBA only. FBM orders are already in Shopify's "Amazon" channel.
- Never guess fulfillment. An unknown SKU stays `UNKNOWN`.
- Several SKUs can share one stock pool. Count each pool once.
- Every write must be safe to run twice.
- Ad reports show sales that Amazon credits to ads, not all sales.

## Ads rules

- Change a live campaign only when Moe names that change. A general "go ahead" is not enough.
- Suggest an adjustment, not a pause.
- Use only methods that have already worked in this account.
- Advertise FBA SKUs only, unless Moe chooses FBM.
- Name campaigns `[ASIN]-SP-[Type]-[Identifier]`, in the product's own portfolio.
- Leave the minimum Sponsored Display budgets as they are.
- Do not use the Helium 10 profit and loss tools.
- Show listing drafts to Moe before you push them.
- Show campaign lists as a table. Include product names. The last column is "Action → impact".

## Code and Git

- Python standard library where possible. Scripts must run on Python 3.9.
- Commit as `Moe Ghashim <mohanadgh@gmail.com>` with `-s`. Use a branch and a PR.
- Merge only when Moe says so and the tests pass.

## Reports to Moe

Start with the recommendation. Keep it short. Say what is live, what is waiting, and what you did not check.
