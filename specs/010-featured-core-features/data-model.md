# Data Model: Featured Core Features (Phase B.1)

**Feature**: `010-featured-core-features`  
**Normative field definitions**: [`Data.md`](../../Data.md) §§1–6 Priority=`Core`  
**Inventory**: [`contracts/core-coverage-matrix.md`](./contracts/core-coverage-matrix.md) (authored in tasks; must reach 100% §§1–6 Core coverage)

## Entities

### Core coverage matrix row

Logical acceptance entity (documented in the matrix contract):

| Attribute | Meaning |
| --- | --- |
| `field_id` | Data.md field name / group |
| `section` | §§1–6 section |
| `storage_grain` | `trades` / `markets` / `trade_features` / `wallets` / `proxy_funding` / join |
| `producer` | Module or arm that writes or proves the value |
| `partial_null_rule` | When null is allowed |
| `readiness` | `ready` / `gated_wallet_funding` / `gated_lambda` / `not_ready` (implement-only; must clear before G-052 close except the two locked gates) |
| `evidence` | Fixture and/or disposable spot-check pointer |

### TradeFeaturesModel (existing, extended payload)

PK unchanged: `(observation_id, trade_ts, feature_version, order_as_of_contract)`.

| Column | Role in 010 |
| --- | --- |
| `payload` | MUST grow from stub `{strength}` to include **non-gated Core derived** fields for featured rows |
| `fingerprint_version` | Locked version used when computing match-sensitive Core |
| `order_as_of_contract` | `live_as_of` (immutable) or `fully_enriched` (post-locator rematerialize) |
| `enrichment_budget_version` | Ties snapshot to enrichment attempt |

**Validation:** Do not mutate an existing `live_as_of` row. Post-locator Core order fields appear under `fully_enriched` or a new `feature_version`.

**Schema note (T029):** §2 single-trade Core fields are **payload-only** under `trade_features.payload["core"]`. No Alembic revision in US3 — existing PK/columns suffice.

### TradeModel / MarketVersionModel / wallets / proxy_funding

No identity-key redesign. 010 may add columns only when the matrix proves a Core fact cannot live in `trade_features` payload or existing warm columns—prefer payload/extension over new tables.

### Fill fingerprint (logical)

Strong: `(tx, token_id, log_index)` when locators present.  
Weak: `(tx, token_id, canonical price, size)`.  
Match-once Core aggregates MUST collapse observations that share strong material (maker+taker).

### Analysis-readiness gate (logical)

Per field or field-family boolean used by exporters/tests: fails closed for gated wallet/funding and λ overweight; fails closed for weak-only match-once unless sensitivity-labeled.

## Relationships

- Featured observation → 0..N `trade_features` rows (contracts × versions).
- Observation → 0..1 strong fingerprint material; many observations may share one strong material.
- Wallet/funding Core → rematerialize joins with `known_at` ≤ `trade_ts` / event-before-trade rules from 007.

## Staging (within 010)

1. **Matrix inventory** for all §§1–6 Core rows (including already-satisfied A0/A1/007 facts marked `ready` with evidence).
2. **Producer pass** for remaining non-gated Core (especially §2 / §3 / §5 / §6 derived into `trade_features`, plus any missing §1 status honesty).
3. **Wallet/funding Core** producers optional; readiness stays `gated_wallet_funding` until honesty receipts.
4. **λ overweight** stays `gated_lambda` until G-050 publish.

## Explicit non-entities

- `trade_labels` / `market_resolutions` (Phase C)
- Wash-adjusted Core denominators
- Execution / order placement
