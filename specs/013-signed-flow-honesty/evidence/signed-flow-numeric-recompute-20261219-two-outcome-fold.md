# Signed-flow numeric recompute — two-outcome fold — 2026-12-19

**Slice:** `013-signed-flow-honesty`  
**Proof cohort:** `featuring_audit_scratch` (confirmed `current_database()`; never burn-in)  
**feature_version:** `b.v22`  
**Latch:** empty / unpublished (`ARCHIVE_SIGNED_FLOW_PUBLISH_FEATURE_VERSION` absent)  
**Machine receipts:**

- [`signed-flow-numeric-recompute-20261219-two-outcome-fold.json`](./signed-flow-numeric-recompute-20261219-two-outcome-fold.json)
- [`signed-flow-kind-census-20261219-two-outcome-fold.json`](./signed-flow-kind-census-20261219-two-outcome-fold.json)
- [`signed-flow-core-price-before-20261219-two-outcome-fold.json`](./signed-flow-core-price-before-20261219-two-outcome-fold.json)

This receipt does **not** replace earlier dual-stratum packs or the `b.v21`
Yes/No-only recompute. It checks whether rematerialized Useful
`buy_imbalance_1h` / Kyle λ and Core `price_before_*` match an independent
two-outcome complementary fold.

The Useful independent path did **not** import `fold_signed_flow_fills`,
`convention_canonical_fills`, `buy_imbalance`, or `signed_flow_usdc`. The Core
independent path did **not** import `yes_equivalent_price` or
`price_before_at_lag`. Useful values came from
`build_useful_producer_result_for_trade` with the latch unset, so λ-family
statuses stayed `gated_lambda` while values still persisted.

Stored `trade_features` on this scratch DB have **no** `b.v21` or `b.v22`
rows. Comparison is in-memory rematerialize versus independent recompute.

## Cohort census

Receipt fills only (`receipt_status∈{ok,partial}`), n = **10757**.

Trade-time market snapshot (`known_at ≤ trade_ts`):

| Kind | Receipt fills |
| --- | ---: |
| named binary (two non-Yes/No labels) | 5569 |
| Yes/No | 2272 |
| Up/Down | 1797 |
| Over/Under | 637 |
| no trade-time snapshot | 482 |
| same-label two-token / multi / other | 0 |

All 482 missing-snapshot fills have a later `markets` row. Using that later
row would leak post-trade labels, so the producer fails closed to the subject
token. 219 of those 482 later label as Yes/No.

Recounted mixed tape, using only priors with `trade_ts < subject`:

| Check | Count |
| --- | ---: |
| other-token fill on the same condition in prior 1h | **9551 / 10757** |
| latest prior 1h print is the other token | **4275 / 10757** |
| same-`trade_ts` other-token fill | **9169 / 10757** |
| same-tx other-token prior in 1h | **0** |
| receipt rows missing `log_index` | **0** |
| receipt rows missing maker or taker | **0** |

Same-`trade_ts` complementary legs are excluded from signed priors by
`trade_ts < subject`. The earlier `b.v21` note **10483 / 10757** is not
reproduced by this strict prior-window recount.

## Useful independent match

Stratified rematerialize sample: **44** receipt fills with mixed 1h priors
(8 Yes, 8 No, 6 Up, 6 Down, 4 Over, 4 Under, 8 named binary).

| Check | Result |
| --- | --- |
| Producer `buy_imbalance_1h` + `kyle_lambda_1h` + `kyle_lambda_24h` vs independent two-outcome fold | **44 / 44** |
| Producer vs token-only (no fold) | **0 / 44** |
| Producer vs Yes/No-only fold | **16 / 44** |
| Yes/No sample where fold changes imbalance vs token-only | **16 / 16** |
| Non-Yes/No binary where fold changes imbalance vs token-only | **28 / 28** |
| λ-family `ok`+null | **0** |
| Producer status | `gated_lambda` on all 44 |

Worked Up example
`a2e55dfebf5e8a71037bee4f7b3d7a31434374a4a31f92f3ec14fdf30deca85d`:
token-only / Yes/No-only imbalance `0.9056357231161465`; producer and
independent two-outcome fold `0.2547096971549091`.

Worked named example
`a6d04053dd8228a6a3abc8eb137ef327b7c2561a927ab7cb4456113bc6150bfe`
(Fnatic): token-only imbalance `1.0`; producer/independent fold `-0.38`.

Earlier named example
`5a1e1e304d3366b91d519b4e02478f432f2a06235ab95438311d3b7fef9cacf0`
now rematerializes to imbalance `0.38` (the complementary value predicted
by the `b.v21` recompute). That fill is a 100 Thieves `BUY` at `0.69`.

`lambda_percentile` was **not** independently recomputed.

## Core `price_before` independent match

Same 44 observations. Independent path loaded 48h condition prints, match-once
by fingerprint, then took the last foldable print at or before each lag.

| Check | Result |
| --- | --- |
| Producer `price_before_1m/1h/24h` vs independent two-outcome fold | **44 / 44** |
| Producer vs token-only | **34 / 44** |
| Fold changes at least one lag vs token-only | **10 / 44** |
| Samples whose match-once print count hit the 5000 cap | **0** |

Worked named Core example
`2101aa5c8490e21f3205a023a682ffa288dbbd788a44c60de6b8607713b2d741`:
token-only `price_before_1m=0.746269`; producer/independent fold `0.740000`.

## What this does **not** prove

### Missing trade-time snapshots still fail closed

482 receipt fills have no `markets` row with `known_at ≤ trade_ts`. Fold
cannot run on those fills without leaking a later snapshot.

### Pairing did not fire on this receipt cohort

Receipt opposite `tx`+`token` pairs with distinct fingerprints: **151**.
Receipt-linkable under the unique maker+unique taker rule: **0**. Distinct
fingerprint + same price and size: **0**. Pairing can be fixture-correct and
still inert on this featured receipt sample.

### Latch / persist

This rematerialize kept the latch unpublished. It does not persist `b.v22`
Useful rows. Scratch `trade_features` remain older versions.

## Verdict

On the 44 mixed-window samples, Useful signed λ / imbalance and Core
`price_before` match an independent two-outcome complementary fold. Token-only
and Yes/No-only rules no longer describe the producer.

Remaining honesty limits: missing trade-time outcomes, unexercised live
pairing, and no independent `lambda_percentile` recompute. Higher aggressor
agree is still not the success criterion. The publish latch stays unpublished.
