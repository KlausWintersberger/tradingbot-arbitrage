# Phase 2 decision report | November 29, 2026

**Recommendation: pause execution development for the standard NBA full-game winner pairing.** Both contracts can pay a venue-specific fair value after cancellation. Neither binds the two amounts together. Faster software cannot guarantee the ordinary $1 combined payout in that case. The 32-game recording also contained no one-contract price gap before fees. Real capital at risk was $0 throughout.

## 1. Scope and settlement decision

The collector matched official NBA team identities and scheduled UTC tipoffs. Across 32 fixtures, each Polymarket US (PM) game had one two-sided listing and Kalshi had two team-specific listings. All 64 distinct cross-platform pairs linked the same two product families. The instrument export preserves the exact listing text and official product URL for each version.

The Polymarket US AEC amendment filed March 26, 2026, Attachment A, allows the exchange to “settle Contracts at last fair market prices” after cancellation. Kalshi's BASKETBALLGAMEWIN payout criteria specify “the last fair price as determined by the Exchange in its sole discretion”. Trading opposite teams does not reconcile two independent valuations. No human approval can override these product exclusions in the simulator. The direct PM listing PDF could not be verified byte-for-byte against the filed attachment. The sampled listing text independently supplies the two-day fair-price clause. [Filed PM terms](https://www.cftc.gov/filings/orgrules/rules03272642602.pdf) · [DCM notices](https://www.polymarketexchange.com/notices.html) · [PM product link on listings](https://www.polymarketexchange.com/files/product-terms/AEC.pdf) · [Kalshi product terms, pp. 2–5](https://assets.kalshi.com/contract_terms/BASKETBALLGAMEWIN.pdf)

| Scenario | Polymarket US | Kalshi | Consequence for paired positions |
| --- | --- | --- | --- |
| Completed game, including overtime | Sampled full-game listing includes overtime and uses the governing body's winner. | Full game includes regulation and overtime. | Opposite teams pay $1 in total on an ordinary winner. |
| Cancellation before tipoff | AEC permits fair value or extension when there is no rescheduling before expiry. | Cancellation without rescheduled commencement within 48 hours permits its own fair price. | A common fair value or common settlement date is unsecured. |
| Postponement | Sampled listings specify fair value outside two days. The general filing also describes a two-week provision and outcome review. | Start within 48 hours preserves official-result settlement. Longer delays can trigger fair value. | Similar deadlines do not link valuation methods. |
| Suspension or early termination | An official winner can settle the contract. An unresolved game unresumed by expiry follows cancellation rules. | If not scheduled to resume within 48 hours, official record applies after 48 NBA minutes or an official league result, otherwise fair value. | Stoppage time, official status and decision deadlines can matter. |
| Withdrawal and forfeit | Pre-event withdrawal/walkover uses fair value. A formally awarded forfeit names the winner. Classification can overlap. | Before gameplay a formal forfeit uses fair value. After gameplay the official winner governs full-game markets. | A pregame forfeit cannot be certified as a common binary result. |
| Void, missing results or tie | No-contest permits fair value or review. A tie with no winner pays $0.50. | Unavailable results after 48 hours can lead to fair value. Tie treatment depends on whether a tie strike exists. | No common void/refund promise was identified. |

