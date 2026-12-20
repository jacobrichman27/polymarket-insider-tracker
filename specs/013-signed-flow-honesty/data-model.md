# Data Model: Signed-Flow Honesty

**Feature**: `013-signed-flow-honesty` | **Date**: 2026-12-18

## Entities

### DisagreementClass (wallet-side stratum)

Existing closed enum (unchanged values):

| Value | Meaning |
|---|---|
| `agree` | API `side` matches `onchain_direction` |
| `complement` | buy↔sell mismatch |
| `mint_merge` | onchain direction indicates mint/merge |
| `true_mismatch` | other directed mismatch |
| `unavailable` | receipt not classifiable / missing inputs |

Counted for rows with usable receipt status vocabulary as today (`receipt_status` ∈ ok/partial family per existing helpers).

### AggressorStratumClass (convention vs receipt aggressor)

| Value | Meaning |
|---|---|
| `agree` | Convention canonical-leg side matches receipt aggressor direction |
| `disagree` | Both present and conflict |
| `unavailable` | Maker/taker (or equivalent) aggressor evidence missing / unusable |

Must not invent `agree` when aggressor evidence is absent.

### SignedFlowKpiEvidence (append-only publication record)

Logical record persisted under slice `evidence/` (JSON and/or markdown receipt), not a required new DB table:

| Field | Type | Notes |
|---|---|---|
| `feature_version` | str | Version the latch will authorize |
| `proof_cohort_id` | str | Disposable cohort / DB identity cited at latch flip |
| `wallet_side_counts` | map[str,int] | `DisagreementClass` histogram |
| `aggressor_stratum_counts` | map[str,int] | `agree` / `disagree` / `unavailable` |
| `classifiable_n` | int | Wallet-side classifiable count (honest) |
| `shortfall_note` | str \| null | Required when n &lt; provisional ~1k |
| `a007_note` | str | Mint/merge deferred / unobserved |
| `a008_note` | str | Residual sample or unobserved/sparse |
| `recorded_at` | timestamptz | Evidence timestamp |

### Publish latch (runtime config)

| Field | Type | Notes |
|---|---|---|
| Latched `feature_version` | str (empty = none) | Env/config on `ArchiveSettings` |
| Active `ARCHIVE_FEATURE_VERSION` | str | Existing |

**Match rule**: Useful `signed_flow_kpi_published == true` iff latched version is non-empty **and** equals active `feature_version`.

### Useful λ-family (read path — gate input only)

No new Useful field keys. Existing producers for `kyle_lambda_*`, `lambda_percentile`, `size_over_implied_depth`, `buy_imbalance_1h` continue to use `useful_lambda_overweight_ready(signed_flow_kpi_published=…)`. Signed inputs are match-once convention legs after a two-outcome complementary fold onto the subject token.

| Before latch match | After latch match |
|---|---|
| `field_status=gated_lambda` | Gate no longer forced by unpublished KPI; thin inputs stay honest non-ok / null statuses |

## Lifecycle

1. Enrich disposable cohort with receipts (`onchain_direction`; maker/taker available at decode/audit time).
2. Run dual-stratum classification → write evidence pack (shortfall / A-007 / A-008 notes).
3. Operator sets publish latch to the documented `feature_version` (gap-register + evidence cite proof cohort).
4. Useful rematerialize for that `feature_version` honors latch in any environment.
5. Unlatch / version bump: new `feature_version` stays gated until a new evidence pack + latch for that version.

## Relationships

```text
DecodedFill (maker/taker, onchain_direction)
    → wallet-side DisagreementClass
    → AggressorStratumClass (vs convention canonical leg)

SignedFlowKpiEvidence ──documents──► Publish latch (feature_version)
Publish latch ──feeds──► UsefulBuildInputs.signed_flow_kpi_published
```
