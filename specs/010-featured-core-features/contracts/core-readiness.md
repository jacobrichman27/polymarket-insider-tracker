# Contract: Core Analysis Readiness

**Feature**: `010-featured-core-features`  
**Owns**: FR-005, FR-006, FR-008, FR-009, FR-010, FR-016, SC-003–SC-006, SC-009

## Gates

| Gate | Pass when | Fail closed when |
| --- | --- | --- |
| Match-once Core aggregate (strong) | Locked strong fingerprint rematerialize; observations sharing strong material counted once | Observation double-count of shared strong logs |
| Match-once Core aggregate (weak-only) | Explicitly labeled `sensitivity_only` (or equivalent) stratum under locked `fingerprint_version` | Weak-only keys presented as primary Core-ready without sensitivity label (FR-006) |
| Order-dependent Core | Declared `order_as_of_contract`; no silent mix in one primary study | Reading stale `live_as_of` strength after locators without `fully_enriched` |
| Wallet/funding Core | Honesty evidence receipt (007 A-013/A-014 or 010 equivalent) + stratification statuses present | Missing honesty receipt; unlabeled lifetime↔archive hybrid |
| λ / signed-imbalance overweight | Published signed-flow disagreement KPI per 007/G-050 | Agree-only wallet-side sample alone; mint/merge absence used as excuse to skip |

## Evidence

- **Fixtures:** required for every non-gated Core producer.  
- **Disposable spot-check:** required for fingerprint-dedupe match-once and new live enrichment producers; scratch DB + safety latch; not a full Core-field cohort audit.  
- **Burn-in DB:** never used as scratch.

## Convention signed inputs

Market-tape signed inputs that are not “overweight λ” still MUST use API `side` on the fingerprint-deduped convention canonical leg. Arrival-order-as-aggressor is rejected.
