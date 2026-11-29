# Research data dictionary

## Phase 2 research tables

Use **nba.py analyze** for listing-level matching, signals, paper executions and balances. Run **study.py** into the same directory for the six game, freshness and risk tables below. Run **bench.py** for performance. Their shared keys are native market IDs, the canonical team pair and scheduled tipoff in UTC Unix milliseconds. Blank rates and quantiles represent an empty denominator. Percentile interpolation uses the fractional index `(n-1)*p` in the sorted data.

| Output | Columns | Definition |
| --- | --- | --- |
| games.csv | teams, start, pm_listings, kalshi_listings | Alphabetically sorted team codes, scheduled tipoff, distinct market IDs per venue. Coverage includes fixtures observed by the configured collector. |
| games.csv | pairs, reviewed_pairs, assessment_groups, reasons | Distinct PM/K listing combinations checked, count approved at least once, groups observed for the game, unique settlement decisions. |
| coverage.csv | distinct_games, matched_games, distinct_pairs, ever_reviewed, rejected_all_observations, rejection_rate | Observed fixture count, fixtures with a pairing, distinct listing pairs, pairs approved at least once, pairs never approved, never-approved fraction of distinct pairs. |
| coverage.csv | overlap_assessments, jointly_fresh_assessments, gap_runs, gap_sightings, best_normal_net_after_rebate | Repeated paired observations, count jointly fresh at the later receipt, game/direction episodes, total grouped observations inside those episodes, maximum one-contract ordinary-result net over supported rebate comparisons in dollars. |
| gap_runs.csv | teams, start, pm_team, first_ms, last_ms, span_ms, last_gap_ms | Fixture, team bought on PM, first and last sighting times, their difference, maximum time between consecutive sightings. One observation has zero span. |
| gap_runs.csv | sightings, first_pm, first_kalshi, first_cost, first_fees, cash_at_risk_if_zero_payout | Count of qualifying game/direction observations, first lowest-cost route's two market IDs, acquisition cost for one whole pair, calculated total fees and loss magnitude at zero joint payout. |
| gap_runs.csv | fresh_sightings, closed | Sightings with at least one jointly fresh route. True if both mirrored Kalshi routes were observed with sufficient depth and the gap gone. A missing feed cannot establish closure. |
| exposure.csv | pm, kalshi, pm_side, k_side, at_ms | Market IDs, purchased sides and observation time for the smallest one-contract gross-fee outlay seen on each route and direction. |
| exposure.csv | cost, fees, outlay, normal_net, independent_floor_net | Sum of depth-walked buy prices, modeled gross fees, their sum, ordinary complementary payout less outlay, and zero joint payout less outlay. The floor is an outer sensitivity bound. |
| exposure.csv | pm_rebate_estimate, normal_net_after_rebate, joint_fresh, settlement | Estimated PM rebate under the dated program, normal net if collected in full, freshness of both books at the later receipt, and rule-review result. |
| feed_quality.csv | venue, books, valid, decision_fresh_at_receipt, missing_exchange_time, age_header_unknown | Venue, observations, ingestion passes, quotes independently fresh at their own receipt, missing source timestamps and REST observations missing an explicit Age header. |
| feed_quality.csv | repeat_depth, changed_depth, repeat_exchange_time, changed_depth_same_timestamp, quote_checks, quote_matches | Same or changed normalized depth since the previous sighting of that instrument, repeated known source times, changed depths sharing a timestamp, independent best-quote checks and exact agreements. Initial sightings have no predecessor. |
| distributions.csv | venue, variable, n, p50, p95, p99 | Venue or both, measured variable, count, median, 95th and 99th percentiles. Variables are HTTP round trip, source age and independent quote delay in ms, explicit HTTP Age in seconds and observed opportunity span in ms. |
| benchmarks.csv | mode, metric, unit, n, p50, p95, p99 | Recorded live or controlled replay, operation, ms/one-core CPU percent/resident MiB, sample count and quantiles. Re-running locally preserves live rows but remeasures replay on the current PC. |
| transport_comparison.csv | venue, market, book_id, rest_sent_ms, rest_received_ms, rest_valid | Same-venue listing and REST book ID, request/receipt UTC milliseconds, recorded ingest validity. |
| transport_comparison.csv | stream_received_ms, stream_source_time, receipt_gap_ms, comparison | Latest uninterrupted pushed observation known by REST completion, its exchange timestamp, REST receipt minus stream receipt in ms, and reason why comparison is possible or excluded. |
| transport_comparison.csv | best_prices_agree, full_depth_agrees | Equality of both best ask prices and equality of every normalized side, price and quantity. Only populated for a fresh stream observation preceding the REST request, with no intervening market frame or connection reset. |
| handshakes.csv | venue, http_status, result, elapsed_ms | Optional production connection check, HTTP status when available, connection or exception category, and wall duration. No authentication or subscription is sent by this test. |
| books.csv | http | JSON of selected response headers actually supplied, monotonic round-trip and JSON decode times. Absence of Age in this object means unknown. The legacy age field defaults to zero. Original exchange payload is separate. |
| metrics.csv | depth_factor, drop_leg, peak_locked, peak_utilization, peak_open_cost, incomplete_rate | Fraction of displayed depth available on arrival, venue forced to reject, peak reserved plus invested dollars, peak fraction of initial capital committed, largest sampled acquired cost including fees still at risk, and partial/failed fraction of completed attempts. |

