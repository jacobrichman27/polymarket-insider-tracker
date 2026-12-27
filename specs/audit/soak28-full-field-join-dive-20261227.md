# Soak28 full-field join dive

**Logged:** 2026-12-27  
**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-27T06:47Z  
**Featured-code pin:** `b.v26`  
**Featuring pin:** `b.v3`  
**Cutoff:** $2,000  
**Cohort:** soak window `observed_at` 2026-12-27 01:46:54 to 03:46:54 UTC  
**Live warehouse:** `polymarket_tracker` was not used as soak evidence.

This note records the read-only dive into the soak28 full-field join
findings. It does **not** close G-047–G-052, rematerialize scratch, start
Dune, or start 008. Owner review 2026-12-27 accepted soak28 and this dive
as a development quality check with labeled joins. That review does not
close G-047–G-052.

## Four checks

1. **Contract.** Featuring still uses as-of `private_edge_possible` plus
   $2,000. `live_as_of` still freezes hydrate and funding at receipt.
   Core and featuring read as-of markets, not `trades.info_knowability_regime`.
   Research outcomes join repaired labels when repair is `ok`. G-058 keeps
   in-play and post-`endDate` fills labeled.
2. **Census.** Window n=376,139. Eligible 543. Insert completed 535,
   running 6, pending 2. Live hydrate/funding `not_attempted` on 535 / 535
   finished eligible snapshots. `trades.neg_risk` null on 543 / 543 eligible
   rows and on all 6,092,572 tape rows. Combo as-of market 496 / 1,688.
   Covering funding owner 0. Finished `secs_to_deadline` matched as-of
   `endDate` on 535 / 535.
3. **Unbiased sample.** Fresh rule `ORDER BY md5(observation_id || observed_at)`,
   first row in each named stratum: completed eligible `48b0c054`, hydrate
   dualism `c1ceebab`, combo no as-of `bfd569ce`, empty raw repaired
   `773bf56a`, unfinished eligible `b86da560`, series missing `b419f61b`,
   unfinished control `f8cde514`. Prior `md5(observation_id || trade_ts)`
   and `ORDER BY observation_id` samples were not reused as proof.
4. **Disposition.** Keep the soak tape and the contracted freezes. Repair
   hydrate sibling reuse, the missing `trades.neg_risk` copy, and combo
   as-of lag before those joins are research inputs. Leave Dune,
   rematerialize, 008, and G-047–G-052 untouched.

## Finding verdicts

| # | Finding | Verdict | Owner |
| --- | --- | --- | --- |
| 1 | `live_as_of` hydrate/funding freeze | Expected / contracted. Live remains an honest receipt freeze. Do not rewrite it. | G-049 / analysis contract |
| 2 | Trade hydrate vs covering wallet | Real producer bug. 57 eligible rows store trade hydrate `partial` while the covering wallet is `hit`; 6 store `skipped_budget` against a covering `hit`. The earlier 32 “hit with no as-of wallet” count used `known_at <= trade_ts`; those 32 hits have a covering wallet written after `trade_ts` whose history stops at the fill. | G-051 / A-013 |
| 3 | `trades.neg_risk` empty | Real producer bug. Writer stores `None`. As-of Gamma `negRisk` is present on all 543 eligible markets. | G-067 |
| 4 | Trade-row knowability `unknown` | Join hazard, contracted leftover. Featuring and Core already join as-of markets. | G-048 / A-012 / G-056 |
| 5 | Empty raw outcome after repair `ok` | Expected. 88 eligible and 1,682 combo repairs keep repaired labels. 6 combo repairs stay `not_attempted` on 3 unwarmed conditions. | Analysis contract |
| 6 | Combo as-of market miss | Real timing / warm-lag. 1,192 / 1,688 combo fills have no as-of market; 1,186 have a later market, median lag 8.2 s. | G-068 |
| 7 | `knowable_from` null; `series_slug` missing on 14 | Expected. `knowability.v5` leaves `knowable_from` unused. Missing series stays `category_key_missing`. | G-058 Closed |
| 8 | Owner empty; `first_funding_exact=false` stamped `ok` | Already owned / deferred. Owner 0 warehouse-wide. Cluster studies stay gated. | A-014 / G-052 |
| 9 | `core.status=ok` with partial fields | Contracted. Degrade only on bias reasons. Primary use still needs per-field `ok`. | G-052 / 010 honesty |
| 10 | `gamma_enrichment_status=partial` | Honest snapshot join. The arm never claims `ok` without a live Gamma refresh. | G-047 |
| 11 | Negative deadline; large size/volume | Honest clocks. 340 / 535 finished eligible fills are past as-of `endDate`. Keep labeled. | G-058 Closed |
| 12 | Known leftovers | Same leftovers, still present. | G-047 / G-054 / G-059 / G-062 |

## Real producer problems

### Hydrate sibling reuse (G-051)

Hydrate reuse copies an unordered sibling trade stamp (`LIMIT 1`, no
`ORDER BY`) instead of the covering wallet status. Funding already reuses
the dim. Fully-enriched then follows the trade stamp, so lifetime stays
gated even when a covering hit exists. Proposed repair: reuse the covering
wallet status; do not copy a sibling `partial` or `skipped_budget` over a
covering hit.

### `trades.neg_risk` never written (G-067)

The archive writer hard-codes `neg_risk=None`. The public trade payload has
no `negRisk` key. Nothing later copies Gamma onto the trade row. G-053
closed with `neg_risk` marked ready as a native cite. That close is not
reopened here. Proposed repair: copy as-of Gamma `negRisk` onto
`trades.neg_risk`. Until then, research reads Gamma.

### Combo as-of market lag (G-068)

Combo metadata is warmed after admit. The first combo market version
usually lands seconds after `trade_ts`, so the as-of join misses. Combo
warm sets `classify=False`, so even as-of combo markets stay `unknown`.
Combo fills stay off insert-time enrichment and have no `trade_features`.
Do not fill as-of holes from the later snapshot.

## Leftovers still present

- Hydrate-upgrade pending 1,285 warehouse-wide; soak-window pending 264.
- Covering funding truncated/partial 486 on soak eligible rows.
- Soak28 monitor-queue drops remain a process counter. Tape stored 376,139
  window fills. This dive did not remeasure the drop count from warehouse
  rows.
- Combo conditions 485, warmed 482, unwarmed 3.
- Insert-time running 6 and pending 2 after soak stop. Stale running
  reclaim waits for the next claim loop.
- Classifier-control soak fills: 26 / 36 still `receipt_status=not_attempted`.
- Live `polymarket_tracker`: 1,771,096 trades, 0 `trade_features`, no
  `maker_wallet` column.
- Scratch `trade_features` still mixed `b.v1`–`b.v26`. Soak28 finished
  snapshots are `b.v26`.
- Eligible fills with no `trade_features`: 613 = historical 605 abandoned
  plus 8 soak unfinished.

## What this dive does not do

- It does not repair producers or rematerialize scratch.
- It does not close G-047–G-052, G-065, G-067, or G-068.
- Owner review 2026-12-27 accepted soak28 and this dive as a development
  quality check with labeled joins. That review does not close
  G-047–G-052.
- It does not start 008, Dune, continuous collection, or insider-likelihood
  research.
