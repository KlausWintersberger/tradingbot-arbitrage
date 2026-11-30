# Running the bounded research campaign

The cash benchmark and Bitcoin recorder use separate data sources. The Treasury experiment reads official public auction results. The Kalshi collector stays on the owner's Windows PC. The project opens no financial accounts and submits no tenders or exchange orders.

## Treasury auction snapshots

The [Treasury workflow](https://github.com/KlausWintersberger/tradingbot-arbitrage/actions/workflows/treasury-control.yml) samples official U.S. Treasury Fiscal Data at 22:37 UTC on November 30 and December 1–6, 2026. The fixed window opens November 30 at 00:15 UTC and closes December 7 at 00:15 UTC. A push to the workflow on main or a manual run during the window requests the historical baseline. Scheduled runs check the most recent 90 calendar days. One commission run and seven possible scheduled checks are not eight new auctions. Four-week auctions occur weekly. At most a few new published rows should appear, and source publication can lag.

Standard public Linux jobs are limited to five minutes. Only the original public repository's main branch can run them. Credentials are read-only and are not passed to the data client. Each HTTP call has a 25-second timeout, bounded retries, pagination, a 10 MB page limit and a 14-page limit per endpoint. The compressed-source upload is capped at 3 MB, and each standard Actions artifact expires after 14 days. There is no data retrieval outside the dated campaign window. Choose **Actions → Treasury auction cash benchmark → … → Disable workflow** to stop scheduled triggers entirely. Annual calendar matches after 2026 skip the capture. GitHub may delay or drop scheduled jobs. [GitHub Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage) · [Scheduled workflow behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

Open a completed run and download its `treasury-<run ID>-<attempt>` artifact from the summary. Preserve each run in a separate folder before its retention deadline. `source.json` records the actual UTC receipts, endpoint URLs, page counts and SHA-256 hashes of the original response bodies. The compressed pages include the Treasury's field metadata. Overlapping captures may contain new publications, repeats or revisions. Analyze immutable dated snapshots independently; avoid counting rereads of the same CUSIP/auction date as new awards.

From the repository directory in PowerShell, substituting the downloaded filename:

~~~powershell
Expand-Archive .\treasury-RUN-1.zip -DestinationPath .\exports\treasury-run
py -3 treasury.py .\exports\treasury-run --out .\exports\treasury-replay
py -3 verify_treasury.py .\exports\treasury-replay
py -3 -m unittest -v test_treasury
~~~

The checked-in [Treasury evidence ZIP](treasury-results.zip) also includes both original downloads and the released CSVs. For a fully offline reproduction:

~~~powershell
Expand-Archive .\treasury-results.zip -DestinationPath .\exports\treasury-evidence
py -3 treasury.py .\exports\treasury-evidence\final --out .\exports\treasury-offline
py -3 verify_treasury.py .\exports\treasury-offline
py -3 treasury.py .\exports\treasury-evidence\first --compare .\exports\treasury-evidence\final --out .\exports\treasury-offline
~~~

To record another snapshot during the window, use `py -3 treasury_fetch.py --out .\exports\treasury-new`. Use a new destination to preserve earlier evidence. Include `--history` for the full 2015-onward study. No Python packages or credentials are required. The new dataset began in October 2026. The sampler records the old and new endpoints, checks applicable shared records and permits auditors to inspect parser failures in the raw artifact. [Treasury data dictionary](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/) · [Schema migration](https://fiscaldata.treasury.gov/featured-content/treasury-auctions-data-updates-enhancements/) · [Fiscal Data commercial and noncommercial reuse terms](https://fiscaldata.treasury.gov/about-us/)

### CSV definitions

| Output | Contents |
|---|---|
| auction_rows.csv | CUSIP, auction/issue/maturity dates, published award price in dollars per $100 face, discount rate in percent when available, agreeing endpoint names and official record dates. A single CUSIP/auction-date combination appears once. |
| cash_benchmark.csv | Named period, fee/tax scenario, inclusive start/end dates, opening/ending cash and net dollars, number of simulated tenders, total return fraction, realized annualized growth rate, time-weighted invested share, observed minimum/maximum term in days, peak-to-trough cost-basis drawdown in dollars, and comparison to unremunerated cash. |
| tenders.csv | For each base-case assumed award, the period, initial capital, security, four calendar/decision values (start cash plus tender, issue and maturity dates), known-at-decision face dollars, cash charged, fees and tax, earned discount, net gain and cash at maturity. |
| coverage.json | Distinct eligible auctions, overlapping source records that agree, formula cross-check count, dates seen, missing months in full history, and retrieval timestamp. |
| annual_dispersion.csv | Count of whole calendar years, positive years and min/median/max realized five-balance yearly returns. This historical range is descriptive. It cannot establish a lower bound on future interest rates. |
| prospective_receipts.csv | One row per distinct source snapshot, receipt in UTC, mode, eligible rows, first observations and revisions of auctions dated inside the campaign, cumulative unique auctions. Reproduce with `py -3 treasury.py FIRST_DIR --compare SECOND_DIR THIRD_DIR --out exports/treasury-monitor`. Supplying only the first directory and an empty `--compare` is valid. |

The first two gross-return sources are the published clearing price and contractual face due at maturity. The separate rate check uses `price_per_100 = 100 − discount_rate_percent × actual_term_days / 360`. Eligibility, a timely fully funded noncompetitive bid, U.S. government payment and zero direct-channel charges are modeling assumptions. A broker's fee, early sale, adverse secondary market price, missed maturity transfer, taxes or emergency cash need changes the result. The balance stays at unaccreted cost between dates. A zero cost-basis drawdown in the direct simulation cannot establish a zero market-price drawdown or zero inflation risk. The short recent seven-day window cannot validate a future cash strategy's realized interest. [Treasury auction award conventions](https://www.treasurydirect.gov/marketable-securities/buying-a-marketable-security/) · [Bill pricing](https://www.treasurydirect.gov/marketable-securities/understanding-pricing/) · [Treasury bills, minimum and tax](https://www.treasurydirect.gov/marketable-securities/treasury-bills/)

## Private Bitcoin recorder on Windows

The Windows launcher was exercised against an isolated, network-free local fixture. Start launched a single process, Status recognized it, a second Start returned the same process, and Stop caused a graceful exit. A separate check confirmed that the actual checkout rejects an unattested Start before contacting an exchange.

The current Kalshi Developer Agreement requires exchange membership, use for the member's own trading, and written permission for third-party sharing. Public access to an API path cannot establish the user's membership or redistribution rights. These were unverified for this project. The repository's recurring hosted workflow reads Treasury data only. No public BTC raw feed is scheduled. Research partners can inspect the source and synthetic tests. Raw data and derived external distribution require applicable permission. [Kalshi API documentation](https://docs.kalshi.com/welcome) · [Developer Agreement §§3.1 and 4.1](https://kalshi-public-docs.s3.amazonaws.com/Kalshi-Developer-Agreement.pdf)

From this checkout, run `.\btc_private.ps1 Status` to check local state without contacting an exchange. The following command starts the private recorder only for an eligible holder who can confirm the stated use:

~~~powershell
.\btc_private.ps1 Start -ConfirmedMemberOwnUse
.\btc_private.ps1 Status
.\btc_private.ps1 Stop
~~~

The script uses the repository's `.venv\Scripts\python.exe`. On a fresh Windows checkout, create this using `py -3 -m venv .venv`. The launcher uses a per-checkout lock, a recorded process ID and start time, a private SQLite file under the Git-ignored `exports\btc-private` directory, output/error logs for each launch, and a graceful stop marker. Duplicate Start calls return the live process. Stop never terminates unrelated processes. If Windows reboots, repeat Start under the same membership condition to resume the existing database within the original fixed window. It has a 512 MiB database cap, retains committed observations, and makes no Task Scheduler, system service, power-setting or startup changes. Check the computer's free disk space for logs and make a local backup when the recorder stops. SQLite recovery remains available after an abnormal exit. The collector takes only the designated expiry-window samples; overnight downtime and late starts leave explicit gaps.
