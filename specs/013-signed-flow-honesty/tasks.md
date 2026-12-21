# Tasks: Signed-Flow Honesty (aggressor gate / λ KPI)

**Input**: Design documents from `specs/013-signed-flow-honesty/`  
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/signed-flow-honesty.md](./contracts/signed-flow-honesty.md), [quickstart.md](./quickstart.md)  
**Gaps**: **G-050** Closed — 013 owns publishable dual-stratum KPI + Useful λ latch; does **not** close G-047–G-049 / G-051 / G-052; wash out of scope; A-007 deferred/not blocking  
**Tests**: Included — Spec SC-001–SC-005 / Independent Tests and constitution III  
**Analyze remediations**: 2026-12-18 (I1/U1/U2/T1/U3 + C1 checklist stub)  
**Activate**: `SPECIFY_FEATURE_DIRECTORY=specs/013-signed-flow-honesty`

## Format: `[ID] [P?] [Story?] Description`

---

## Phase 1: Setup

**Purpose**: Slice hygiene and evidence home

- [X] T001 Confirm activation docs in [README.md](./README.md) and [specs/README.md](../README.md); G-050 points at this slice in [specs/audit/gap-register.md](../audit/gap-register.md)
- [X] T002 [P] Create [evidence/](./evidence/) with a short README (scratch-only disposable receipts; never burn-in; cite proof cohort + `feature_version` on latch)

---

## Phase 2: Foundational (Blocking)

**Purpose**: Aggressor stratum classifier + versioned latch config before story wiring

**⚠️ CRITICAL**: No Useful latch or cohort evidence close until aggressor stratum + latch settings exist

- [X] T003 [P] Add failing tests for aggressor stratum (`agree` / `disagree` / `unavailable`; never invent agree) in `tests/ingestor/test_signed_flow_kpi.py`
- [X] T004 [P] Add failing tests for publish-latch match: empty / mismatched `feature_version` → unpublished; exact match → published, in `tests/ingestor/test_useful_readiness.py` or a dedicated latch helper test under `tests/ingestor/`
- [X] T005 Implement aggressor-stratum classifier + dual-stratum histogram helpers in `src/polymarket_insider_tracker/ingestor/archive/signed_flow_kpi.py` per [contracts/signed-flow-honesty.md](./contracts/signed-flow-honesty.md) (FR-001, FR-004; Complexipy ≤5)
- [X] T006 Add `ArchiveSettings` publish-latch field keyed by `feature_version` (empty = unpublished) in `src/polymarket_insider_tracker/config.py` (+ default in `src/polymarket_insider_tracker/archive_defaults.py` if needed); document env name in [contracts/signed-flow-honesty.md](./contracts/signed-flow-honesty.md)
- [X] T007 Implement latch resolution helper (active `feature_version` vs latched version → bool) used by Useful build; keep `SignedFlowKpi.publish()` / health gauges from auto-flipping Useful (clarify Q3) in `src/polymarket_insider_tracker/ingestor/archive/` (prefer small module or `signed_flow_kpi.py` + `enrichment_health.py` boundary)

**Checkpoint**: Dual-stratum helpers + latch config unit-testable; Useful still hard-coded until US3

---

## Phase 3: User Story 1 — Operators can publish a signed-flow disagreement KPI (Priority: P1) 🎯 MVP

**Goal**: Disposable cohort yields versioned dual-stratum histogram + honesty notes  
**Independent Test**: Cohort job/fixtures produce wallet-side + aggressor counts; shortfall/A-007/A-008 notes supported

### Tests

- [X] T008 [P] [US1] Extend `tests/ingestor/test_signed_flow_kpi.py` for wallet-side histogram + shortfall-aware evidence summary (real n; no fake volume) (FR-002)
- [X] T009 [P] [US1] Assert A-007 empty `mint_merge` and A-008 residual/unobserved notes are representable on the evidence summary object/helpers in `tests/ingestor/test_signed_flow_kpi.py` (FR-007, FR-007a)

### Implementation

- [X] T010 [US1] Wire evidence-summary builder (counts, rates, shortfall/A-007/A-008 fields, proof cohort + `feature_version`) in `src/polymarket_insider_tracker/ingestor/archive/signed_flow_kpi.py` (or adjacent thin module) — this is the **evidence pack**, not the Useful publish latch
- [X] T011 [US1] Add disposable cohort exporter under `scripts/` that classifies scratch rows into both strata without contacting burn-in; write receipt under [evidence/](./evidence/) per [quickstart.md](./quickstart.md)
- [X] T012 [US1] Run or dry-document first dual-stratum **evidence pack** under [evidence/](./evidence/) (classifiable n + shortfall/A-007/A-008 notes); include at least one worked aggressor-stratum example when any maker/taker rows exist, else note none observed (SC-001, SC-002)

**Checkpoint**: MVP — dual-stratum evidence pack can be produced without Useful latch flip

---

## Phase 4: User Story 2 — Convention leg is not claimed as aggressor truth (Priority: P1)

**Goal**: Tape convention unchanged; aggressor stratum distinct and honest  
**Independent Test**: Convention canonical-leg fixtures unchanged; aggressor unavailable when maker/taker absent

### Tests

- [X] T013 [P] [US2] Re-affirm `tests/ingestor/test_core_signed_flow_gates.py` (or adjacent) that arrival order is not aggressor and convention canonical legs still use API `side` (FR-003)
- [X] T014 [P] [US2] Fixture: maker/taker present → agree/disagree scored; absent → `unavailable` only, in `tests/ingestor/test_signed_flow_kpi.py` (FR-004)

### Implementation