**batches** links the fixture key to its originating sweep, release watermark, first durable transaction time, process CPU and resident memory. A group interrupted before publication stays outside replay until the collector restarts and timestamps its release. **probes** records a stateless guarded decision per fixture, with the number of listing pairs evaluated and elapsed processing, first request-to-decision and last receipt-to-decision milliseconds. **watchlist** limits subscriptions to current market definitions until their expiry. **books.body** includes per-book processing time where instrumented. Legacy tapes can lack these fields.

For price-gap frequency use **gap_runs.csv**. A qualifying sighting requires at least one whole contract on both asks at a combined price below one dollar and both local receipts within three seconds. It may fail fee, settlement or source-age checks. Routes representing the same game and PM team count once per group. A new episode requires an observed closure. A long blind interval can conceal several episodes, so independence and continuous duration remain unobserved. **signals.csv** retains the finer listing-level series for inspection.

The recorder stores market observations in SQLite. The analyzer opens one consistent read transaction, replays the selected transport and writes UTF-8 CSV files. Prices, payout amounts, costs and fees use US dollars. Quantities count contracts and may be fractional. Ratios are fractions (0.02 means 2%). Empty CSV cells represent missing or inapplicable data. JSON columns retain decimal values as strings when supplied as fixed-point text. Keep exports from different recordings and transports in separate directories.

## Instruments, observations and depth

| File | Column | Meaning |
| --- | --- | --- |
| instruments | ref | SHA-256 key of this exact instrument definition including discovery metadata. One contract can have multiple historical versions. |
| instruments | venue, market | PM or K and its native market slug or ticker. Use both to identify a listing. |
| instruments | event, game | Native event ID/ticker and native fixture ID or Kalshi milestone ID. IDs differ between venues. |
| instruments | yes, no | Canonical NBA team receiving the corresponding normal winning payout. |
| instruments | start | Scheduled tipoff, UTC Unix milliseconds. |
| instruments | status | Market state seen during discovery. |
| instruments | terms, rule_hash | JSON list of market-specific settlement text and official product-document URL, and SHA-256 of that list. Hashing a URL does not verify the current linked PDF bytes. |
| instruments | rate | Standard API taker coefficient used in the replay. Null for an unrecognized or expired schedule. |
| instruments | volume, raw | Reported Kalshi market volume at discovery, and vendor metadata used to define this instrument. PM book volume appears on observations. |
| books | id, ref | Observation ID in the selected transport, and foreign key to instruments.ref. |
| books | cycle | Unique REST fixture batch key in Unix ms (sweep key on legacy tapes), or stream record ID for the WebSocket export. Keep transports in distinct export directories. |
| books | sent, received | Local Unix ms when the REST request began and response finished. Both equal local frame receipt for pushed updates. |
| books | exchange | Source-supplied time in ISO 8601. Kalshi public REST snapshots omit this field. A stream uses its source event timestamp when supplied. Kalshi network queue time alone cannot establish book freshness. |
| books | age | HTTP Age header in seconds, default zero if absent. Empty for streams. |
| books | valid | Open, pregame, uncrossed snapshot passing transport freshness checks. A valid snapshot can still be empty on a side. |
| books | status, volume | Observed market state and exchange-reported traded quantity. Kalshi REST takes these from the latest discovery. PM takes sharesTraded from market statistics. Interpret venue totals separately. |
| books | quote_check | Optional separate quote read with local receipt ms, bid, ask and boolean match. A failed check can instead contain match and error. New recordings retain the raw check and its HTTP timing when available. Verification runs first and every configured number of sweeps thereafter. |
| books | raw | Vendor book payload or original WebSocket snapshot/delta frame. |
| depth | book_id | Join to books.id within the same export. |
| depth | side, price, qty | YES/NO buy side, executable displayed ask per contract, and displayed quantity at that level. |
| depth | bid_side, bid_price | The same liquidity expressed as a bid on the opposite side at one dollar minus price. Counting these columns as additional depth double-counts that liquidity. |

On Kalshi, buying YES takes resting NO bids at the complementary price. Polymarket US offers give YES asks directly and bids give NO asks by complement. A liquidity estimate at a chosen limit is the sum of qty over eligible levels. Use the same book ID and a single side. Both transports retain the complete depth **returned by the venue**. The REST tape contains snapshots separated by collection and network delays.

## Matching, signals and executions

