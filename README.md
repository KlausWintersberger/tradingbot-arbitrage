# Polymarket US market data

A read-only market recorder for a small watchlist. Run one process on an always-on machine with Node 26, a synchronized system clock, internet access and a local writable disk. Node supplies SQLite, HTTPS, WebSocket, Ed25519 and the test runner. There are no npm packages to install. Tested with Node 26.13.1 and Git 2.55 on Windows.

## Getting started

Run these commands from the repository directory. Discover lists up to 100 active market slugs. Verify samples up to five by default. Supply one or more exact slugs to keep research coverage reproducible across restarts.

```sh
node --test
node collector.mjs discover
node collector.mjs verify
node collector.mjs collect
```

Collect polls each selected book sequentially, waits one second after the full sweep, and refreshes metadata approximately every five minutes. A slow request increases the effective interval. The default discovery sample is fixed at startup. Start with a short explicit watchlist for liquid markets. Stop with Ctrl+C. Restart in the same directory to append to the same database. Set MARKET_DB to choose another path. Each response commits atomically. Keep the database and its WAL together. For backups use SQLite's online backup or stop all clients before copying the database files.

For exchange-pushed updates, configure POLYMARKET_KEY_ID and POLYMARKET_SECRET_KEY through local environment variables. Then run `node collector.mjs stream SLUG`, replacing SLUG with an actual market slug. This opens only the markets socket, subscribes to book and trade messages, and keeps a parallel REST sample. Up to 100 markets per process. Reconnection opens a new subscription and records a gap. Updates missed during an outage cannot be reconstructed from a later snapshot. The idle watchdog triggers after 45 seconds without a message. Logs are JSON on stderr. Monitor poll_error, stream_gap, rejected, free disk space, and age of each market's latest observation. Use one process per watchlist. A process supervisor should restart a failed process, including when startup discovery fails.

## Research exports

```sh
node collector.mjs export levels > levels.ndjson
node collector.mjs export stats > stats.ndjson
node collector.mjs export terms > terms.ndjson
node collector.mjs export observations > observations.ndjson
```

Each line is one JSON object, readable with pandas.read_json(path, lines=True). For exact decimal arithmetic, read the original raw JSON with a decimal-aware parser. SQLite views are conveniences. Numeric JSON literals can become floating point in derived views.

| Dataset | Meaning |
| --- | --- |
| observations | Append-only source responses and operational events. Raw holds the original response text or event details. Venue and slug identify the instrument. ID breaks receipt-time ties. |
| levels | Snapshot ID, bid or offer, contract price in USD and displayed quantity in contracts. Group by snapshot before calculating depth or spread. |
| stats | Last traded price, exchange-reported shares traded and open interest. Shares traded is a reported aggregate. Summing consecutive samples double-counts it. |
| terms | Point-in-time market question, description, rules and resolution source when present. The observed MLS market includes its settlement conditions in description and references a product terms PDF via contractTermsUrl in raw metadata. Review linked terms before matching contracts. |

Use received (UTC, millisecond resolution) for information available to a simulation. Exchange time preserves source timestamp precision where provided. Empty fields mean unavailable. Replay books as independent snapshots, filter by transport, and exclude outages. Trade notifications are observations and may replay after reconnect. Prices and quoted size alone do not demonstrate executable arbitrage. Fee schedules, queue position, realized fills, settlement equivalence and execution delay remain future research inputs.

## Verification and operational status

The verify command saves metadata, a book, a separately requested BBO, a second book and a comparison. A match requires both books to agree with the BBO on prices and at least one side to have positive size. Inspect the per-market reports. A fetch or processing error on any selected market fails the run. A run with zero matching books also fails. A moving quote can make a healthy feed inconclusive. This check does not validate fillability, all book levels or sequence continuity.

On 2026-11-29, browser requests to the public book and BBO endpoints for tec-mls-winner-2026-11-07-vwh independently showed bid 0.3200, ask 0.3420, last trade 0.3070, shares traded 4916375.0000 and open interest 122285.0000. Top displayed size was 2.0000 contracts on each side. The book transactTime was 2026-11-29T21:38:08.536790272Z. The BBO lastPriceSample.ts was 2026-11-29T21:39:45.562656893Z. These were separate requests. This is a field-level check on one market. Local Node live verification stopped at DNS ENOTFOUND. Authenticated streaming and continuous production collection remain unverified. The first GitHub Actions run matched two markets and received HTTP 429 on three others. The public client now spaces requests, retries HTTP 429 and server errors, and honors Retry-After. Six offline tests cover precision, empty books, rejection, persistence, signing and rate-limit recovery. Successful CI runs attach a seven-day market-data-sample artifact containing the SQLite database and all four NDJSON exports. For the exact market list and comparison outcomes, open the public exchange smoke check in the run log.

## Extension points

The collector owns HTTP discovery, watchlist sampling and verification. The stream module owns signed subscriptions. The store module owns SQLite and research views. For another venue, implement a reader with its own venue identifier and raw schema, then extend the views with explicit unit conversions. Strategies, backtesting and paper execution can consume recorded observations without credentials. An outcome mapping across venues needs independently reviewed settlement provisions and side orientation.

Official US references: [markets](https://docs.polymarket.us/api-reference/markets/get-markets), [market metadata](https://docs.polymarket.us/api-reference/markets/get-market-by-slug), [book](https://docs.polymarket.us/api-reference/markets/get-market-book), [BBO](https://docs.polymarket.us/api-reference/markets/get-market-bbo), [stream](https://docs.polymarket.us/api-reference/websocket/markets), [authentication](https://docs.polymarket.us/api-reference/authentication).
