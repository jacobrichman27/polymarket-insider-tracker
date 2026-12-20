# Signed-Flow Honesty Requirements Checklist (G-050)

**Purpose**: Review whether the written 013 requirements are clear enough to implement from. This checklist tests the *docs*, not the code.  
**Created**: 2026-12-18  
**Updated**: 2026-12-19 (clearer wording; same criteria)  
**Feature**: [spec.md](../spec.md) · [plan.md](../plan.md) · [research.md](../research.md) · [contracts/signed-flow-honesty.md](../contracts/signed-flow-honesty.md)

**Note**: Reviewer-owned requirements-quality checklist.  
**Review Ownership**: You (the repository owner of this fork), or someone you designate, decide each `[x]` (constitution).  
**Marker Semantics**: `[x]` means “this requirement is written clearly enough.” It does **not** mean the feature is implemented.  
**Implementation Gate**: Agents must not tick these boxes for you.

**Focus**: Two signed-flow evidence tables, an explicit operator latch keyed by `feature_version`, convention is not aggressor truth, and honest notes for mint/merge (A-007) and mismatch residual (A-008). **Depth**: Standard.

## Term definitions

- **013**: This slice, `013-signed-flow-honesty`. It owns closing **G-050**.
- **G-050**: Gap that Useful λ / imbalance / depth must not be treated as first-class until signed-flow disagreement is measured and published honestly.
- **G-047–G-049 / G-051 / G-052**: Other open archive/Core gaps. Closing G-050 does **not** close these.
- **Useful**: Research fields that may be stored early but stay gated until their honesty rules pass. λ / signed imbalance / depth live here, not in Core.
- **Core**: Higher-trust convenience fields used as primary analysis inputs. 013 does **not** promote λ rows to Core.
- **λ / imbalance / depth**: Useful signed-flow family (`kyle_lambda_`*, `buy_imbalance_1h`, `lambda_percentile`, `size_over_implied_depth`).
- `gated_lambda`: Status meaning those λ-family fields are not analysis-ready because signed-flow honesty is not yet latched.
- `gated_wash`: Status meaning wash-cleaned volume/share fields are not analysis-ready because wash exclusions are incomplete.
- **Wash exclusions**: Rules that drop suspected self-dealing fills from volume stats. Out of scope for 013; wash stays `gated_wash`.
- **Evidence pack**: Saved dual-table histogram + honesty notes for a disposable cohort. Writing it does **not** open Useful overweight.
- **Publish latch**: Explicit operator/config switch keyed by `feature_version`. Disagreement rates alone must not flip it.
- `feature_version`: Version stamp of the feature definitions that produced a `trade_features` row (for example `b.v20`). The latch is keyed to this stamp.
- **Wallet-side table**: Histogram of API `side` vs on-chain direction. Labels: `agree`, `complement`, `mint_merge`, `true_mismatch`, `unavailable`.
- **Aggressor**: The side that took liquidity (maker vs taker) when a receipt shows it. Distinct from the tape convention.
- **Aggressor table**: Histogram of convention canonical leg vs receipt aggressor when known. Labels: `agree`, `disagree`, `unavailable`. Missing maker/taker must be `unavailable`, never invented `agree`.
- **Convention canonical leg**: The fingerprint-deduped tape leg used for signed totals (prefer taker if known, else the Collection tape-order rule). Arrival order is not aggressor truth.
- **Useful overweight**: Letting the λ-family leave `gated_lambda` after the publish latch matches the active `feature_version`.
- **Classifiable fill**: An enriched fill whose receipt is usable enough to assign a wallet-side disagreement label (typically `receipt_status` in `{ok, partial}` with direction present).
- **Shortfall**: Cohort has fewer than about 1,000 classifiable fills. A latch is still allowed only with an honest note and the real count.
- **A-007**: Mint/merge disagreement class. Unobserved mint/merge stays deferred; the evidence pack must say so when empty. Hunting mint/merge is not required to close 013.
- **A-008**: Review of `true_mismatch` rows for decoder bugs vs real anomalies. The evidence pack needs a residual note (including “unobserved/sparse”). That review does **not** block the latch.
- **Proof cohort**: The named disposable dataset used to build the evidence pack. Cite it when flipping the latch; do not require a second KPI on burn-in.
- **Rematerialize**: Rebuild `trade_features` (including Useful) for a `feature_version` after inputs or gates change.
- `ok` **with a null value**: Forbidden honesty failure: status says ready while the numeric field is empty.
- **Scratch / featuring-audit**: Disposable local database used for live proofs. Never use the real research (**burn-in**) database as the audit DB.
- **Gap-register**: `specs/audit/gap-register.md`. Operators should find G-050 status and the latch decision there plus slice evidence, without reading code.
- **A0 tape** `/ready`: Health signal for the base trades tape. A degraded or unpublished signed-flow KPI must not change that failure rule (007 Decision 11).