| File | Column | Meaning |
| --- | --- | --- |
| matches | cycle, pm, kalshi | Observation group and corresponding native market IDs. A missing side means the site had no unique counterpart in that group. |
| matches | reason | Settlement decision or missing/ambiguous fixture explanation. A reviewed match can still have stale or uneconomic prices. |
| signals | pm, kalshi, pm_side, k_side | Native contract IDs and complementary sides to buy. Mirrored Kalshi listings can generate separate liquidity observations in one game. |
| signals | first_ms, last_ms | Local decision times of first and last observations in a continuous episode. Their difference is an observed span. The gap may have closed between observations. One sighting has duration zero. |
| signals | eligible, reason | Whether the base model found a fundable positive worst-case quote on fresh, reviewed books. Reason records review status and any stale-book flag. |
| signals | qty | At first observation, the tested paired size with greatest estimated worst-case dollars among affordable sizes. Ties favor smaller sizes. |
| signals | available_qty, executable_qty | Minimum of total displayed ask quantities on the two selected legs, and largest modeled positive worst-case whole quantity meeting depth, cash, review, freshness and scenario size limits. Eligibility describes a quote before latency. |
| signals | top_sum, cost | Sum of both best asks for one pair, and combined acquisition cost for qty after sweeping depth, excluding fees. |
| signals | fees, slippage | Estimated combined taker fees at consumed levels, and cost minus qty times top_sum. Fees are separate from slippage. |
| signals | gross, normal_net | Normal winner payout minus cost, before and after fees respectively. |
| signals | payout, net, roi | JSON map of total payout under each joint scenario, minimum payout less cost and fees, and that net divided by cost plus fees. Without a review the map includes a zero lower bound. |
| signals | limits, rates | Two-element JSON arrays in PM, Kalshi order. Highest ask used per leg and venue taker coefficients. |
| executions | pm, kalshi, pm_side, k_side | Attempted pair and order sides. |
| executions | decision_ms, observed_ms | Local decision and final attempt-assessment times. |
| executions | requested, pm_qty, k_qty | Intended size per leg and simulated filled quantities per venue. |
| executions | pm_cost, k_cost, pm_fee, k_fee | Simulated leg purchase costs before fees and modeled leg fees. |
| executions | pm_fill_ms, k_fill_ms | Receipt time of the later snapshot used to assess each leg. A zero-quantity book may have an assessment time. A timeout without a qualifying book has a blank time. |
| executions | unhedged, status | Absolute filled-quantity difference and full, partial, or failed. Equal partial fills can have zero unhedged quantity. |
| executions | settled_ms, holding_ms, pnl | Time final official values were entered, elapsed ms from first filled leg to recording of settlement, and realized proceeds less actual simulated cost and fees. Empty until settlement. |

Signals store entry-time economics and update last_ms for repeated observations. Recompute intra-episode prices from the book tape. A new episode starts after a gap over three seconds or a change of eligibility or rejection reason. Detected gaps require a paired sample inside the timing window and a best-ask sum below $1. A low displayed sum can be recorded even when stale source data or settlement uncertainty disqualifies it.

## Performance metrics and errors

| File | Column | Meaning |
| --- | --- | --- |
| metrics | capital, latency_ms, fee_multiplier | Total starting paper dollars divided equally between the venues, assumed delay to order arrival, and fee coefficient stress. |
| metrics | detected, executable | Counts of price-gap episodes and eligible episodes, including distinct quoted listings. |
| metrics | attempts, pending, full | Completed attempt decisions (including failures), attempts awaiting later observations at tape end, and attempts fully filled on both legs. |
| metrics | success_rate | Full divided by completed attempts. Undefined when attempts is zero. |
| metrics | settled, open_positions | Attempted pairs with verified settled P&L, and pairs with at least one fill awaiting resolution. |
| metrics | locked | Initial capital plus realized P&L minus spendable venue cash. Includes pending reservations and open position cost. |
| metrics | realized_pnl, return_on_capital | Total verified simulated settlement proceeds less costs and fees, and that sum divided by initial paper capital. |
| metrics | max_realized_drawdown | Largest peak-to-trough decline in cumulative realized dollars. |
| metrics | max_marked_drawdown | Largest sampled equity decline in dollars, including selling open positions at available bid depth after estimated fees. Missing or stale liquidation depth contributes zero value. |
| metrics | failure_losses | Sum of absolute realized losses on partial or failed attempts. This excludes opportunity cost and is not a causal estimate of losses versus hypothetical ideal fills. |
| metrics | average_duration_ms | Mean sampled episode duration over all detected gaps. Blank if none. |
| metrics | average_margin | Mean entry worst-case roi across eligible episodes. Blank if none. |
| issues | ms, stage, detail | Local Unix ms, collector stage or market ID, and error message. Socket interruption classes are also written to runtime logs. |

SQLite tables **instruments**, **books**, **stream_events**, **issues** and **resolutions** hold the source tape and human-entered evidence. Stream rows with a null instrument reference are connection boundaries. Their absence from the book export is intentional. Run replay with the same code version, database, review inputs, transport and CLI arguments to reproduce derived results. Set a distinct export path for every scenario series you retain.