The rejection extends to other pairs governed by these same discretionary provisions. It establishes nothing about a future bespoke listing with materially different binding terms. The source archive in SQLite stores listing text and document URLs. Before approving a new product, archive its versioned PDFs and confirm every permitted joint payout, including any rulebook overrides. [PM AEC, Payout Criterion and Settlement](https://www.cftc.gov/filings/orgrules/rules03272642602.pdf) · [Kalshi BASKETBALLGAMEWIN, Payout Criterion](https://assets.kalshi.com/contract_terms/BASKETBALLGAMEWIN.pdf)

### Size of the exposure

For equal quantities `q`, let `C` denote combined acquisition cost including gross fees. Ordinary-result net equals `q − C`. If each leg may pay an independently determined amount between $0 and $1, total net has the conservative outer bounds `−C` and `2q − C`. The observed contracts do not establish that the two endpoints would be selected together. No frequency or expected loss for exceptional settlements was estimated.

The least expensive observed one-contract pair in the broad campaign cost $1.0000 before fees, plus $0.0221 in modeled fees. Ordinary-result net was **−$0.0221** and the zero-joint-payout stress was **−$1.0221**. Applying the estimated $0.0070 PM rebate still gave **−$0.0151**, also the best rebate-adjusted ordinary result across the campaign. This was the PM NO and Kalshi NO on the New Orleans ticker for the December 2 Lakers–Pelicans game. The corresponding native IDs, sides, UTC timestamp and freshness rejection are in **exposure.csv**. No order was placed.

## 2. Live collection and accuracy

November 29 public production captures used only official US venue endpoints. Each sweep selected the nearest upcoming fixture identities up to its configured limit and requested the available listings from each venue. A fixture can be recorded even if only one venue lists it. The broad run requested up to 50 fixtures over 96 hours and found 32. Timing runs deliberately capped at 12 games to repeat the same workload around the optimization.

| Measure | Broad campaign | Timing before change | Timing after change |
| --- | ---: | ---: | ---: |
| Sweeps / games observed | 18 / 32 | 8 / 12 | 8 / 12 |
| First-to-last book receipt, seconds | 483.446 | 105.159 | 105.252 |
| PM / Kalshi snapshots | 576 / 1,152 | 96 / 192 | 96 / 192 |
| Raw-to-normalized levels verified | 100,021 | 21,940 | 18,414 |
| Separate quote reads agreeing on bid and ask | 96 / 96 | 71 / 72 | 72 / 72 |
| Distinct pairs passing settlement / tested | 0 / 64 | 0 / 24 | 0 / 24 |
| One-contract game/direction price gaps | 0 | 0 | 0 |
| Eligible episodes / attempts / full fills | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |

The three recordings comprise 2,304 observations and 140,375 verified levels. The timing cohorts repeat fixtures from the broad cohort. The broad tape predates per-fixture release timestamps. Its stateful replay uses a conservative sweep-end availability estimate. Game-level displayed price-gap research separately compares near-simultaneous raw receipts. Database integrity, raw binary complements and all normalized sizes and prices were checked by an independent audit implementation. For the one disagreement, Detroit's Kalshi YES bid/ask changed from $0.60/$0.61 in the book to $0.59/$0.60 in the independent read 285 ms later. Those requests cannot resolve whether the origin changed or one endpoint lagged. The broad tape had zero collector issue rows. Outages between polls are unobservable. [Broad capture and logs](https://github.com/KlausWintersberger/tradingbot-arbitrage/actions/runs/46319680944) · [Timing before](https://github.com/KlausWintersberger/tradingbot-arbitrage/actions/runs/46320329109) · [Timing after](https://github.com/KlausWintersberger/tradingbot-arbitrage/actions/runs/46321365736)

### Freshness findings

- **Polymarket US.** Its public book schema identifies `marketData.transactTime` as a date-time. It provides no documented guarantee of publication cadence or a precise definition of which engine event advances it. A separate last-trade timestamp was present in 522 broad snapshots. Their median separation was about 103 minutes. The two fields measure different things in the observed data. [PM US book schema](https://docs.polymarket.us/api-reference/markets/get-market-book)
- **Caching is observable.** All 576 broad PM responses advertised 30-second public cache eligibility. Of these, 563 were marked HIT and 13 EXPIRED. Only 130 had an explicit HTTP Age, with median 24 s and p99 29 s. An absent Age stays unknown. In the earlier ten-book sample, nine had positive Age and the median source-age remainder after subtracting the available positive header ages was 4.195 s. That remainder is not a one-way latency measurement. [HTTP cache Age semantics](https://www.rfc-editor.org/rfc/rfc9111#section-5.1)
- **Unchanged depth also occurs.** Of 544 successive within-market PM comparisons, 322 repeated full depth. Of those repeats, 286 repeated the source timestamp and 36 advanced it. Another 222 changed depth. No changed depth shared its preceding source time. Across all broad PM reads, receipt minus source time was 40.768 / 269.103 / 587.490 seconds at p50/p95/p99. Only 4 of 576 passed the ingest freshness checks. An older timestamp alone cannot identify changes missed between reads.
- **Kalshi.** All 1,152 public books passed transport/shape checks. None had an exchange book timestamp. Of 1,088 within-market comparisons, 685 changed and 403 repeated. The 64 separate top-of-book checks all agreed. This validates arithmetic and some observed changes. It cannot date each individual snapshot at origin. Strict paper eligibility now excludes these unstamped REST payloads. The 1,152 broad paired assessments yielded zero jointly source-fresh observations. [Kalshi public book](https://docs.kalshi.com/api-reference/market/get-market-orderbook)
- **WebSockets.** The production unauthenticated upgrades returned HTTP 401 at both venues, twice. In the first timed check the responses took 40 ms at PM and 48 ms at Kalshi. No authorized credentials were available, so production feed latency, continuity and a contemporaneous REST-vs-stream comparison remain unmeasured. The signed local integration test verifies subscriptions and sequence-gap recovery. Kalshi deltas use the documented change-recorded `msg.ts_ms` when available. Network queue sending time alone is insufficient. The three-second eligibility threshold stays in force. For a future simultaneous authorized recording, compare_feeds.py exports market-by-market full-depth and best-price agreement, excluding interruptions, stale stream observations and frames during a REST request. [PM US stream](https://docs.polymarket.us/api-reference/websocket/markets) · [Kalshi update schema](https://docs.kalshi.com/websockets/orderbook-updates)

## 3. Performance and engineering changes

The following empirical quantiles are from the **post-change GitHub Linux recording**, rounded. There were 96 per-fixture probes, 96 PM and 192 Kalshi requests, and 500 controlled iterations per replay metric. HTTP timings include the trip to receive the complete response. CPU is process time as a percentage of one core. The probe uses the same matching and paper-decision functions after durability and records rejected decisions. No positive live decision existed to time. The optional console watcher's polling and real exchange order acknowledgements are outside this measurement.

| Operation | Unit | Median | p95 | p99 |
| --- | --- | ---: | ---: | ---: |
| PM request to complete body | ms | 23.529 | 52.968 | 69.244 |
| Kalshi request to complete body | ms | 29.524 | 51.230 | 70.129 |
| PM JSON decode / book normalization | ms | 0.076 / 0.187 | 0.107 / 0.245 | 0.121 / 0.253 |
| Kalshi JSON decode / book normalization | ms | 0.056 / 0.279 | 0.089 / 0.384 | 0.105 / 0.421 |
| SQLite first durable per-game write | ms | 1.703 | 2.084 | 5.499 |
| First book request to guarded decision | ms | 593.5 | 608.75 | 622.2 |
| Last book receipt to guarded decision | ms | 3 | 4 | 7 |
| Local guarded decision computation | ms | 0.068 | 0.092 | 0.095 |
| Collector CPU | % of one core | 1.62 | 1.83 | 1.89 |
| Collector resident memory | MiB | 35.49 | 36.37 | 36.37 |
| Fixture matching, controlled tape | ms | 0.0075 | 0.0086 | 0.0122 |
| Rule review, controlled tape | ms | 0.054 | 0.066 | 0.093 |
| Kalshi WS snapshot reconstruction, replay | ms | 0.596 | 0.619 | 0.688 |
| Kalshi WS single delta reconstruction, replay | ms | 0.269 | 0.295 | 0.389 |
| Fee and depth sizing, synthetic favorable pair | ms | 0.421 | 0.439 | 0.517 |
| Full favorable paper decision, synthetic | ms | 0.508 | 0.535 | 0.611 |

**Two changes had measured effects.** Removing redundant level processing reduced identical-input median Kalshi normalization from 0.456 to 0.256 ms in the final hosted replay. Independent quote verification now runs after per-game publication and the guarded decision. Receipt-to-decision p95 fell from **306 to 4 ms**, with p99 falling from **308 to 7 ms**. First request-to-decision p95 fell from **1,203 to 609 ms**. The two production recordings include natural variation in network and host load. Venue pacing and successive book reads still dominate end-to-end time. A compiled rewrite has no demonstrated benefit for the strategy's binding constraints.

Each fixture now commits on arrival and has a durable release watermark. A restart retains committed fixtures and publishes an interrupted durable group at recovery time, when its old prices normally fail freshness. Raw payloads, selected cache headers, monotonic request timings, independent quotes, errors and scoped stream watchlists are retained. The unattended supervisor restarts exited collectors with backoff and rotates its logs. Game/direction grouping consolidates mirrored listings and repeated sightings. Only a witnessed closure on both routes starts a distinct later opportunity. Blind intervals can conceal closures, and no statistic here establishes independent trials.

## 4. Simulator audit and stress tests

The paper engine walks displayed depth, enforces venue-specific balances and limit prices, reserves each leg independently, and holds acquired cost through verified settlement. It can fill either leg alone. The first qualifying post-arrival request with invalid data fails that leg immediately. Replay respects publication time, order deadlines and when a settlement was entered. Reporting now includes peak reserved capital, peak inventory cost and incomplete-attempt rates.

PM's dated API program charges coefficient 0.0695 and advertises a 70% rebate for eligible straight taker trades. The ledger reserves and charges gross fees. Research exports show an explicit rebate sensitivity, without crediting unobserved cash. For Kalshi the supported taker coefficient is 0.07 times the event multiplier, falling back to series settings. Missing metadata or an unsupported override blocks eligible sizing. All observed rates were PM 0.0695 and Kalshi 0.07. Aggregate levels hide individual fill fragmentation and the resulting rounding. [PM fee and rebate program](https://docs.polymarket.us/fees) · [Kalshi event metadata](https://docs.kalshi.com/api-reference/events/get-event) · [Kalshi fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf)

**Controlled stress results** used invented compatible contracts, $100 split equally and an observed later synthetic book. They exercise paths that real NBA contracts could never reach in these captures. The illustrative settlement paid PM YES $0 and Kalshi YES $1.

| Assumption | Simulated PM / K fill | Acquired cost incl. fees | Realized pair P&L |
| --- | ---: | ---: | ---: |
| 200 ms delay, full displayed depth, standard fees | 10 / 10 | $8.3380 | +$1.6620 |
| Same books, 1.5× fee multiplier | 10 / 10 | $8.5020 | +$1.4980 |
| 50% displayed depth, Kalshi rejects | 5 / 0 | $2.0800 | −$2.0800 |
| Both venues reject | 0 / 0 | $0 | No position |
| 5,000 ms delay, no subsequent eligible observation | 0 / 0 | $0 | No position |

**Measured strategy results.** On the broad live tape, all eight combinations of $100/$200 starting paper capital, 500/1,500 ms delay and 1×/1.5× fees produced zero executable episodes, attempts, fills, locked capital, drawdown and realized P&L. The same result held under joint half-depth/Kalshi-rejection stress. Execution success and failure rates, holding time, average margin and opportunity-duration quantiles are undefined with these denominators. The research partner can inspect individual games, rejection counts, displayed costs, risk bounds and freshness without inventing fills.

Remaining unmeasured quantities include production stream loss, true one-way latency, intervening book updates, queue competition, account-specific credit timing, actual fill probability and exceptional-outcome settlement frequencies. The model permits at most one attempt per game per scenario and uses the first suitable observation after simulated latency. Captured depth can disappear between observations. The tape is too short to bound the seasonal frequency of pricing gaps or support a profitability estimate. Reopen execution research only if a material terms change guarantees the minimum payout, then require fresh two-venue depth and repeated independent net-positive observations. If prioritizing another market later, screen its binding payout rules before collecting execution benchmarks. No strategy pivot was implemented.

## 5. Verification and reproducibility

All **36 tests passed on Windows and Linux** in the final software suite. Both ran the signed local WebSocket integration test. The restricted local Windows session passed 35 and skipped that loopback case. Coverage includes fee overrides, source staleness, rule-template rejection, partial and zero fills, adverse repricing, expiry, cash reservation, settlement timing, independent episode grouping, unpublished/restarted batches and delayed verification. The independent depth audit passed on all three actual recordings. A separate Windows process smoke test verified an exclusive supervisor lock, restart after a child exited with code 7 and shutdown after the restarted child. The archived recordings produced 2,304 explicit no-coverage rows when run through the simultaneous feed comparator. [Both test logs](https://github.com/KlausWintersberger/tradingbot-arbitrage/actions/runs/46322018731)

GitHub's source artifacts can expire. The three SQLite databases and full CSV exports are also available in the local research packet. Their original downloadable artifact SHA-256 digests were:

| GitHub artifact | SHA-256 |
| --- | --- |
| Broad campaign | e1da609d79b6e9408a9c868c02179513d101084094608a513f056f3df7cb574c |
| First timing run | cc451c03f5dd8a2aa9736f27528acfc5d95cba7a63a3f52f66a379360146ea38 |
| Optimized timing run | 4c17618a92078414bef48e615de7571c775b9a460c6cefc249e6028743701dda |

### On the prepared Windows PC

Open PowerShell. The first commands test the software and reproduce the stored campaign. The benchmark command regenerates live quantiles from saved instrumentation and measures local replay speed. The archived Linux benchmark stays in the packet.

~~~powershell
cd "$env:USERPROFILE\Documents\Codex\2026-11-29\new-chat\tradingbot-arbitrage"
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe audit.py --db phase2-campaign.sqlite
.\.venv\Scripts\python.exe nba.py --db phase2-campaign.sqlite analyze --grid --out exports/phase2-campaign
.\.venv\Scripts\python.exe study.py --db phase2-campaign.sqlite --out exports/phase2-campaign
.\.venv\Scripts\python.exe bench.py --db phase2-optimized.sqlite --out exports/local-benchmark
explorer .\exports\phase2-campaign
~~~

To start an unattended public recording, run the next command and keep the PC awake. To stop it, press **Ctrl+C** in that terminal. The same command resumes the same database. It cannot recover a period during which the PC was asleep.

~~~powershell
.\.venv\Scripts\python.exe run_research.py
~~~

Monitor in a second PowerShell in the same folder. To analyze this recording, replace **phase2-campaign.sqlite** above with **nba-live.sqlite** and select a separate export directory.

~~~powershell
.\.venv\Scripts\python.exe nba.py --db nba-live.sqlite status
Get-Content .\nba-live.sqlite.log -Tail 15 -Wait
~~~

On a new PC, clone the GitHub repository, enter the checkout, run **py -3.13 -m venv .venv**, then **.\.venv\Scripts\python.exe -m pip install -r requirements-stream.txt** for the full test suite and optional sockets. Extract the research packet into the project if reproducing the historical data. Normal public collection has no third-party Python dependencies. The README describes the optional **run_research.py --stream** for existing authorized market-data access. [README](README.md) · [Definitions and joins](DATA.md)
