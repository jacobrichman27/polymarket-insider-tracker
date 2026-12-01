# Contract: Core Coverage Matrix

**Feature**: `010-featured-core-features`  
**Owns**: FR-001, FR-001a, SC-001

## Purpose

Inventory every Data.md **§§1–6** Priority=`Core` field with producer, storage grain, Partial/null rule, readiness, and evidence. This contract is the acceptance diff surface for G-052.

## Normative source

[`Data.md`](../../../Data.md) field tables in sections 1–6 (and wallet-history dualism constraints that apply to those fields).

**Out of matrix:** Data.md §§7–8 label/after-trade Core rows (Phase C); §9 provenance unless required by a §§1–6 Core row.

## Required columns

| Column | Required values |
| --- | --- |
| `field_id` | Exact Data.md field / group name |
| `section` | `1`…`6` |
| `storage_grain` | `trades` / `markets` / `trade_features` / `wallets` / `proxy_funding` / documented join |
| `producer` | Owning module/arm or `a0`/`a1`/`007` inherited |
| `partial_null_rule` | Short rule; must cite status column when Partial |
| `readiness` | `ready` \| `gated_wallet_funding` \| `gated_lambda` \| `not_ready` |
| `evidence` | Fixture path and/or disposable spot-check receipt |

## Readiness rules

- `not_ready` is allowed only during staged implement **before** G-052 close; at close it MUST be cleared or converted to a locked gate.
- Locked gates at G-052 close: **`gated_wallet_funding`**, **`gated_lambda`** only.
- Inherited A0/A1/007 facts may be `ready` when existing tests/evidence already prove them; still list them (no silent omission).

## Validation

1. Parse Data.md §§1–6 Core rows → set S.  
2. Parse matrix → set M.  
3. Require S ⊆ M and M ⊆ S (exact cover).  
4. For G-052 Closed claim: every row `readiness ∈ {ready, gated_wallet_funding, gated_lambda}`.

## Initial status

Matrix body is **authored during tasks** (empty inventory is not acceptance). This file locks the schema and close rules now.
