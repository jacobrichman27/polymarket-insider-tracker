# Signed-flow numeric recompute — 2026-12-19

**Slice:** `013-signed-flow-honesty`  
**Proof cohort:** `featuring_audit_scratch` (confirmed `current_database()`; never burn-in)  
**feature_version:** `b.v21`  
**Latch:** empty / unpublished (`ARCHIVE_SIGNED_FLOW_PUBLISH_FEATURE_VERSION` absent)  
**Machine receipt:** [`signed-flow-numeric-recompute-20261219.json`](./signed-flow-numeric-recompute-20261219.json)

This receipt does **not** replace the dual-stratum KPI packs. It checks whether
rematerialized Useful `buy_imbalance_1h` / Kyle λ numbers match an independent
recompute from raw `trades` + trade-time `markets.token_outcomes`.

The independent path did **not** import `fold_signed_flow_fills`,
`convention_canonical_fills`, `buy_imbalance`, or `signed_flow_usdc`. Useful
values came from `build_useful_producer_result_for_trade` with the latch unset,
so λ-family statuses stayed `gated_lambda` while values still persisted.

Stored `trade_features` on this scratch DB have **no** `b.v21` rows. Comparison
is in-memory rematerialize versus independent recompute, not versus old
payloads.

## What was sampled

Receipt fills only (`receipt_status∈{ok,partial}`), n cohort = **10757**.

Trade-time market snapshot (`known_at ≤ trade_ts`):

| Kind | Receipt fills |
| --- | ---: |
| named binary (two non-Yes/No labels) | 5569 |
| Yes/No | 2272 |
| Up/Down | 1797 |
| Over/Under | 637 |
| no trade-time snapshot | 482 |

All 482 missing-snapshot fills have a later `markets` row. Using that later
row would violate Collection rule 2, so the producer correctly cannot fold
them. 219 of those 482 later label as Yes/No.

Mixed tape is the common case, not an edge: **10483 / 10757** receipt fills
have at least one other-token fill on the same condition in the prior 1h.
**5161 / 10757** have the latest prior 1h print on the other token.
Same-`trade_ts` complementary other-token legs are excluded from priors by
`trade_ts < subject`, so this census found **0** same-tx other-token priors.

Stratified rematerialize sample: **44** receipt fills with mixed 1h priors
(8 Yes, 8 No, 6 Up, 6 Down, 4 Over, 4 Under, 8 named binary).

## Independent match against current producer rules

| Check | Result |
| --- | --- |
| Producer `buy_imbalance_1h` + `kyle_lambda_1h` vs independent Yes/No-fold rules | **44 / 44** |
| Same for `kyle_lambda_24h` | **44 / 44** |
| Producer vs token-only (no fold) | 28 / 44 |
| Producer vs fold-any-two-outcome-binary | 16 / 44 |
| Yes/No sample where fold changes imbalance vs token-only | **16 / 16** |
| λ-family `ok`+null | **0** |
| Producer status | `gated_lambda` on all 44 |

Yes/No fold is wired on the live Useful path. A No-subject `BUY` is not treated
as a Yes `BUY`. Worked No example
`827791ddc915e9933092168923e03d15c17b156833d7c63b61f06ba6b61ff15a`:
token-only imbalance `1.0`, folded producer/independent imbalance
`0.6541153762497954`.

Worked Yes example
`0df3f9bee661252f51519ee34b589086f8f631ad46f401c9f08e3eeb4d865fd4`:
token-only imbalance `-0.6613484557011353`, folded `-0.750655759256019`.
The 1h window contains a No `BUY` at `0.6789999141`, which folds to a Yes
`SELL` near `0.321`.

`lambda_percentile` was **not** independently recomputed. Depth was only
checked for producer-internal consistency with `kyle_lambda_1h` (0 issues on
the 44). Unsigned volume was not in this numeric check.

## What this does **not** prove

### Non-Yes/No binaries stay per-token

The fold runs only when trade-time labels are exactly `{yes, no}`. Up/Down,
Over/Under, and named binaries keep the subject token only. On the 28
non-Yes/No mixed samples, producer values match token-only and **diverge**
from a complementary two-outcome fold.

Worked Up example
`a2e55dfebf5e8a71037bee4f7b3d7a31434374a4a31f92f3ec14fdf30deca85d`:
producer imbalance `0.9056357231161465` (Up token only; 178 Down prints
dropped). Complementary fold would be `0.2547096971549091`.

Worked named example
`5a1e1e304d3366b91d519b4e02478f432f2a06235ab95438311d3b7fef9cacf0`
(Fnatic/100 Thieves): producer imbalance `1.0`. Complementary fold would be
`0.38`. Nearby other-token prices on this tape often sum with the subject
price to about `1`.

Dropping the other token avoids mixing `0.31` and `0.69` as one price series.
It also omits complementary flow. Data.md says binary markets fold into a
Yes-equivalent series and multi-outcome stays per-token. This implementation
treats only literal Yes/No as foldable, matching Core `yes_equivalent_price`.
That is **not** the same as folding every two-outcome market.

Yes/No is **2272 / 10757** receipt fills on this cohort. A Yes/No-only fold
therefore leaves most receipt subjects on the token-only path.

### Pairing did not fire on this receipt cohort

Receipt opposite `tx`+`token` pairs with distinct fingerprints: **151**.
Receipt-linkable under the unique maker+unique taker rule: **0**. Distinct
fingerprint + same size: **0**. Pairing can be fixture-correct and still
inert on this featured receipt sample.

### Latch / persist

This rematerialize kept the latch unpublished. It does not persist `b.v21`
Useful rows. Scratch `trade_features` remain older versions.

## Verdict

Current producer numbers match an independent Yes/No-fold + convention
canonical recompute on the 44 mixed-window samples.

That is **not** a finding that signed-flow λ / imbalance are fully
Data.md-correct for every binary market on this tape. Non-Yes/No binaries,
missing trade-time outcomes, and unexercised live pairing remain open honesty
limits. Higher aggressor agree is still not the success criterion. The
publish latch stays unpublished.
