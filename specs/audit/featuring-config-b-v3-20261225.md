# Featuring config `b.v3`

**Logged:** 2026-12-25  
**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-25T16:24Z  
**Featured-code pin:** `b.v26`  
**Newest stored pin:** `b.v20`  
**Stored featuring pins:** `b.v1` and `b.v2`  
**Live warehouse:** `polymarket_tracker` was not used as inspection evidence.

This receipt records the owner decision to lower the production featuring
cutoff to $2,000 and the classifier-control sample rate to 0.0001 under
`featuring_config_version=b.v3`. It does **not** rewrite stored featuring
results, rematerialize scratch, start Dune, or start 008. It does **not**
close G-047–G-052. A sample canvas waits until this product update lands on `main`.

## Owner decision

2026-12-25: lower the `no_private_edge` classifier-control rate from 0.001
to 0.0001 because 0.1% of a large public-price tape produced thousands of
tiny control enrichments. Also lower the featuring cutoff from $3,000 to
$2,000 so mid-size private-edge fills enter the featured research set.
The control-rate cut offsets the extra eligible load. Do not drop to
$1,000 in the same step.

## Four checks

1. **Contract.** Featuring still uses as-of regime plus notional.
   Control still hashes `observation_id` and skips the notional gate.
   New inserts stamp `b.v3`. Stored `b.v2` eligible rows start at $3,000.
   Trade-time regime comes from as-of `markets`; `trades.info_knowability_regime`
   is `unknown` on all 4,341,339 scratch tape rows.
2. **Census.** Tape span 2026-11-27T14:44:50Z → 2026-12-18T22:29:49Z.
   Featured `eligible` 8,428 / `classifier_control` 3,967.
   `b.v2` eligible 4,515, min notional $3,000.
   `b.v2` control 2,549 / 2,636,522 `no_private_edge` evaluations (~0.0967%).
   `b.v2` `below_notional` in [$2,000, $3,000): 2,308 fills / 834 wallets /
   830 markets; median $2,424.64; all 2,308 as-of `private_edge_possible`.
   393 of those wallets never appear in `b.v2` eligible.
   Next band [$1,000, $2,000): 6,880 `b.v2` `below_notional` fills.
   0.0001 × 2,636,522 ≈ 264 control fills. Featured sketch after the bump:
   4,515 + 2,308 + 264 = 7,087, near the current 4,515 + 2,549 = 7,064.
3. **Unbiased sample.** Two `$2,000`–`$3,000` `b.v2` `below_notional` rows
   and two `b.v2` classifier-control rows, ordered by
   `md5(observation_id || trade_ts)`. The band samples are as-of
   `private_edge_possible` and currently `below_notional`. The control
   samples are as-of `no_private_edge` with notionals $0.10 and $3.90.
4. **Disposition.** Change the producer defaults. Keep stored `b.v1` /
   `b.v2` featuring results. Do not rematerialize. Raise the known leftover
   findings below; they are not solved by this bump.

## Sample rows

`$2,000`–`$3,000` band, currently unfeatured under `b.v2`:

| observation_id | trade_ts | side | notional | featuring_reason | as-of regime | series_slug |
| --- | --- | --- | --- | --- | --- | --- |
| `96fad7ef…` | 2026-12-15 23:54:38Z | BUY | 2161.30 | `below_notional` | `private_edge_possible` | `nhl-2026` |
| `dee5a52c…` | 2026-12-16 01:05:51Z | BUY | 2710.18 | `below_notional` | `private_edge_possible` | `premier-league-2025` |

`b.v2` classifier-control:

| observation_id | trade_ts | side | notional | as-of regime | series_slug | receipt |
| --- | --- | --- | --- | --- | --- | --- |
| `9e993f5b…` | 2026-12-18 16:38:49Z | BUY | 0.10 | `no_private_edge` | `elon-tweets` | `not_attempted` |
| `39dcfd86…` | 2026-12-14 15:40:54Z | SELL | 3.90 | `no_private_edge` | `h100-average-rental-price` | `ok` |

## Leftover findings

These remain less than ideal for insider-likelihood research. This bump
does not repair them, and inspection notes do not close G-047–G-052.

- 8 tape rows still have `featuring_reason` null. All 8 are small notionals.
- `b.v1` eligible notionals still mix env cutoffs down to $50.
- Some stored classifier-control rows still have `receipt_status=not_attempted`.
- Local ignored `.env.featuring-audit` now loads featuring `b.v3` / $2,000 /
  0.0001. It still pins `ARCHIVE_FEATURE_VERSION=b.v22`, which is older than
  the current featured-code pin `b.v26`. A later soak must set the current
  feature pin or it will write stale snapshots.
