# Implementation Plan: Signed-Flow Honesty (aggressor gate / λ KPI)

**Branch**: `013-signed-flow-honesty` | **Date**: 2026-12-18 | **Spec**: [spec.md](./spec.md)

**Input**: Clarified feature specification (`specs/013-signed-flow-honesty/spec.md`), existing `signed_flow_kpi.py` / Useful λ gates, 007 wallet-side forensics. Gap **G-050**. Does **not** close G-047–G-049 / G-051 / G-052; does **not** ship wash; does **not** promote λ→Core; A-007 remains deferred/not blocking.

## Summary

Close G-050 by (1) producing a **dual-stratum** signed-flow disagreement KPI on a disposable cohort (wallet-side API `side` vs `onchain_direction` **and** convention-leg vs receipt-aggressor, with honest `unavailable`), (2) recording append-only evidence with shortfall / A-007 / A-008 notes, and (3) replacing Useful’s hard-coded `signed_flow_kpi_published=False` with an **explicit publish latch keyed by `feature_version`** so λ-family overweight can leave `gated_lambda` after operators flip the latch—not from disagreement rates alone.

## Technical Context

**Language/Version**: CPython 3.11–3.13; syntax baseline 3.11 (unchanged).

**Primary Dependencies**: Existing archive stack — `signed_flow_kpi`, `receipt_decode` (`DecodedFill.maker`/`taker`), Useful `useful_lambda_overweight_ready` / `useful_snapshot_build`, `ArchiveSettings` / `ARCHIVE_FEATURE_VERSION`. No new external services. `unittest.mock` prohibited.

**Storage**: Latch is config/env (version-keyed). KPI evidence is append-only under this slice’s `evidence/` (+ gap-register notes). Trade tape columns stay additive-only. Convergence T028 required persisted `maker_wallet` / `taker_wallet` so Useful rematerialize can prefer the receipt taker; Alembic `010_receipt_maker_taker` adds those nullable columns. Follow-up signed-tape work pairs clean opposite legs, prefers a taker identified by any sibling receipt, derives fingerprint strength from `log_index`, and folds every two-outcome complement through shared `yes_equivalent_price`.

**Testing**: pytest for dual-stratum classifiers, latch match/mismatch vs `feature_version`, Useful rematerialize gated→ok after latch; disposable featuring-audit cohort job for SC-001–SC-005 evidence.

**Target Platform**: Linux (Ubuntu 24.04 x86_64 blocking) and Apple Silicon macOS, unchanged.

**Project Type**: Single Python package / research archive enrichment + Useful materialize path.

**Performance Goals**: KPI cohort job is offline/batch on disposable DB; Useful hot path only reads a boolean latch for the active `feature_version` (no cohort scan per trade).

**Constraints**: Research/monitoring only; Complexipy ≤5; C901 ≤10; Black 100; domain naming; never invent aggressor `agree`; never burn-in as scratch; dry-run for live RPC forensics; A-007 empty class stays an honesty note.

**Scale/Scope**: Narrow — dual-stratum KPI + versioned latch wiring + evidence pack + G-050 disposition. Out of scope: wash, Core λ, mint/merge hunt, G-047–G-049 / G-051 / G-052 close.

## Constitution Check

*GATE: Passed before Phase 0 research; re-checked after Phase 1 design.*

| Rule | Evidence | Result |
|---|---|---|
| I. Research and monitoring only | KPI + Useful readiness; no trading execution. | Pass |
| II. Truthful, source-grounded contracts | Dual strata; unavailable when aggressor missing; shortfall / A-007 / A-008 notes; no auto-publish from rates. | Pass |
| III. End-to-end evidence | Fixture gates + disposable cohort histogram + rematerialize before/after latch. | Pass |
| IV. Safe effects and durable records | Scratch / featuring-audit only for live proof; no notification delivery. | Pass |
| V. Compatibility / reproducibility | Latch keyed by `feature_version`; convention canonical leg unchanged; additive/config-only preferred. | Pass |
| Spec Kit workflow | `SPECIFY_FEATURE_DIRECTORY=specs/013-signed-flow-honesty`. | Pass |

No constitution exception is requested.

### Post–Phase 1 re-check

Design separates **evidence publication** (dual-stratum pack) from **Useful overweight latch** (explicit env/config match on `feature_version`), keeps A-007/A-008 non-blocking with required notes, and does not redefine convention as aggressor truth. Gate remains **Pass**.

## Project Structure

### Documentation (this feature)

```text
specs/013-signed-flow-honesty/
├── spec.md
├── plan.md                 # this file
├── research.md             # Phase 0
├── data-model.md           # Phase 1
├── quickstart.md           # Phase 1
├── tasks.md                # Phase 2 ($speckit-tasks)
├── contracts/
│   └── signed-flow-honesty.md
├── checklists/
│   └── requirements.md     # author-owned
└── evidence/               # dual-stratum KPI + latch rematerialize receipts (implement)
```

### Source Code (repository root)

```text
src/polymarket_insider_tracker/
├── archive_defaults.py              # optional default empty latch version
├── config.py                        # ArchiveSettings publish-latch field(s)
└── ingestor/archive/
    ├── signed_flow_kpi.py           # wallet-side + aggressor stratum; shortfall-aware evidence helpers
    ├── useful_snapshot_build.py     # stop hard-coding False; honor latch for feature_version
    ├── useful_readiness.py          # unchanged gate semantics (input must be honest)
    ├── useful_signed_flow.py        # unchanged producers once latch fed
    ├── convention_canonical.py      # match-once, prefer taker, clean opposite-leg pairing
    ├── signed_flow_yes_fold.py      # two-outcome complementary fold onto the subject token
    ├── market_context_core.py       # shared yes_equivalent_price for any two-outcome complement
    ├── receipt_decode.py            # maker/taker already on DecodedFill (aggressor input)
    └── enrichment_health.py         # keep disagreement counters; do not auto-flip Useful latch

tests/ingestor/
├── test_signed_flow_kpi.py          # extend dual-stratum + shortfall publish rules
├── test_useful_readiness.py         # latch true/false
├── test_useful_producer_honesty.py  # λ family after latch
└── (+ latch match tests as needed)

scripts/   # thin disposable cohort dual-stratum evidence exporter (T011; not burn-in)
```

**Structure Decision**: Extend existing signed-flow / Useful paths; prefer config latch over new tables.

## Complexity Tracking

> None — no constitution violations.
