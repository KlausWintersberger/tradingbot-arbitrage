# Hourly Bitcoin observation campaign

The collector records Kalshi's hourly Bitcoin range and threshold books for offline research. The preregistered observation period runs from **November 30, 2026 at 00:15 UTC through December 7, 2026 at 00:15 UTC**, with an exclusive end. It stops automatically. An interruption consumes elapsed campaign time. Restarting on December 7 or using a different database leaves the original deadline in place.

## Test the pipeline offline

From the repository root in PowerShell, run the following commands. All fixture prices, sizes, clock readings and fills derived from this fixture are synthetic. Choose an unused destination for each new fixture.

~~~powershell
py -3 -m unittest -v test_btc_campaign
py -3 test_btc_campaign.py --fixture .\exports\commissioning.sqlite
py -3 btc_campaign.py status --db .\exports\commissioning.sqlite --require-data
~~~

Expect 14 complete five-second slots, 17 instruments and one synthetic expiry. The fixture deliberately creates a temporary pricing discrepancy to exercise replay. Both programs also run with the project's virtual-environment Python. They use only the standard library and existing project modules.

## Private prospective collection

An operator must already be a Kalshi member authorized for the intended API use, have reviewed and accepted the current Developer Agreement, and keep API records private for their own trading. Payout research and simulation use $0 of real capital. Written authorization is required for sharing exchange data with third parties. Public HTTP reachability alone cannot establish permission. The collector sends public GET requests and has no order-placement, credential or account-management interface. This release was commissioned offline. [Kalshi Developer Agreement, sections 3 and 4](https://assets.kalshi.com/Kalshi-Developer-Agreement.pdf)

After confirming those conditions, an eligible operator can start the foreground collector in PowerShell:

~~~powershell
py -3 btc_campaign.py collect --db .\exports\btc-private.sqlite --confirmed-member-own-use --stop-file .\exports\btc.stop
~~~

In a second window:

~~~powershell
py -3 btc_campaign.py status --db .\exports\btc-private.sqlite
~~~

Press Ctrl+C in the first window to stop. Alternatively create the configured marker with `New-Item -ItemType File -Path .\exports\btc.stop`. Remove that specific marker once ready to resume and rerun the start command with the same database. A process killed between operations leaves its committed evidence intact. A partially captured slot remains marked incomplete. The collector refuses concurrent writers and unrelated databases. Each status check reports complete/attempted slots and unique expiries per cohort, last slot and issue, request errors, response bytes and physical database size. For prospective records it also compares completed scheduled slots to every five-second slot already due since the public protocol start, including time the PC was offline. A full campaign comprises 168 hourly windows and 16,128 scheduled slots. Progress is logged once per recording minute, with warnings for incomplete attempts. Silence outside recording windows is expected. Keep the computer awake for the planned windows. No power settings are changed.

The default runs until the fixed campaign deadline. `--minutes 6` bounds one invocation to six elapsed minutes, including any waiting. `--opportunistic` starts a separately labeled pilot wherever the invocation falls within the campaign dates. Pilot prices cannot be pooled with the preregistered cohort. When multiple separate private databases cover the same period, deduplicate by expiry and UTC slot. A production and a synthetic dataset cannot share a writer database. README and the research report describe the separate offline replay.

## Sampling and storage

- In each UTC hour the scheduled cohort captures the final eight minutes on five-second wall-clock slots. The theoretical maximum is 96 slots per expiry. A missed request or sleepy host cannot recover a historic book. There is no backfilling of missing ticks. A single combined GET covers both families' selected tickers.
- Discovery requires exactly one hourly KXBTC and one hourly KXBTCD event for the next UTC hour, identical UTC strike/close time, active binary USD 1 notional markets, expected collateral group, the reviewed BTC.pdf hash, and recognized taker fee metadata. At discovery, the recorder identifies contiguous eligible $100 ranges with both exact bounding thresholds. It selects eight contiguous ranges, maximizing range volume as observed at that time and breaking ties by lowest first strike. An expiry without a complete eight-bin span yields an incomplete observation. Eight ranges require nine threshold contracts, or 17 instruments total. The chosen symbols remain fixed per expiry and cohort within each database.
- Every 90 seconds during collection the collector rechecks the linked series and event data, listing terms, fee overrides, status and previously verified SHA-256 of the PDF. A changed rule or missing frozen listing invalidates the attempted slot. Listing status between metadata checks and atomicity inside the server's batch response remain unknown. The replay additionally inspects individual rules and payoff implications.
- The SQLite archive preserves the complete successful HTTP response bodies as received, including original JSON number representations. Raw bytes are compressed and deduplicated by SHA-256. Each observation separately retains request URL, start and receipt Unix milliseconds UTC, response headers and elapsed runtime. Repeated unchanged books still represent elapsed time. They cannot count as independent opportunities. Kalshi's sampled public REST batch supplied no exchange book timestamp or update sequence. The collector rejects incomplete and duplicate-ticker batches, invalid or crossed books, positive cache ages and post-deadline replies. Receipt time measures the client; it cannot prove exchange freshness, sequence continuity or actual execution at a displayed price.
- Each serial request is paced at least 550 ms after the prior request start. HTTP 429 and transient errors back off with a bounded retry schedule, respecting longer server Retry-After directives through the end of the campaign. Access denials stop the invocation. Individual responses are bounded to 4 MiB with a socket timeout of up to ten seconds. Malformed requests and raw validation failures remain visible in the archive. The private database has a configurable page limit of 4–2,048 MiB (`--max-mib`, default 2,048), a 128 MiB disk-space reserve, and a three-GiB per-database response-body budget. SQLite can temporarily allocate a rollback journal. Exiting on a full disk or quota preserves earlier transactions. The incomplete current slot, or a skipped scheduled slot, remains a gap.
- The public contract terms URL and SHA are pinned to the Phase 3 review. One request can touch a server-side cache. Hypothetical execution cannot rely on depth still being present when the next order arrives. The signed exchange streaming interfaces have not been commissioned in this campaign. This sampling design describes the last eight minutes before hourly expiry only.

The database uses ordinary rollback-journal SQLite. With the writer stopped, copy the closed database for a private snapshot. While collecting, use SQLite's online backup API. Do not copy an active main file alone, and keep the database and raw exports out of Git. [Kalshi event catalog](https://docs.kalshi.com/api-reference/events/get-events) · [Batch orderbooks](https://docs.kalshi.com/api-reference/market/get-multiple-market-orderbooks) · [Rate limits](https://docs.kalshi.com/getting_started/rate_limits) · [BTC contract terms](https://assets.kalshi.com/contract_terms/BTC.pdf)

## Independent verification

| Object | Contents |
|---|---|
| config | Fixed protocol, prospective or synthetic provenance, persistent transport cooldown and response-body count. |
| payloads | SHA-256 and zlib-compressed bytes. Each read checks the decompressed bytes against the stored hash. |
| requests | Stable observation cycle and request kind, URL, UTC send/receipt times, serialized HTTP metadata, payload hash and error. Private prospective captures retain the original HTTP payload. |
| selections | UTC expiry, scheduled or pilot cohort, when the listing snapshot became known, and the hash of pinned listing, event and series metadata. |
| frames | One row per attempted UTC slot per database, expiry, cohort, completeness, reason, linked selection and combined order-book request. |
| btc_campaign.iter_frames(path) | Lazy chronology exposing the frozen instrument catalog and both executable buy-side ladders reconstructed from opposite bids. Incomplete frames contain empty depth. Positive local receipt timing alone cannot establish an executable opportunity. |