## Scope and out of bounds

- [x] CHK001 Do the docs say 013 owns closing G-050, while leaving G-047–G-049, G-051, and G-052 open? [Completeness, Spec §FR-008]
- [x] CHK002 Do the docs keep wash exclusions, promoting λ to Core, using burn-in as the audit database, and hunting mint/merge (A-007) out of this slice’s acceptance? [Completeness, Spec §Clarifications, §FR-007–FR-008]
- [x] CHK003 Do the docs separate the **evidence pack** from the **publish latch**, so disagreement rates alone cannot open Useful overweight? [Clarity, Spec §FR-005; Research Decision 4]

## Dual-table evidence pack

- [x] CHK004 Do the docs require **both** tables before the latch may flip: (1) wallet-side API `side` vs on-chain direction, and (2) convention leg vs receipt aggressor? [Completeness, Spec §FR-004, US1 Independent Test]
- [x] CHK005 Do the docs lock the aggressor table to `agree`, `disagree`, and `unavailable`, and forbid counting missing maker/taker evidence as `agree`? [Clarity, Spec §FR-004; Contract §Aggressor stratum]
- [x] CHK006 If the disposable cohort has fewer than about 1,000 classifiable fills, do the docs still allow a latch only with an honest shortfall note and the real count—and still require both tables? [Measurability, Spec §FR-002, Edge Cases]
- [x] CHK007 Do the docs require the evidence pack to include (a) an A-007 mint/merge note when that class is empty, and (b) an A-008 mismatch residual note, while stating that an unfinished A-008 review does **not** block the latch? [Completeness, Spec §FR-007, §FR-007a]
- [x] CHK008 Do the docs require at least one worked aggressor example when maker/taker rows exist, or an honest “none observed” note when they do not? [Completeness, Spec §SC-002; tasks T012]

## Publish latch and Useful wiring

- [x] CHK009 Do the docs require an explicit latch keyed by `feature_version`, cite the proof cohort in evidence, and apply that latch to every rematerialize of that version (no second burn-in KPI)? [Clarity, Spec §FR-005, §FR-005a]
- [x] CHK010 After the latch matches, do the docs still forbid λ / imbalance / depth from being `ok` with a null value when inputs are missing? [Consistency, Spec §FR-006, §SC-004]
- [x] CHK011 Do the docs forbid leaving Useful permanently hard-coded as unpublished (`signed_flow_kpi_published=False`) after this slice lands? [Clarity, Spec §US3, §FR-005]

## Convention is not aggressor truth

- [x] CHK012 Do the docs keep market-tape signed totals on API `side` of the fingerprint-deduped convention canonical leg, and state that arrival order is not aggressor truth? [Consistency, Spec §FR-003, US2]
- [x] CHK013 Do the docs say the wallet-side table **alone** is not enough to authorize the publish latch? [Clarity, Spec §FR-004]

## Safety and operator visibility

- [x] CHK014 Can an operator find G-050 status and the latch decision in the gap-register and slice evidence without reading code? [Completeness, Spec §FR-009, §SC-005]
- [x] CHK015 Do the docs say a degraded or unpublished signed-flow KPI must not change A0 tape `/ready` failure behavior (007 Decision 11)? [Edge Case, Spec §Edge Cases; Contract §Health]
- [x] CHK016 Do the docs require live cohort proofs to use disposable featuring-audit / scratch only, never the burn-in database as the audit DB? [Clarity, Spec §Assumptions, §FR-008]
