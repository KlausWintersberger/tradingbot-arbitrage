# Forward Bitcoin spot reference

The companion study measures how many **Bitstamp BTC/USD trade minutes** are available during the seven-day campaign. A public data publisher collects Bitstamp candles and appends them to GitHub approximately daily. Each run records the immutable source revision and retrieval time. It can recover previously published history after a missed run and can expose revisions when two different versions contain the same minute. Its coverage, OHLC and volume describe one spot venue. There are no prediction contracts, settlement index measurements, bid/ask quotes, orders, queue observations, fills, arbitrage opportunities or profitability estimates in this dataset. [Upstream specification, update cadence and timestamp definition](https://github.com/ff137/bitstamp-btcusd-minute-data) · [Publisher's data license](https://github.com/ff137/bitstamp-btcusd-minute-data/blob/main/DATA_LICENSE)

## Window and interpretation

**Commissioning observation.** At 00:21:04 UTC on November 30, 2026, the published source was still at revision `e6e7ddb17b09985a85e2d6570cecc6c89efd7c88`. Its latest minute ended November 29 at 03:59:00 UTC, 20 h 22 min 4 s before receipt. The collector recorded zero in-window minutes and zero complete hours. The upstream server returned HTTP 501 for the suffix request. The bounded full-file retry returned 55,686,960 bytes, SHA-256 `743470190201faf5720cf8ea46c54f4ae73b9a3a6512e3c996a87d2958806555`. All seven tests and the evidence upload passed. [Commissioning run](https://github.com/KlausWintersberger/tradingbot-arbitrage/actions/runs/46328351068)

The observation period is November 30, 2026 at 00:15 UTC through December 7, 2026 at 00:15 UTC, excluding the final timestamp. It contains 10,080 minutes. Grouping by UTC clock hour produces **167 whole hours**, one leading 45-minute segment and one trailing 15-minute segment. The collector writes 169 rows so that missing and future observations remain visible. A complete hour requires all 60 original minute rows. Separately count minutes with positive volume to distinguish a reported minute from evidence of a trade. Upstream fills some omitted minutes with zero volume. The price columns aggregate positive-volume rows only. A missing minute remains missing, including when the later source contains subsequent observations.

A timestamp represents the **opening second of the minute**. The collector accepts a row only after its minute has ended at the local retrieval time. It records the latest minute end in the entire archive and the elapsed time to the retrieval clock. This difference combines upstream publication lag and retrieval timing. The collector cannot infer exchange network latency or identify when the source first became available between daily requests. Daily candles from one spot exchange cannot independently verify an expiry, settlement, or either leg of a trade on a different venue.

## Running and stopping

The repository's **Licensed spot reference** workflow makes an initial capture on a change to its workflow file or collector on main. GitHub's scheduler requests additional captures at 09:37 UTC on November 30 and December 1–8. The upstream data commits on November 21–29 appeared between 03:34 and 07:10 UTC. The requested hour gives the source time to publish. December 7–8 allow delayed archive updates. GitHub can delay or skip scheduled jobs. Its cron syntax has no year field. The 2026 time gate prevents future years from downloading or publishing any source data. There are no automatic changes to the repository. Each run uses a standard public runner with a five-minute timeout, read-only repository permission, and a fresh artifact name. An ordinary successful run can report zero published campaign minutes while it waits for upstream's next daily update.

On GitHub, open **Actions → Licensed spot reference**. A green check means the capture completed. Inspect the artifact's provenance and hourly statuses to see the actual coverage. Select **Run workflow** to retry an interrupted or failed capture inside the collection window. From the workflow menu choose **Disable workflow** to stop all future invocations. GitHub artifacts have a 90-day retention setting. Download the final successful artifact to keep it beyond that limit. To run once on Windows, open PowerShell in the repository:

~~~powershell
py -3 -m unittest -v test_spot_forward
py -3 spot_forward.py --out exports/spot-forward
Get-ChildItem exports/spot-forward
~~~

Each capture atomically publishes a separate UTC-timestamped directory. Existing evidence is preserved. A pinned source SHA can be supplied with `--revision` during the active or catch-up window. The program makes no requests beyond the end of December 8 UTC. A successful later capture contains **the cumulative available window**, so read the most complete archived revision and keep its timestamp. Summing hour or minute counts across captures would double count the same tape.

## Research files

| File | Interpretation |
|---|---|
| minutes.csv.gz | UTC Unix-second minute-open timestamp; opening, high, low and closing prices in USD per BTC; traded volume in BTC. Only in-window finalized minutes that the pinned source published appear. |
| hourly.csv | UTC hour and clipped segment bounds, target and elapsed minutes, published and missing elapsed minute counts, positive and zero-volume counts, coverage status, and traded OHLC and volume in BTC. An empty price means no positive-volume minute was available. An empty volume means no source rows were available. |
| provenance.json | Full source revision and URL, request and receipt clocks, source file size, bytes and SHA-256 of the CSV response or suffix, UTC time of latest upstream minute end, SHA-256 of the *uncompressed* canonical minute CSV and hourly CSV, and complete whole-hour count. |
| ATTRIBUTION.md, DATA_LICENSE.md | Publisher attribution, original data terms, modifications and CC BY 4.0 license for the adapted 2026 daily-update data. Preserve both when redistributing. |

`pending` means no complete campaign minute has elapsed in the segment. `awaiting_source` means time has elapsed with zero published rows. `incomplete_source` means some elapsed minutes are missing. `in_progress` means every elapsed minute has data and the segment is still open. `complete` means all target rows are present, including any reported zero-volume minutes.

Each run reads only the daily-updates file. It requests its final 2 MiB at the pinned version plus short metadata and header checks. If the server ignores byte ranges or explicitly rejects the suffix with HTTP 416 or 501, the collector accepts the full pinned updates file under a 72 MiB ceiling. Provenance records the fallback status. Other HTTP errors propagate. The long-run 2012–2025 historical file is never requested. A changed license, schema, invalid price, corrupt range, non-increasing timestamps or a source suffix that no longer covers the start of the study causes the run to fail explicitly. Internet connectivity, upstream uptime and eligible free public runner availability limit prospective coverage.
