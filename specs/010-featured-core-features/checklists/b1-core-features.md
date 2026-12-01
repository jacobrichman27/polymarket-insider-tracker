# B.1 Core Features Requirements Checklist: Featured Core Features

**Purpose**: Before coding, check that the written B.1 requirements are clear and complete enough to build from. This is a review of the *docs*, not a test that the code works yet.  
**Created**: 2026-11-30  
**Feature**: [spec.md](../spec.md) · [plan.md](../plan.md) · [research.md](../research.md)

**Note**: This is a reviewer-owned requirements-quality checklist.  
**Review Ownership**: You (the repository owner of this fork), or someone you designate, decide each `[x]` (constitution 2.1.0).  
**Marker Semantics**: `[x]` means “this requirement is written clearly enough.” It does **not** mean the feature is implemented.  
**Implementation Gate**: Agents must not tick these boxes for you.

**Focus**: Phase B.1 Core §§1–6 delivery (coverage matrix, honest producers, Core snapshots, fingerprint dedupe, gated wallet/funding and λ). **Depth**: Standard.

## Scope & Out of Bounds

- [x] CHK001 Does B.1 clearly limit the inventory to Data.md **§§1–6** Priority=`Core` (excluding §§7–8 labels / Phase C)? [Completeness, Research Decision 1; Contract §core-coverage-matrix]
- [x] CHK002 Are Useful/Optional catalog completion, wash-adjusted Core promotion, trading execution, and closing G-047–G-051 explicitly out of acceptance? [Completeness, Spec §FR-011–FR-013; Plan §Summary]
- [x] CHK003 Is Core materialization required to stay **non-blocking** relative to observation emission and trades insert? [Clarity, Spec §FR-014]



## Coverage Matrix & Finish Line

- [x] CHK004 Is every §§1–6 Core row required to appear in the coverage matrix with producer, grain, Partial/null rule, readiness, and evidence columns? [Completeness, Spec §FR-001; Contract §core-coverage-matrix]
- [x] CHK005 Is G-052 / slice completion locked as matrix complete **and** every row either analysis-ready **or** under only the two explicit gates (wallet/funding honesty; λ overweight)? [Measurability, Spec §Clarifications, §FR-001a]
- [x] CHK006 Are intermediate staged merges allowed **without** claiming G-052 Closed? [Clarity, Spec §Clarifications; Plan §Summary]
- [x] CHK007 Is `not_ready` forbidden at G-052 close except via conversion to a locked gate? [Edge Case, Contract §core-coverage-matrix]



## Honest Producers & Statuses

- [x] CHK008 Are fake arm-success / unexplained-null Core fields rejected for markets, receipt, funding, and hydrate paths? [Completeness, Spec §FR-002; US2]
- [x] CHK009 Is degrade-from-bottom / `skipped_budget` honesty preserved from 007 for Core dependents? [Consistency, Spec §US2 §4]
- [x] CHK010 Are A0/A1/007 inherited Core facts allowed as `ready` only when listed on the matrix with evidence (no silent omission)? [Consistency, Contract §core-coverage-matrix]



## Snapshots, Fingerprint & Order-As-Of

- [x] CHK011 Is Core convenience snapshot delivery a **MUST** on the existing `trade_features` grain (007 MAY insufficient)? [Clarity, Spec §FR-003; Contract §core-snapshots]
- [x] CHK012 Are `feature_version`, `fingerprint_version`, and `order_as_of_contract` required for order-/match-sensitive Core writes, with frozen `live_as_of` immutable? [Completeness, Spec §FR-004; Research Decision 5]
- [x] CHK013 Is maker+taker shared strong-log **fingerprint dedupe** required for match-once Core aggregates? [Completeness, Spec §FR-005; Research Decision 6]
- [x] CHK014 Are weak-only match-once results barred from primary readiness unless sensitivity-labeled? [Clarity, Spec §FR-006]



## Gated Families (Wallet/Funding & λ)

- [x] CHK015 Must wallet/funding Core readiness fail closed until A-013/A-014 (or equivalent) honesty evidence, while still appearing on the matrix? [Completeness, Spec §FR-007–FR-008]
- [x] CHK016 Must λ / signed-imbalance **overweight** stay gated on 007/G-050 KPI publish, with convention API `side` on fingerprint-deduped canonical leg otherwise? [Consistency, Spec §FR-009–FR-010; US5]
- [x] CHK017 Is mint/merge unobserved explicitly **not** a blocker for non-λ Core acceptance and **not** an excuse to skip the λ gate? [Edge Case, Spec §US5 §3]



## Evidence & Safety

- [x] CHK018 Is the evidence bar locked as deterministic fixtures for every non-gated producer plus disposable spot-check only for FP-dedupe and new live producers? [Measurability, Spec §FR-016; Clarifications]
- [x] CHK019 Is burn-in / application DB forbidden as audit scratch, with disposable safety latch required? [Safety, Spec §Assumptions; Quickstart]
- [x] CHK020 Are dry-run notification / no-execution rules restated for Core materialization? [Consistency, Spec §FR-015; Constitution IV]



## Notes

- Reviewer: tick `[x]` only for requirements quality, never for implementation progress.
- After review, agents may proceed to `$speckit-tasks` / implement; unchecked items should be resolved in spec/plan before coding that area.
- **2026-11-30:** Owner approved CHK001–CHK020. Post-analyze remediations landed (wave-1 §2 field list; FR-006 weak-sensitivity readiness test; FR-011 wash≠Core denominator assert).

