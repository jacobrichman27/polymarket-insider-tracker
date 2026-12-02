# Contract: Core Feature Snapshots

**Feature**: `010-featured-core-features`  
**Owns**: FR-003, FR-004, SC-004  
**Builds on**: `007` [`fingerprint-and-order.md`](../../007-featured-enrichment/contracts/fingerprint-and-order.md)

## Grain

Use existing `trade_features` primary key:

`(observation_id, trade_ts, feature_version, order_as_of_contract)`

## Rules

1. Core derived convenience fields that Data.md stores on `trade_features` MUST be materialized for featured rows when non-gated and producer-complete (007 MAY is not acceptance).
2. Persist `feature_version`, `fingerprint_version`, and `order_as_of_contract` on every Core snapshot write that is order- or match-sensitive.
3. **Never** overwrite a frozen `live_as_of` row. Post-locator rematerialize uses `fully_enriched` (idempotent) and/or a new `feature_version`.
4. Payload MUST NOT claim arm success fields without corresponding arm statuses on the trade/enrichment attempt.
5. Featured-only denominators for size-vs-market style Core ratios are rejected where Data.md requires admitted-tape fingerprint-once bases.
6. Wash-adjusted volume MUST NOT appear as a Core denominator in this slice.
7. From `feature_version` **b.v4**, Core payload MUST include `field_status` per [`core-field-honesty.md`](./core-field-honesty.md): every `fields` key has `ok` or a closed bias/explained reason; producers MUST NOT emit `ok` when a safety cap or reject path compromised the value.

## Rematerialize triggers

1. **Post-locator (same `feature_version`):** When enrichment re-runs after locators arrive and `live_as_of` already exists, Core order-sensitive payload fields MUST be written under `fully_enriched` (007 path already inserts the contract row; 010 fills Core content). Do not mutate frozen `live_as_of`.
2. **Producer semantic change (new `feature_version`):** When Core producer meaning changes (fields, formulas, null rules, match-once / prior-print ordering, regime mapping), bump `ARCHIVE_FEATURE_VERSION` / `DEFAULT_FEATURE_VERSION`, rematerialize eligible legs under the new pin on scratch, then run live recompute-vs-stored. Operator steps: [`../quickstart.md`](../quickstart.md) §5.
