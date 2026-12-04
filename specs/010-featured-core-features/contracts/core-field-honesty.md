# Contract: Core Field Honesty (bias traceback)

**Feature**: `010-featured-core-features`  
**Owns**: field-level bias / explained-null provenance on Core snapshots  
**Builds on**: [`core-snapshots.md`](./core-snapshots.md), [`core-coverage-matrix.md`](./core-coverage-matrix.md)

## Purpose

Every Core field on `trade_features.payload["core"]` MUST answer:

1. Is this value analysis-safe for primary use?
2. If not (or if null for a non-sparse reason), what is the named source?

Null alone is not an explanation (Data.md Partial rule).

## Payload shape (`feature_version` ≥ `b.v4`)

```json
{
  "core": {
    "status": "ok | degraded | rejected_wash_denominator | …",
    "fields": { "<field_id>": "<value or null>" },
    "field_status": { "<field_id>": "ok | <reason_code>" }
  }
}
```

- `field_status` MUST list every key present in `fields`.
- `ok` = definitionally complete (including honest sparse nulls such as “no prior print”).
- Closed reason codes live in `ingestor.archive.core_bias` (`CORE_FIELD_REASONS`).

## Reason classes

| Class | Codes (initial) | Top-level `core.status` |
| --- | --- | --- |
| Bias (can hide or change a value) | `prior_prints_limit`, `rejected_wash_denominator`, `regime_unmapped` | `degraded` (or hard `rejected_*`) |
| Explained null (producer contract) | `buy_side_exposure_proxy`, `sibling_prices_missing` | does **not** force `degraded` |
| Complete | `ok` | `ok` when no bias codes fire |

### `prior_prints_limit`

Prior-print SQL is bounded by `PRIOR_PRINTS_LOOKBACK` (24h) and `PRIOR_PRINTS_LIMIT`. When the cap binds and the oldest loaded print is still newer than a lag cutoff, that lag’s `price_before_*` (and dependent `price_drift_1h` when sourced from a blocked 1h) MUST be null with reason `prior_prints_limit`.

### `buy_side_exposure_proxy`

§2 prob / payoff / max-profit use API `BUY` as `exposure_increases`. Non-BUY → null those fields with this reason (inventory truth not available).

### `rejected_wash_denominator`

Wash-cleaned volume offered as Core `size_vs_volume_24h` denominator → reject (FR-011).

### `regime_unmapped`

`could_outcome_be_knowable` null because regime is outside the current knowability.v5 map (e.g. legacy labels).

### `sibling_prices_missing`

`outcome_rank_in_event` null when trade-time Gamma `outcomePrices` / token ids are absent or the trade token is not in that map (Data.md: missing siblings → null).

### Sparse §5 / §6 tape Core (`ok` + null)

Under `feature_version` ≥ `b.v6`, wallet-in-market and same-side/burst producers emit `field_status=ok` with null when inventory is flat after the subject fill, no active burst (<3 matching-side wallets in a quiet-bounded 2h span), or a window has no prior matching wallets. No new bias reason codes for those sparse cases.

## Primary analysis gate

Primary studies require per-field `field_status=ok` for fields used as inputs (plus tape `data_complete` where relevant). Rows with bias reasons are sensitivity / stratified only.

## Extending the catalog

New type-(3) safety caps or producer proxies MUST:

1. Add a closed reason code to `core_bias`.
2. Detect bind at materialize time (never emit `ok` + a compromised value).
3. Document the code here and on the matrix `partial_null_rule`.
4. Bump `feature_version` when stored honesty semantics change.
