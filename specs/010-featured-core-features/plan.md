# Implementation Plan: Featured Core Features (Phase B.1)

**Branch**: `010-featured-core-features` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: Clarified feature specification (`specs/010-featured-core-features/spec.md`, clarifications 2026-11-30), 007 featuring platform on `main` with receipt/fingerprint honesty evidence, root [`Data.md`](../../Data.md) §§1–6 Core + Delivery B.1, [`docs/research-archive-roadmap.md`](../../docs/research-archive-roadmap.md). Gap **G-052**. Does **not** close G-047–G-051.

## Summary

Deliver Data.md **§§1–6 Priority=`Core`** field ownership: a complete coverage matrix, honest producers (no fake arm success), and **MUST** materialize Core convenience snapshots on the existing `trade_features` grain under `feature_version` + order-as-of (extending 007’s MAY). Match-once Core aggregates fingerprint-dedupe (including maker+taker shared logs). Wallet/funding Core readiness stays gated on hydrate/funding honesty; λ overweight stays gated on G-050 KPI publish. Evidence: fixtures everywhere; disposable spot-check only for FP-dedupe and new live producers. No Useful catalog, labels, wash-Core promotion, or execution.

## Technical Context

**Language/Version**: CPython 3.11–3.13; syntax baseline 3.11 (unchanged).

**Primary Dependencies**: Existing stack — SQLAlchemy async Postgres, Alembic, Redis, pydantic-settings, prometheus-client, httpx. Reuse 007 archive enrichment, fingerprint, `trade_features` writers, signed-flow helpers. Test doubles: httpx.MockTransport / lightweight fakes; `unittest.mock` prohibited.

**Storage**: Extend `trade_features.payload` for Core derived fields; prefer no new tables. Add columns on `trades` / dims only if matrix proves payload/grain insufficient. Alembic revision only when schema changes are required. Redis unchanged for Core materialization.

**Testing**: pytest / pytest-asyncio; deterministic Core producer fixtures; fingerprint-dedupe unit tests; disposable Postgres spot-check for FP-dedupe / new live producers; matrix cover check; readiness fail-closed tests for wallet/funding and λ gates.

**Target Platform**: Linux (Ubuntu 24.04 x86_64 blocking) and Apple Silicon macOS, unchanged.

**Project Type**: Single Python package / long-running CLI monitoring + research archive service.

**Performance Goals**: Core materialization MUST NOT block observation emission or trades insert (async enrichment path). Preserve 5s poll and tape SLOs; no new unbounded per-fill external fan-out beyond 007 budgets.

**Constraints**: Research/monitoring only; dry-run may write features when archive+featuring on without Discord/Telegram; Complexipy ≤5; C901 ≤10; strict mypy/Pyright; Vulture; Black 100; no suppressions. Do not close G-047–G-051. Do not promote wash stats to Core. Burn-in DB never used as audit scratch.

**Scale/Scope**: One feature directory; extend `ingestor/archive/` producers, readiness helpers, matrix contract, tests, optional Alembic. Own G-052 through converge. Out of scope: `011` Useful, Phase C–D, execution, G-050 KPI publish, mint/merge hunt.

## Constitution Check

*GATE: Passed before Phase 0 research; re-checked after Phase 1 design.*

| Rule | Evidence | Result |
|---|---|---|
| I. Research and monitoring only | FR-015; no execution surfaces. | Pass |
| II. Truthful, source-grounded contracts | Matrix + readiness gates; no fake arm ok; Data.md-normative fields. | Pass |
| III. End-to-end evidence | Fixtures + narrow disposable spot-check; quickstart scenarios. | Pass |
| IV. Safe effects and durable records | Dry-run delivery rules preserved; insert non-blocking (FR-014). | Pass |
| V. Compatibility / reproducibility | Extends 007 grain; A0 identity / A1 markets join preserved; migrations when needed. | Pass |
| Spec Kit workflow | Explicit `SPECIFY_FEATURE_DIRECTORY=specs/010-featured-core-features`. | Pass |

No constitution exception is requested.

### Post–Phase 1 re-check

Design artifacts stay inside B.1 bounds, keep 007 ownership of G-047–G-051/T062 and G-050 KPI publish, and do not pull Phase C labels into Core acceptance. Gate remains **Pass**.

## Project Structure

### Documentation (this feature)

```text
specs/010-featured-core-features/
├── spec.md
├── plan.md                 # this file
├── research.md             # Phase 0
├── data-model.md           # Phase 1
├── quickstart.md           # Phase 1
├── contracts/
│   ├── core-coverage-matrix.md
│   ├── core-readiness.md
│   └── core-snapshots.md
├── checklists/
│   └── requirements.md
├── evidence/               # disposable spot-check receipts (later)
└── tasks.md                # Phase 2 ($speckit-tasks — not created here)
```

### Source Code (repository root)