- [X] T015 [US2] Ensure aggressor classifier consumes convention canonical-leg side + decode maker/taker (or fixture aggressor side) without persisting new trade columns unless proof cannot run without them ([research.md](./research.md) Decision 3)
- [X] T016 [US2] Confirm market-tape signed aggregates paths (`useful_tape_metrics` / convention helpers) are untouched except via existing canonical-leg APIs—edit only if a failing test proves drift (FR-003)

**Checkpoint**: Aggressor honesty separated from convention tape

---

## Phase 5: User Story 3 — Useful λ overweight flips only after publish (Priority: P1)

**Goal**: Replace hard-coded `signed_flow_kpi_published=False`; honor versioned latch  
**Independent Test**: Latch off → `gated_lambda`; latch matches `feature_version` → gate not forced by unpublished KPI; 0 `ok`+null

### Tests

- [X] T017 [P] [US3] Extend `tests/ingestor/test_useful_readiness.py` / producer honesty tests so latch false → `gated_lambda` and latch true → ready (FR-005)
- [X] T018 [P] [US3] Assert Useful λ family never `ok`+null when values absent after latch-enabled build in `tests/ingestor/test_useful_producer_honesty.py` (FR-006, SC-004)

### Implementation

- [X] T019 [US3] Replace hard-coded `signed_flow_kpi_published=False` in `src/polymarket_insider_tracker/ingestor/archive/useful_snapshot_build.py` with **publish-latch** resolution against active archive `feature_version` (FR-005, FR-005a) — distinct from writing the evidence pack
- [X] T020 [US3] Thread settings/publish-latch into Useful build call path (enrichment context or settings read) without inventing λ numerics (FR-006)
- [X] T021 [US3] Disposable rematerialize proof: publish latch unset then set for documented `feature_version` (after FR-004 evidence pack exists); append before/after receipt under [evidence/](./evidence/) (SC-003, SC-004)

**Checkpoint**: G-050 Useful wiring closable after evidence + latch flip

---

## Phase 6: Polish & Cross-Cutting

**Purpose**: Gap disposition, docs, verification

- [X] T022 Update [specs/audit/gap-register.md](../audit/gap-register.md) G-050 with publish status, proof cohort, A-007 deferral, A-008 residual disposition; do **not** close G-047–G-049 / G-051 / G-052 (FR-008, FR-009, SC-005)
- [X] T023 [P] Refresh [README.md](./README.md) / [quickstart.md](./quickstart.md) with actual env latch name and evidence paths
- [X] T024 Run quickstart deterministic pytest set; fix Complexipy ≤5 / C901 ≤10 / Ruff / Black on touched files
- [X] T025 Confirm domain-naming grep clean for new identifiers in `src tests scripts` (no `ruleN` / `sectionN` / `USN` type names)
- [X] T026 [P] Confirm signed-flow KPI degraded/unpublished does **not** redefine A0 tape `/ready` failure (007 Decision 11): regression assert or documented health-boundary check in `tests/` / [contracts/signed-flow-honesty.md](./contracts/signed-flow-honesty.md)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Start immediately
- **Foundational (Phase 2)**: After Setup — **blocks** all user stories
- **US1 / US2 / US3**: After Foundational; US1 evidence before US3 latch flip proof; US2 can parallel US1 once T005 exists
- **Polish**: After US1–US3 desired scope

### User Story Dependencies

- **US1**: After Phase 2 — dual-stratum evidence MVP
- **US2**: After T005 — convention vs aggressor honesty (parallelizable with US1 tests)
- **US3**: After latch helper (T006/T007) + preferably US1 evidence receipt before live latch flip (T021)

### Parallel Opportunities

- T002 ∥ T001 (docs)
- T003 ∥ T004 (failing tests)
- T008 ∥ T009; T013 ∥ T014; T017 ∥ T018
- US1 classifier tests ∥ US2 convention regression once foundational classifiers land

---

## Parallel Example: Foundational

```bash
# Failing tests in parallel:
Task: "Aggressor stratum tests in tests/ingestor/test_signed_flow_kpi.py"
Task: "Latch match tests under tests/ingestor/"
```

---

## Implementation Strategy

### MVP First (US1)

1. Phase 1 + Phase 2  
2. Phase 3 (dual-stratum evidence)  
3. **STOP** — validate evidence pack without Useful latch  

### Incremental close of G-050

1. US2 aggressor honesty fixtures  
2. US3 latch wiring + rematerialize proof  
3. Polish gap-register + verify  

### Suggested MVP scope

US1 evidence path + foundational latch/classifier — Useful flip is required for G-050 close but can follow immediately after MVP evidence.

---

## Phase 7: Convergence

- [X] T027 Make market-tape signed aggregates (`buy_imbalance`, `signed_flow_usdc`, Kyle λ / depth / percentile) use API `side` on the fingerprint-deduped convention canonical leg, with a fixture that a shared-fingerprint maker/taker pair is counted once per FR-003 (partial)
- [X] T028 Select that canonical leg by the locked convention (prefer taker when the receipt identifies the taker, else Collection tape-order) and never treat first-arrived / newest-first load order as aggressor per US2/AC1 (partial)
- [X] T029 Emit explicit zero counts for unobserved wallet-side and aggressor classes, including `unavailable`, in the dual-stratum evidence pack per SC-002 (partial)

## Phase 8: Convergence

- [X] T030 Make Useful signed λ / imbalance fold every two-outcome complementary market, or document and test that only literal Yes/No labels fold, so Data.md binary signed-flow claims match executable behavior per Constitution II (partial)
- [X] T031 Record pairing, sibling-taker identity, `log_index` fingerprint strength, and Yes/No fold in the slice spec/plan/tasks, or remove that unrequested signed-flow aggregation work per Constitution V (unrequested)
