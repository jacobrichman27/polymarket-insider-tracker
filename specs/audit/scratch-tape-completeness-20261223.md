# Scratch tape completeness — collector downtime, gap ledger, `data_complete`

**Logged:** 2026-12-23  
**Owners:** G-066; related G-052 / G-054 / G-061 / G-062  
**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-23  
**Tape span:** 2026-11-27T14:44:50Z → 2026-12-18T22:29:49Z  
**Archive start:** 2026-11-27T14:44:57Z  
**Featured-code pin:** `b.v22`  
**Scratch `trade_features` pins:** mixed `b.v1`–`b.v20`  
**Live warehouse:** `polymarket_tracker` used only as a separate check  
**Sampling rule:** featured rows `ORDER BY md5(observation_id || trade_ts)`; featured one-token conditions `ORDER BY md5(condition_id)` first 8; soak-window markets named below

This note records the root-cause dive of the scratch tape holes found after
the pair-assist and single-leg / one-token inspections. Owner decision
2026-12-23: those development-soak holes are expected and are not a
concern. G-066 Closed on that decision. It does **not** backfill tape,
rematerialize scratch, re-decode receipts, close G-047–G-052 or G-065, or
authorize 008. This is an intermediate inspection, so a product-update
sample canvas is not required.

## Four checks

1. **Contract.** `Data.md` collection rule 1 stores every admitted
   all-participant observation. Rule 5 forbids global historical tape
   backfill. Rule 7 requires `data_complete` beside windowed features.
   Durable `ingest_gap_events` are the research ledger. `data_complete` is
   Core §9. A missing opposite API leg is a tape hole, not a pair-assist
   match failure.
2. **Census.** Tape `n=4,341,339`. Distinct `observation_id` `n=4,341,339`.
   Span hours `513`; hours with any tape `66`; empty hours `447`. Open
   `ingest_loss` gaps `41` (`restart-beyond-horizon` 34, `horizon-expired`
   7). `write_failure` rows `0`. Empty hours overlapping a named gap `278`;
   unmarked empty hours `169`, all from 2026-12-05 18:00 UTC through
   2026-12-12 19:00 UTC. Tape rows inside named gaps `86,672`. Featured
   rows inside named gaps `1,479 / 10,788`. `trade_features` snapshots
   storing `data_complete`: `0 / 30,260`. `src` has no `data_complete`
   producer.
3. **Unbiased sample.** Both featured single-leg transactions. Featured
   one-token conditions `ORDER BY md5(condition_id)`, first 6 fully walked
   on public Data API v2. Soak-window hash checks: BTC Dec 13 5–6pm ET
   during soak9, and condition
   `0x602bf4a63f17aaccf05e62a9884f6abd6f01ca41c4ceb657d34957ed22b00179`
   during soak12. Featured gap / non-gap rows and one soak9 tape row by
   the sampling rule above.
4. **Disposition.** The census stands. Owner decision 2026-12-23:
   development soak holes are expected and are not a concern. Do not
   repair or backfill those holes. Primary study waits on continuous
   collection (G-062). G-066 Closed on that decision.

## What was ruled out

| Candidate cause | Result |
| --- | --- |
| Identity collapse of opposite legs | Ruled out. Identity is the 8-field SHA-256 tuple. Scratch has 4,341,339 rows and 4,341,339 distinct `observation_id` values. |
| Later incomplete copy of live `polymarket_tracker` | Ruled out. Live tape ends 2026-11-27 05:31:00 UTC. Scratch starts 2026-11-27 14:44:50 UTC and was collected in place by featuring-audit soaks. |
| Taker-only collection | Ruled out. `.env.featuring-audit` sets `POLYMARKET_TRADES_COVERAGE=all` and `/v2/trades`. |
| Archive writer dropping a token or wallet | Ruled out. The writer inserts every admitted observation. No knowability token filter sits on the insert path. |
| Pair-assist inventing or deleting tape rows | Ruled out. Pair-assist writes counterparties. It does not insert or delete `trades` rows. |

Live and scratch share Redis source id `06c79a046ffd` because the official
v1/v2 trades URLs share one boundary namespace. Scratch gap 1 is the
restart from the live complete-through at 05:31 UTC to scratch start at
14:44 UTC. Redis is empty now (`DBSIZE=0`), so current Redis cannot
reconstruct historical holes. Postgres `ingest_gap_events` is the remaining
ledger.

## Root cause

Scratch is intermittent soak tape. `scripts/launch_featuring_soak.py` starts
a dry-run tracker for a wall-seconds window, then stops it. Between soaks
the collector is off. Public fills in those hours never enter `trades`.
The 10-minute recovery horizon cannot restore them on the next start.
Restart-beyond-horizon re-anchors and does not emit the first page.