```text
src/polymarket_insider_tracker/
├── config.py                 # feature_version / fingerprint_version already present
├── ingestor/archive/
│   ├── trade_features.py     # Core payload materialize + fully_enriched content
│   ├── fingerprint.py        # add match-once dedupe helper
│   ├── enrichment_arms.py    # hook Core snapshot fill after receipt/fingerprint
│   ├── core_producers.py     # NEW: derived Core field producers (staged)
│   └── core_readiness.py     # NEW: analysis-readiness gates
└── storage/
    ├── models.py             # only if matrix requires new columns
    └── repos.py              # snapshot helpers as needed
tests/ingestor/
├── test_core_*.py            # producers, readiness, matrix cover
└── test_fingerprint_*.py     # dedupe / shared strong log
scripts/                      # optional disposable spot-check export
alembic/versions/             # only if schema changes required
```

**Structure Decision:** Single-package extension of `ingestor/archive/` (Decision 9 in research.md). No new application top-level tree.

## Core field validation audit

**Living checklist:** [`evidence/core-field-validation-audit.md`](./evidence/core-field-validation-audit.md)  
**Goal:** Prove Core values match Data.md meaning (fixtures + disposable recompute), covering as many §§1–6 Core matrix rows as readiness allows. Scratch DB only; never burn-in.

### Waves (when)

| Wave | Timing | Scope |
| --- | --- | --- |
| **V0** | Every PR / CI touching Core | Matrix exact cover; `test_core_*` fixtures |
| **V1** | **Done 2026-12-01** (fixtures + dry-run + live 500/0 after `fully_enriched` Core backfill) | §2 single-trade recompute-vs-stored + FP match-once + edge fixtures |
| **V2** | **Done 2026-12-01** (live 500-eligible sample; 0 locator / join / gamma issues) | §1 locator/status honesty; §1+§3 markets trade-time join sample |
| **V3** | After §§3/5/6 derived producers ship | Promote `not_ready` → fixtures + recompute; flip matrix `ready` |
| **V4** | After 007 A-013/A-014 (or 010 equivalent) | Wallet/funding Core still gated until then; then stratified recompute |
| **V5** | After G-050 KPI publish | λ overweight gate only (no Core λ rows today) |

G-052 Closed requires matrix ready-or-two-gates **and** V1–V3 complete for every non-gated `ready` producer.

### How (methods)

- **F** fixtures — exact math / null rules  
- **R** disposable recompute-vs-stored (`scripts/core_field_recompute_spotcheck.py`)  
- **S** status honesty (null explained; no fake-ok)  
- **J** trade-time markets join (`known_at` ≤ `trade_ts`)  
- **G** gate fail-closed  
- **D** deferred until producer exists  

Field-family coverage, edge strata, and script list live in the evidence checklist (all 78 Core matrix rows mapped).

### V1 deliverables (scheduled now)

1. Expand §2 edge-case fixtures (SELL / price 0 / price 1 / empty window / shared FP / wash reject / missing end_date) — **done**.  
2. Ship `scripts/core_field_recompute_spotcheck.py` with disposable latch; dry-run path for CI; live path diffs `trade_features.payload["core"]` vs offline recompute — **done**.  
3. Append dated receipt under `evidence/` when run on scratch — **done** ([`evidence/core-field-recompute-20261201T233529Z.json`](./evidence/core-field-recompute-20261201T233529Z.json); prior empty cohort was pre-Core `live_as_of` only — rematerialized via `scripts/core_backfill_fully_enriched.py`).

### V2 deliverables

1. Ship `scripts/core_v2_join_honesty_spotcheck.py` (+ `core_v2_audit` helpers) — receipt locator honesty, markets as-of vs latest leak, gamma status vs asof presence, light tape identity sample — **done**.  
2. Live scratch receipt — **done** ([`evidence/core-v2-join-honesty-20261201T234824Z.json`](./evidence/core-v2-join-honesty-20261201T234824Z.json)).  
3. Note: `endDate` is present on as-of `raw_market_json` (500/500 in sample).  
4. Follow-on: wire trade-time `endDate` into §2 `secs_to_deadline` — **done**.  
5. Rematerialize under `ARCHIVE_FEATURE_VERSION=b.v2` via `scripts/core_rematerialize_snapshots.py` — **done on scratch** (500 live + 500 fully_enriched; V1 recompute [`evidence/core-field-recompute-20261202T000931Z.json`](./evidence/core-field-recompute-20261202T000931Z.json) 500/0). Legacy `b.v1` rows remain historical.

### V3 deliverables (wave A)

1. Market-context Core producers in `market_context_core` + shared `core_snapshot_build` (volumes, price_before/drift, knowability/deadline/proposal) — **done**.  
2. Default `ARCHIVE_FEATURE_VERSION=b.v3`; rematerialize + live recompute on scratch — **done** ([`evidence/core-field-recompute-20261202T001525Z.json`](./evidence/core-field-recompute-20261202T001525Z.json) 500/0; prior-print order stabilized by `trade_ts, fill_fingerprint, observation_id`).  
3. `outcome_rank_in_event` under `b.v5`; §5 + tape-only §6 under `b.v6`; gated wallet/funding status producer under `b.v7` (2026-12-02) — matrix stays `gated_wallet_funding`.

### Operator rule (ongoing)

Any later Core producer semantic change MUST follow [quickstart §5](./quickstart.md) (bump `feature_version` → scratch rematerialize → live **R** receipt). Do not treat old-pin `live_as_of` rows as validating new producer meaning.

## Complexity Tracking

> No constitution violations requiring justification.
