# Funding covering clocks — 2026-12-27

**Warehouse:** `featuring_audit_scratch`  
**As-of:** 2026-12-27 17:36 UTC  
**Featured-code pin:** `b.v27`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v26`; soak28 finished snapshots are `b.v26`; `b.v27` snapshots: 0  
**Featuring pin:** current `b.v3` / $2,000. Warehouse-wide eligible still mixes `b.v1` / `b.v2` / `b.v3`  
**Latest soak:** soak28, `observed_at` 2026-12-27 01:46:54–03:46:54 UTC. No later tape  
**Cohorts:** soak-window eligible n=543, all `b.v3`; current-featuring eligible `b.v3` n=2,916; warehouse-wide `featuring_reason=eligible` n=11,344; `classifier_control` n=4,109  
**Sampling rule:** `ORDER BY md5(observation_id || observed_at::text || 'funding-covering-dive-20261227')`, then first rows in the named strata  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owners:** G-070 / G-051 / A-014  
**Disposition:** repair the producer and covering join. Do not rematerialize scratch. Do not re-enrich stored soak stamps. G-051 and G-047–G-052 stay Open. This note is not human validation.

This note records the funding covering dive after the hydrate
covering-horizon dive. CodeGraph was unavailable; source search used `rg`.
No post-landing enrichment ran, so the warehouse cannot prove `b.v27`
stamps.

The headline soak28 and `b.v3` counts are the current-pin evidence.
Warehouse-wide eligible counts are labeled separately because that cohort
mixes older featuring configs and older stored snapshots.

## Problem

`Data.md` requires funding payload, funder, and exactness only from a
covering row whose deposits stop at the fill. A later top-up must not be
written onto an earlier trade. `fully_enriched` may attach later Dune
identity from the latest funding row; it still must not attach later
deposits.

`funding_covers_fill` rejects a row when `last_funded_block` is after the
fill block. That check skips when either block is null. It then covers
when `last_deposit_at` or `first_funded_at` is set and `<= trade_ts`. If
those clocks are missing, it treats the row as covering every fill.

Miss, pending, truncated empty partial, and many older hits store no
deposit clocks. Lookup keeps the latest covering row, so a later empty
or truncated scan can hide an earlier covering hit. Fully-enriched bind
follows the trade stamp against that covering row.

## Census

Funding dims n=9,539. Latest funding `known_at` is 2026-12-27 03:46:54 UTC.

| Status | Rows | No deposit clocks | `last_deposit_at` present |
| --- | ---: | ---: | ---: |
| `miss` | 4,390 | 4,390 | 0 |
| `partial` | 2,949 | 2,947 | 2 |
| `pending` stub | 1,762 | 1,762 | 0 |
| `hit` | 438 | 181 | 88 |

2,890 / 2,949 partials are truncated `transfer_logs_v3` scans with inbound
0 and `no_usdc_in_window`. 169 hits have `last_funded_block` and no
timestamp. `attach_block_times` writes those clocks only when
`first_funded_block` is an int and the block RPC succeeds. Soak28 wrote
894 funding rows, all truncated `transfer_logs_v3` partials.

Covering join on current tape:

| Cohort | Covering clocks missing | Covering `hit` | Shadowed covering hits | Covering `last_deposit_at` |
| --- | ---: | ---: | ---: | ---: |
| Soak28 eligible, all `b.v3` | 541 / 543 | 1 | 71 | 1 |
| All `b.v3` eligible | 2,910 / 2,916 | 5 | 329 | 5 |
| Warehouse-wide eligible | 11,280 / 11,344 | 33 | 1,783 | 15 |
| Classifier-control | 3,465 / 4,109 | 16 | 132 | 15 |

Soak28 covering dim: `partial` 486, `miss` 52, `pending` 3, `hit` 1,
none 1. 486 of those covering dims were written during soak28. Covering
`last_deposit_at` after the fill: 0. Eligible fills with null
`block_number`: soak28 8, `b.v3` 8, warehouse-wide 613. The block check
cannot run on those fills.

On soak28, 64 of the 71 shadowed hits are hidden by a later truncated
partial. 7 have an earlier hit whose `last_funded_block` sits before the
later covering row's `covered_from_block`. Soak28 trade-stamp funding
`hit` is 1, and that fill still covers with a hit. Warehouse-wide, 188
eligible trade-stamp hits cover with a non-hit; those 188 are older
`b.v1` / `b.v2` tape.

`.env.featuring-audit` sets `ARCHIVE_FUNDING_MAX_LOOKBACK_BLOCKS=250000`.
The code default is 80,000 only when that setting is 0. Stored funding
payloads do not record the lookback cap. Soak28 truncated payloads leave
`covered_from_block` null, so those rows cannot prove which cap produced
them.

Warehouse writes after the `b.v27` landing: 0.

## Unbiased samples

Soak28 first md5
`d9dab50d8fb30b936dd774844e7e1aaaf6b3b78458467ff0c48190dca40b516e`,
fill 2026-12-27 01:49:29 UTC, trade funding `miss`. Covering dim is a
2026-12-13 `miss` with inbound 0, no clocks, and `covered_from_block`
98,906,382. An earlier 2026-12-03 `hit` still covers: inbound 3,
`last_funded_block` 98,371,657, no timestamps. That earlier deposit block
is before the later lookback start. Stored `b.v26` fully-enriched follows
the trade `miss`.

`b.v3` first md5
`ceed00dfbc3b8b188047878201221a236c0e645fba53e8ec4934786401b8bd17`,
fill 2026-12-26 18:02:01 UTC, trade funding `partial`. Covering dim is a
2026-12-27 03:40:34 truncated `transfer_logs_v3` partial, inbound 0,
`no_usdc_in_window`, both clocks empty. The same wallet then received a
long run of later truncated empty partials. Stored `b.v26` fully-enriched
is `partial` with null last deposit.

Soak28 first `partial` md5
`a73d39e53c3fd18e461dd1624a5d6639b438c5dd2bffae48694fb6f1e6b942d0`:
covering truncated partial from 2026-12-27 03:43, inbound 0, clocks
empty. Earlier rows on that wallet are also miss or truncated partial.

Warehouse-wide eligible first md5
`ae243a52bea5ecab9130ec9e4da7ef87e40b60d9a12a06820d636cda44bae42e`
is older `b.v2` tape: covering `miss`, `protocol_only`, clocks empty.

Classifier-control first md5
`84b1f83f11052d136594e877803982d0a38104564c55b847d0b8d50070c567b6`
is older `b.v2` tape: covering `miss`, clocks empty.

## Root cause

1. Miss, pending, truncated empty partial, and many older hits store no
   deposit clocks.
2. Missing clocks make `funding_covers_fill` return True.
3. The block check also skips when `last_funded_block` or
   `trades.block_number` is null.
4. Transfer lookback is a sliding window from chain head. A later scan
   can miss an older deposit and write `miss` or truncated `partial`
   with inbound 0.
5. Latest `known_at` then prefers that empty row over an earlier hit.
6. Truncated partials block reuse, so soak writes more empty partials.
7. Fully-enriched bind follows the trade stamp against that covering
   row, so earlier hit payloads drop out.

On soak28 the covering clocks almost never show a later
`last_deposit_at`, because the covering rows usually have no deposit
payload. The same missing-clock rule is still a leakage hole: an old
`hit` with inbounds and no clocks can cover a fill even if those
inbounds happened after the trade. Warehouse-wide eligible has 21
covering hits with no clocks, and 30 fills fall back to a clockless row
after a later hit was rejected. Those 30 are older `b.v1` / `b.v2` tape.

## Proposed repair

Persist `last_deposit_at` / `first_funded_at` whenever the deposit blocks
are known. Cover a hit or partial with deposits only when the last
deposit is at or before the fill, using timestamp or `last_funded_block`
against `trades.block_number`.

Do not treat missing clocks as cover-all. A truncated inbound-0 partial
must not cover. A later empty miss must not replace an earlier hit whose
deposits still stop at the fill. Persist the scan's end block or fill
horizon so an empty complete scan can cover only fills at or after that
scan, and only when the lookback still includes the needed history.

Repair this join before G-059 rematerialize, together with G-069.

## Still open

- Producer and join are not repaired.
- Scratch `trade_features` not rematerialized (G-059).
- Stored soak28 stamps stay. Owner decision 2026-12-27: those rows are
  testing-only.
- G-051 / A-014 / G-070 stay Open.
- G-069 hydrate covering-horizon repair is still pending.
- G-047–G-052 stay Open.
