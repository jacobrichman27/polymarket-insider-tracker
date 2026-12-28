# Soak29 enrichment repair queue — 2026-12-28

**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-28 04:59 UTC  
**Featured-code pin:** `b.v28` on `main` `078e445`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v28`; 5,718 `b.v28` rows  
**Featuring pin:** `b.v3` / $2,000  
**Enrichment budget:** `b.v2`; concurrency 8; wall 180 s; RPC cap 64; hydrate 50 pages / 45 s; heavy hydrate 200 pages / 120 s; funding lookback 250,000 blocks  
**Soak:** soak29, `observed_at` 2026-12-27 19:44:10–2026-12-28 00:44:10 UTC  
**Cohorts:** soak-window fills n=775,383; soak-window eligible n=2,378 on 487 wallets; wallet rows written since the soak mark n=1,780; funding rows written since the soak mark n=2,548; pending `hydrate_upgrade` jobs n=2,269 on 273 wallets  
**Sampling rule:** `ORDER BY md5(observation_id || 'soak29-repair-queue')` for fills and `ORDER BY md5(proxy_wallet || 'soak29-repair-queue')` for funding wallets, first rows in each named stratum  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owners:** G-074 / G-075 / G-076, with G-071 / G-072 / G-073  
**Disposition:** register the repeated-hydrate, claim-order, and funding-scan gaps and queue their repairs. Do not implement producers, rematerialize scratch, or re-enrich stored soak stamps from this note. Do not start G-070, G-067, G-068, 008, Dune, or research. G-047–G-052 and G-069 stay Open. This note is not human validation.

This note records the soak29 findings and the repair order the owner
accepted for the gap register and roadmap. CodeGraph was unavailable;
source search used `rg`.

## Soak outcome

Soak29 finished cleanly with 0 gap events, 0 deadlocks, and 0 `ERROR`
log lines. Eligible arrivals were about 476 per hour, against 272 per
hour in soak28. Of 2,378 soak-window eligible insert jobs, 2,307
completed, 65 were pending, and 6 were running at stop. The leftovers
were observed from 00:32 UTC onward. Insert jobs averaged 38.6 s of work
and 183 s of waiting, with a maximum wait of 668 s. All 1,780 wallet
rows written since the soak mark store `event_horizon_at`.

## Four checks

**Contract.** `Data.md` asks for one budgeted lifetime hydrate on a
wallet's first featured sight, later fills combined with archive fills,
a wall-clock and hydrate time cap, regime-upgrade backfill for fills
whose market is classified late, and Transfer-log funding on cache miss
or featured top-up refresh. The producers below depart from those rules.

**Census.** See each finding.

**Unbiased sample.** See each finding.

**Disposition.** Register G-074, G-075, and G-076. Register the earlier
local findings G-071, G-072, and G-073. Repair order: G-074 with G-075,
then G-072 and G-071, then the funding token check and G-076 alongside
G-070, then G-073.

## G-074 Repeated wallet hydrate

### Problem

A truncated partial wallet row blocks reuse, so every later featured
fill of that wallet walks the history again and queues another
`hydrate_upgrade`. Upgrades are queued for wallets that cannot finish
within the heavy cap.

### Census

| Measure | Value |
| --- | ---: |
| Partial wallet rows written since the soak mark | 1,452 on 194 wallets |
| Insert worker-hours on partial hydrate | 18.6 of 24.8 |
| Mean insert duration, partial / hit | 60.6 s / 18.3 s |
| `hydrate_upgrade` jobs completed | 266, mean 154 s |
| Upgrade walks that wrote a new wallet row | 252 |
| Those walks that became `hit` / `partial` / `failed` | 30 / 210 / 12 |
| Upgrade walks on wallets above 199,000 fills | 191 partial, 0 hit, 23 wallets |
| Pending `hydrate_upgrade` jobs | 2,269 on 273 wallets |
| Pending jobs for wallets above 199,000 fills | 1,636 on 94 wallets |
| Most pending jobs on one wallet | 250 |
| Failed hydrate walks since the soak mark | 13, all `ConnectError` |

`user_stats.all_time_pnl.trade_count` matched the walked fill count on
171 soak29 hits: median ratio 1.0, p10 0.99, p90 1.0. Of the 19 partial
upgrade walks on wallets at or below 199,000 fills, most ran out of
pages while fetching closed positions.

### Root cause

1. `hydrate_dim_blocks_reuse` refuses every truncated partial, and
   `_enqueue_hydrate_upgrade_if_truncated` queues one upgrade per fill.
2. `stats_trades_hint` reads `user_stats.trades`, which is not the fill
   count, and `page_budget_for_stats` assumes 100 rows per trade page.
   Trade pages hold 1,000 rows. Closed-position pages hold 100 rows and
   share the same page budget.
3. Hydrate and wall time caps are checked only before an arm starts.
4. Each upgrade starts again from the first page.
5. `build_http_hydrate_fetcher()` is called without a client, so each
   page opens a new connection. One transport error restarts the whole
   walk, and a second error stores `failed` with a covering horizon.

### Earlier attempts

| Attempt | Result |
| --- | --- |
| Budget raised from 25 pages / 15 s to 50 pages / 45 s | Hit share rose modestly |
| S-029 re-walk of truncated partials | Partials were no longer frozen, and every later fill re-walked |
| Selective heavy 200 pages / 120 s | More hits; stalled the queue in soak11 |
| Heavy walks moved to `hydrate_upgrade` | Protected insert work; built an upgrade backlog |
| T047 decision not to raise pages for very large wallets | Those wallets stayed in the upgrade queue |

### Repair

1. Reuse a truncated partial on later fills of the same wallet.
2. Allow at most one upgrade per wallet, and refresh the other fills
   waiting on that wallet when it finishes.
3. Queue an upgrade only when `all_time_pnl.trade_count`, the real page
   sizes, and closed-position pages fit the heavy cap. Wallets that
   cannot fit stay `partial`.
4. Enforce hydrate and wall time caps during the walk.
5. Resume an upgrade from where the first walk stopped.
6. Share one HTTP client, retry the failed page with backoff, and keep
   the earlier partial when an upgrade fails.

Skipping the first walk for wallets far above the cap is not part of
this repair. It changes what a partial row contains and needs a separate
owner decision.

### Samples

`adbafa8da09a208ca858d0cdfb0afe7951661b37b270feacc39a427a6f341700`,
fill 2026-12-27 03:40:32 UTC, wallet `0x496121ba…de13`, pending upgrade
enqueued 03:44:05 UTC. That wallet has 250 pending upgrades and 223,595
fills. Its latest partial walked 49,000.

`9ca93c401c337dc9b11443c19619e89735009296ccba835429ef0c2cc8105ade`,
fill 2026-12-26 22:35:47 UTC, wallet `0xa3c2ec15…df3d`. 13 pending
upgrades, 1,001,971 fills, 49,000 walked.

## G-075 Enrichment claim order

### Problem

None of the 63 `regime_upgrade` jobs for soak-window fills started.
Those jobs are the first enrichment of fills whose market was classified
seconds after the trade.

### Census

| Measure | Value |
| --- | ---: |
| Soak-window `regime_upgrade` jobs started | 0 / 63 |
| Older `regime_upgrade` jobs completed, last finish 23:21 UTC | 212 |
| Of those, `b.v2` fills stored `below_notional` between $2,000 and $3,000 | 162 |
| Jobs started after 23:21 UTC | insert 574, hydrate 120, control 6, regime 0 |
| Pending `classifier_control` jobs at stop | 16 |

The 162 `below_notional` jobs were enqueued on 2026-12-26, before
backfill began using each fill's stored cutoff.

### Root cause

1. The claim order depends on whether eligible insert work is pending.
   When none is, the oldest job of any trigger wins, so free workers
   take long hydrate upgrades.
2. While eligible insert work is pending, the main order ranks
   `regime_upgrade` last.
3. The reserved slot prefers `regime_upgrade` only while seven eligible
   insert jobs are running.
4. The 120 s starvation jump takes the oldest lower-rank job overall.
5. Backfilled fills keep `featuring_reason=regime_unknown`, so they
   never rank as eligible.

### Earlier attempts

| Attempt | Result |
| --- | --- |
| S-023 eligible-first claim | Protected insert work; starved other triggers |
| Reserved lower-rank worker | Drained some backfill; hydrate upgrades held that worker |
| Reserved slot prefers regime over hydrate | Helped only while insert work filled the pool |
| 120 s starvation jump | Picks the oldest hydrate upgrade |

### Repair

1. Rank `regime_upgrade` as the first enrichment of a featured fill,
   directly after new eligible insert work.
2. Use one order at all times: eligible insert, regime upgrade, retry,
   classifier control, hydrate upgrade. Oldest-first applies within each
   group.
3. Run at most one hydrate upgrade at a time.
4. Give each group a guaranteed share so none waits indefinitely.
5. Retire queued jobs that no longer qualify under the current rules.

### Samples

`97cd01d5e930417a10e5c6a2daa8578f783e33671c1fa88e50e74edf8435602d`,
$4,542, fill 2026-12-27 20:45:07 UTC, `regime_unknown`, enqueued
20:45:15 UTC, still pending.

`29bd888213693b8f1e1e21c3ec599b72ec600db51be700c30fcbc76874ae7670`,
$26,070, fill 2026-12-27 20:00:07 UTC, `regime_unknown`, enqueued
20:00:17 UTC, still pending.

## G-076 Funding scan reliability

### Problem

Every funding row written since 2026-12-25 is a truncated partial with
no covered block range and no funder. Before that outage, completed
scans rarely found an external funder.

### Census

| Measure | Value |
| --- | ---: |
| Funding rows since 2026-12-25, all truncated partial | 5,438 |
| Funding rows since the soak mark | 2,548 on 565 wallets |
| Head-block `ClientConnectorError` log lines in soak29 | 2,553 |
| Funding rows 2026-12-12 to 2026-12-18 | 8 hit, 2,373 miss, 2 partial |
| 2026-12-18 rows with no USDC in window / protocol only | 197 / 100 of 308 |

The same head-block failure appears in every soak log from soak22
through soak29. The few soak29 eligible funding hits reuse rows from
2026-12-14 and 2026-12-18.

### Root cause

1. Transfer-log scans use the fallback public RPC through a host with no
   rate limit, retry, or failover.
2. The scan window is measured back from the latest block on that same
   host, then clipped to the fill's block.
3. A truncated partial blocks reuse, so the next fill scans again.
4. Each token scan is charged one RPC unit while issuing about 28
   `eth_getLogs` requests over 250,000 blocks.
5. `truncated` overrides `head_unresolved` in `exactness_reason`.
6. Only USDC.e and native USDC are scanned. pUSD is deferred under
   G-055. Whether that explains the misses is unconfirmed.

### Earlier attempts

| Attempt | Result |
| --- | --- |
| Lookback raised to 250,000 blocks; miss rescan | External funders stayed rare |
| Lower concurrency on Alchemy | Rate limits continued |
| Log scans moved to publicnode | Removed Alchemy rate limits; that host later failed |
| Failed chunks marked truncated | Honest status; retried on every later fill |
| soak14 decision to accept miss-heavy funding | Longer lookback and Dune deferred |

### Repair

1. Before adding scan capacity, check on a small wallet sample which
   collateral token those wallets receive. Fold the result into G-055.
2. Use a dedicated log provider with a shared rate limit, retries with
   backoff, and a circuit breaker. Choosing a paid provider needs owner
   approval.
3. Anchor the scan window on the fill's block.
4. Scan each wallet once and apply a cooldown after a failure.
5. Charge every log request to the budget and query all collateral
   tokens in one request.
6. Store the failure cause apart from `exactness_reason`.

### Samples

`0x2005d16a84ceefa912d4e380cd32e7ff827875ea`: 22 funding rows since the
soak mark. Latest 2026-12-28 00:39:12 UTC, `partial`, `truncated`, no
`covered_from_block`.

`0xf209101c6a67c98379fe9973935e37528266385c`: 1 funding row at
2026-12-27 21:40:06 UTC, `partial`, `truncated`, no `covered_from_block`.

## Covering joins on soak29

| Measure on soak-window eligible fills | Value |
| --- | ---: |
| Covering `hit` | 1,249 |
| Covering `hit` whose horizon is before the fill | 1,083 |
| Those with archive fills between the horizon and the fill | 1,039 |
| Latest-`known_at` covering horizon differs from the closest horizon | 929 |
| Chosen `hit`, closer `hit` | 206 on 34 wallets |
| Chosen `partial`, closer `hit` | 3 on 2 wallets |
| Chosen `hit`, closer `partial` | 13 on 6 wallets |
| Chosen `partial`, closer `partial` | 707 on 40 wallets |

The 13 cases where the closest row is `partial` show that closest
horizon alone can drop a usable `hit`. G-072 should choose the closest
covering `hit` when one exists, and otherwise the closest covering row.

`1471eb2bb3ef0238fe5b8cf6b0501699a64cb738050e8b9d215dc397dccc7494`,
fill 2026-12-27 20:55:14 UTC. The latest write is a partial with horizon
2026-12-13 22:17:13 UTC. A closer hit has horizon 2026-12-25 22:34:19
UTC and 43,312 trades.

`bda613bcf54d69237d9d99535023a5ca7f8d868c189ed28ff527236f50df0f60`,
fill 2026-12-27 23:19:55 UTC. The closest row is that fill's own partial
of 49,000 trades. A later upgrade of an older fill wrote a hit of 56,846
trades with horizon 2026-12-26 18:25:02 UTC.

## Soak acceptance checks

`scripts/monitor_soak_rpc.py` watches for `RPC_RATE_LIMIT` and does not
flag the funding head-block failure. Add fixed checks to the soak
launcher: before start, confirm the funding log provider answers and
report leftover queued jobs; after stop, report the oldest waiting job
in each group, the share of funding scans that completed, and walks per
wallet.

## Already-tracked findings

- G-054: soak29 dropped 80,807 monitor callbacks. With collect-priority
  on, the only active detector ignores trades under $1,000, and 5,356 of
  775,383 fills were at or above that. Filtering before the monitor
  queue would remove most of that traffic.
- G-068: 17 late combo-looking fills on 7 ids had no market at stop.
- G-047 / A-010: 71 eligible insert jobs were unfinished at stop.

## Still open

- G-071–G-076 are registered and not repaired.
- G-069 stays Open. The 1,780 new horizons are evidence for its close
  review.
- G-070 stays queued.
- Scratch `trade_features` not rematerialized (G-059).
- Stored soak stamps stay testing-only.
- G-047–G-052 stay Open.
