# Research: Signed-Flow Honesty

**Feature**: `013-signed-flow-honesty` | **Date**: 2026-12-18

## Decision 1 — Dual strata before any Useful latch

**Decision**: Publish evidence must include both:

1. **Wallet-side**: API `side` vs `onchain_direction` via existing `classify_disagreement` / `DisagreementClass`.
2. **Aggressor stratum**: convention canonical-leg API `side` vs receipt aggressor role when maker/taker evidence exists; otherwise `unavailable`.

Wallet-side alone is insufficient (clarify Q1 / FR-004).

**Rationale**: 007 forensics already showed ~100% wallet-side agree; that does not prove aggressor honesty. Data.md aggressor gate requires the second stratum.

**Alternatives considered**: Wallet-side-only publish — rejected in clarify. Inventing aggressor agree when maker/taker absent — forbidden.

## Decision 2 — Aggressor labels (stratum vocabulary)

**Decision**: Aggressor stratum uses a closed set `{agree, disagree, unavailable}` counted separately from wallet-side `DisagreementClass` (which keeps `complement` / `mint_merge` / `true_mismatch`).

- **agree**: convention-leg signed side matches receipt aggressor direction when maker/taker known.
- **disagree**: both known and conflict.
- **unavailable**: missing receipt aggressor evidence (or unusable receipt)—never mapped to agree.

**Rationale**: Spec US2; avoids overloading mint/merge classes into aggressor role scores.

**Alternatives considered**: Reuse full `DisagreementClass` for aggressor — rejected (mint/merge are decode classes, not aggressor outcomes).

## Decision 3 — Where aggressor evidence comes from

**Decision**: Prefer `DecodedFill.maker` / `DecodedFill.taker` from `receipt_decode` (already decoded; not currently persisted on `TradeModel`). Cohort KPI / fixtures pass maker/taker (or a derived aggressor side) into the classifier. Do **not** treat arrival order or convention alone as aggressor. Avoid Alembic unless implement proves persistence is required for the disposable proof; first choice is audit-time decode inputs + fixtures.

**Rationale**: Maker/taker already exist on decode path; trades only store `counterparty_wallets` + direction. Schema churn is out of scope if evidence can be scored without it.

**Alternatives considered**: Persist maker/taker columns now — deferred unless proof cannot run without it. Infer aggressor from `onchain_direction` alone — rejected (that is wallet-side stratum).

## Decision 4 — Explicit publish latch ≠ `SignedFlowKpi.publish()`

**Decision**:

- **Evidence pack**: dual-stratum histogram + rates + shortfall/A-007/A-008 notes under `specs/013-signed-flow-honesty/evidence/` and gap-register.
- **Useful overweight latch**: explicit `ArchiveSettings` field keyed by `feature_version` (e.g. env listing the published feature version, empty = unpublished). `useful_snapshot_build` sets `signed_flow_kpi_published` true **only** when active `ARCHIVE_FEATURE_VERSION` matches the latched version.
- Existing `SignedFlowKpi.publish()` / health gauge may still record sample-floor metrics for operators, but **must not** be the sole Useful flip and must not auto-flip from disagreement rates (clarify Q3).

**Rationale**: Clarify Q3/Q5; stop hard-coded `False` without silent auto-open.

**Alternatives considered**: Auto-flip when `can_publish()` and rates below ceiling — rejected. Cohort-id-gated latch on every rematerialize — rejected (Q5 chose feature_version scope).

## Decision 5 — Shortfall below ~1k

**Decision**: Allow evidence + latch when classifiable n &lt; `DEFAULT_PUBLISH_MIN_SAMPLE` (1000) **only** with an explicit shortfall note and real n. Dual strata still required. Do not fabricate volume. Adjust helpers so sample floor is advisory for evidence shortfall path, not a silent Useful auto-publish.

**Rationale**: Clarify Q2 / FR-002.

## Decision 6 — A-007 / A-008

**Decision**:

- **A-007** mint/merge: deferred/not blocking; evidence states empty/unobserved.
- **A-008** true_mismatch residual: required note in evidence pack (sample when rows exist; else unobserved/sparse); **does not** block latch (clarify Q4).

**Rationale**: Matches specify defaults + clarify.

## Decision 7 — Proof environment

**Decision**: Disposable featuring-audit / scratch only for live cohort KPI and latch rematerialize proofs. Never burn-in as audit DB. Cite proof cohort id in evidence when flipping the latch for a `feature_version`.

**Rationale**: FR-008; constitution IV; Q5.

## Decision 8 — Out of scope preserved

**Decision**: No wash exclusions; no λ→Core; no G-047–G-049 / G-051 / G-052 close claims; health degradation of signed-flow KPI must not redefine A0 tape `/ready` failure.

**Rationale**: FR-008; 007 Decision 11.