Named soak windows match the occupied tape hours. Examples:

| Soak / run | Documented window | Scratch tape |
| --- | --- | --- |
| soak6 | 2026-12-05 16:57:28Z → 17:57:41Z | 200,525 rows, same span |
| Dec-11 quick run | named in soak7 analysis | 4,383 rows, 02:16:09Z → 02:18:33Z |
| soak7 | 2026-12-12 20:28:58Z → 22:33:37Z | 273,700 rows, same span |
| soak9 | 2026-12-13 22:10:06Z → 2026-12-14 02:44:55Z | BTC hashes 442 / 442 vs API in that window |
| soak12 | 2026-12-14 15:00:58Z → 17:44:07Z | sample market hashes 55 / 55 vs API |

Occupied-hour selective drop is **not** the warehouse-wide cause. During
soak9, every BTC hash the public API still shows is on scratch. The 134
missing BTC hashes in 22:00–23:00 UTC all sit before soak9 start
(22:00:04Z → 22:10:02Z). During soak12, the sampled two-token market
matches the API exactly: 155 rows, 55 hashes, both tokens.

The 2 featured single-leg transactions are a narrower hole inside named
gap windows while collection was restarting or unproven:

- `0x0fc8535b…d342` at 2026-11-29 01:37:47Z, gap 7
  (`restart-beyond-horizon` 01:32:08Z → 01:48:18Z). Scratch admitted 1
  leg. The public API still has both BUY legs, including the Bucks token.
- `0x7f804f45…31af` at 2026-11-27 14:50:19Z, gap 2
  (`restart-beyond-horizon` 14:48:32Z → 15:00:07Z). Scratch admitted 1
  leg. The public API still has 20 legs, including the No token.

The 53 featured rows on 27 one-token conditions are the same class of
hole at market grain. Complementary tokens never appear on scratch tape.
On the unbiased one-token sample, 5 / 6 conditions still have both tokens
on the public API in the scratch span. Condition
`0x977cd49ece4123b1554d54644467bd66afbadeab2be056cd45de582d50ac6e38`
still has only one API token and 2 rows; that market is not evidence of a
missing complement.

## Gap-ledger holes

`data_complete` rebuilt only from current `ingest_gap_events` would still
overclaim. 169 empty hours have no overlapping named gap. Soak6 start,
the Dec-11 quick run, and soak7 start are missing from the ledger even
though their tape windows match the soak notes. First start after a
missing Redis checkpoint writes no loss event: `_anchor(..., FIRST_START, ())`.
Soak6 also records an aborted 16:39 UTC start because
`trades_20261205` was missing; scratch has 0 rows in 16:39–16:57 UTC and
0 `write_failure` rows.

Those unmarked soak-off hours are a factual ledger gap. The owner later
decided development soak holes are expected and are not a repair gate.

## Owner decision — 2026-12-23

The owner decided that these soak holes are not a concern. Soaks exist to
check data quality while producers are still being built. When the
project is ready for primary study, collection will run continuously.

Keep the census as a factual record. Do not repair, exclude-gate, or
backfill development soak holes. Do not treat current scratch as the
primary-study cohort. Primary study waits on continuous collection
(G-062). Collection rule 5 still forbids global tape backfill.

G-066 Closed on that decision. Pair-assist repair can still land. It
cannot invent opposite legs that never entered `trades`, and it does not
need to.

## Unbiased rows

Featured row inside gap 7:

- `080572bd3661f01ba8e58e4e359d75bac3e1adb8e25da9bc8f4881866d11af8c`
- 2026-11-29 01:36:26Z, tx `0x67d9681c…7e13`, BUY, $0.67,
  `classifier_control`, receipt `ok`

Featured row outside named gaps:

- `5bc7c96a713f58dae1d5cce1c5bd921e74bdad669e933687e864a7d8eec184ae`
- 2026-12-17 23:56:40Z, tx `0xdaa17f33…148f`, BUY, $4,264.46,
  `eligible`, receipt `partial`

Soak9 tape row:

- `c44928e74a9c1a06b66c6694dff40ae2249c8aaf0ea976df43fc0ee173b03c83`
- 2026-12-13 22:30:44Z, observed 6s later, BUY, receipt `not_attempted`

## Remaining notes

- Soak6 / soak7 / Dec-11 starts left no durable gap. That is consistent
  with first-start after a missing Redis checkpoint. Redis is empty now.
- Soak6 aborted start missing a partition left neither tape rows nor
  `write_failure` rows.
- `data_complete` remains unproduced on scratch snapshots. That flag
  belongs with continuous-collection primary study, not with development
  soak repair.

These notes do not close G-047–G-052 or G-065. G-066 Closed on the owner
decision above.
