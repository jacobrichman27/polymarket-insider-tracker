# Feature Specification: Signed-Flow Honesty (aggressor gate / λ KPI)

**Feature Branch**: `013-signed-flow-honesty`

**Created**: 2026-12-18

**Status**: Draft — ready for clarify

**Input**: User description: "Close G-050 signed-flow / aggressor honesty: publish a versioned disagreement KPI (API side vs on-chain direction; convention canonical leg vs receipt aggressor when available) so λ / signed imbalance / depth Useful fields can leave gated_lambda overweight when the gate passes—without treating convention as aggressor truth."

## Clarifications

### Session 2026-12-18 (specify defaults)

- Q: New slice vs reopen 007? → A: **New narrow slice `013`.** 007 keeps platform ownership (G-047–G-051 / T062). This slice owns **G-050 close criteria**: publishable signed-flow KPI + wiring Useful λ overweight readiness when that KPI is published for the deployed cohort/`feature_version`.
- Q: Promote λ to Core? → A: **No.** λ / imbalance / depth stay Useful. Do not reopen G-052 Core catalog acceptance for these rows.
- Q: Mint/merge (A-007) required to close? → A: **No — remains deferred/not blocking** (per 007 evidence 2026-12-01). Unobserved mint/merge must stay an explicit honesty note, not a silent “agree=100%” claim.
- Q: Wash exclusions? → A: **Out of scope.** Wash families stay `gated_wash` until a separate wash slice.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Operators can publish a signed-flow disagreement KPI (Priority: P1)

As a research operator, I can run a disposable featuring-audit (or equivalent scratch) cohort of enriched fills with receipts and get a **versioned** disagreement histogram—not a one-off notebook—so λ overweight is gated on measured convention error, not hope.

**Why this priority**: Data.md locks the aggressor gate: convention-signed λ is soft until disagreement classes are labeled and a KPI is published for the deployed enrichment cohort.

**Independent Test**: On a disposable cohort (≥ provisional ~1k classifiable `receipt_status∈{ok,partial}` fills, or the largest available with an honest shortfall note), produce a persisted histogram of disagreement classes (`agree` / `complement` / `mint_merge` / `true_mismatch` / `unavailable`) plus documented rates; evidence is append-only under this slice.

**Acceptance Scenarios**:

1. **Given** enriched fills with usable receipt direction, **When** the KPI job/audit runs, **Then** each classifiable row maps to exactly one locked disagreement class and contributes to a published histogram for a named cohort/`feature_version`.
2. **Given** rows where direction cannot be classified, **When** counted, **Then** they appear as `unavailable` (or equivalent locked class)—not dropped from the denominator without disclosure.
3. **Given** mint/merge remains unobserved, **When** evidence is written, **Then** the receipt states A-007 is still deferred and does **not** claim full decoder coverage of that class.

---

### User Story 2 - Convention leg is not claimed as aggressor truth (Priority: P1)

As a researcher, market-tape λ / imbalance continue to use API `side` on the fingerprint-deduped convention canonical leg, and when a receipt exposes maker/taker (or equivalent aggressor evidence), the KPI separately measures convention-leg vs that evidence—so we never treat arrival order or convention alone as aggressor truth.

**Why this priority**: Public trades API has no aggressor role; confusing convention with truth is exactly what G-050 forbids before overweighting.

**Independent Test**: Fixtures prove tape aggregates still select the convention canonical leg; KPI path records convention-vs-receipt aggressor outcomes when both are available; absence of aggressor evidence does not invent agreement.

**Acceptance Scenarios**:

1. **Given** a fingerprint-shared maker/taker pair, **When** signed tape aggregates are computed, **Then** they still use the locked convention (prefer taker if known else Collection tape-order rule)—never “first arrived = aggressor.”
2. **Given** a receipt that identifies aggressor/maker–taker, **When** KPI classification runs, **Then** convention-leg vs receipt aggressor is scored as its own measurable stratum (agree / disagree / unavailable)—distinct from wallet-side API `side` vs `onchain_direction` alone.
3. **Given** no aggressor evidence on the receipt, **When** KPI runs, **Then** that stratum is `unavailable` (honest), not silently counted as agree.

---

### User Story 3 - Useful λ overweight flips only after publish (Priority: P1)

As a researcher rematerializing Useful, λ-family fields stay `gated_lambda` until the signed-flow KPI is **published** for the active `feature_version`/cohort; after publish, overweight readiness may become `ok` without inventing values when windows are thin.

**Why this priority**: Today Useful build hard-wires `signed_flow_kpi_published=False`, so λ never leaves the gate even if evidence exists. Closing G-050 requires both evidence **and** an honest publish switch.

**Independent Test**: With publish=false, Useful λ statuses remain `gated_lambda`; after a controlled publish for the test cohort/version, rematerialize shows `ok` (or honest null statuses when inputs missing)—never `ok`+null for the family when values are absent.

**Acceptance Scenarios**:

1. **Given** KPI not published for the active version/cohort, **When** Useful is built, **Then** `kyle_lambda_*`, `lambda_percentile`, `size_over_implied_depth`, and `buy_imbalance_1h` stay `gated_lambda` (values may still persist under gate).
2. **Given** KPI published for that version/cohort, **When** Useful is rematerialized, **Then** overweight readiness is no longer forced to `gated_lambda` solely for lack of publish.
3. **Given** published KPI but thin/null λ inputs, **When** Useful is built, **Then** field honesty remains non-`ok`+null (explainable null / missing-input statuses as already contracted)—publish does not invent numbers.

---

### Edge Cases

- Cohort smaller than provisional ~1k classifiable rows: publish is allowed only with an explicit shortfall note and still-labeled classes; do not fake volume.
- `true_mismatch` residual: sample and document decoder bug vs real anomaly ceilings before treating the gate as “clean” (A-008).
- Complement disagreements: counted and labeled; not treated as silent success.
- Dry-run / scratch only for live RPC forensics; never burn-in as the audit DB.
- Health: signed-flow KPI degraded must not redefine A0 tape `/ready` failure (007 Decision 11 preserved).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST classify enriched fills with receipts into a locked disagreement vocabulary including at least `agree`, `complement`, `mint_merge`, `true_mismatch`, and `unavailable` (or an approved equivalent closed set documented in the slice contract).
- **FR-002**: The system MUST publish a versioned signed-flow disagreement KPI (histogram + rates) for a named disposable cohort tied to `feature_version` / enrichment identity—append-only evidence, not a disposable notebook alone.
- **FR-003**: Market-tape signed aggregates MUST continue to use API `side` on the fingerprint-deduped convention canonical leg; the slice MUST NOT redefine that convention as aggressor truth.
- **FR-004**: When receipt aggressor/maker–taker evidence is available, the KPI MUST include a convention-leg vs receipt-aggressor stratum; when unavailable, that stratum MUST be explicitly unavailable.
- **FR-005**: Useful λ-family overweight readiness MUST remain gated until the KPI is published for the active version/cohort; after publish, Useful build MUST honor that publish flag (no permanent hard-coded “unpublished”).
- **FR-006**: Publish MUST NOT invent λ / imbalance / depth numeric values; thin windows stay honestly null/non-ok as already specified for those producers.
- **FR-007**: A-007 mint/merge observation remains deferred/not blocking; evidence MUST state that explicitly when the class is empty.
- **FR-008**: This slice MUST NOT close G-047–G-049 / G-051 / G-052, MUST NOT ship wash exclusions, MUST NOT promote λ rows to Core, and MUST NOT require burn-in DB use.
- **FR-009**: Operators MUST be able to find G-050 disposition updates and the publish decision from gap-register + slice evidence without reading code.

### Key Entities

- **Disagreement class**: Locked label for one enriched fill’s signed-flow honesty outcome.
- **Signed-flow KPI publication**: Versioned assertion that a cohort histogram meets Data.md gate floor for overweight eligibility.
- **Convention canonical leg**: Fingerprint-deduped tape leg used for signed aggregates (taker-if-known else tape-order rule).
- **Receipt aggressor evidence**: Optional maker/taker (or equivalent) from `OrderFilled` / approved receipt decode when present.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A disposable cohort receipt shows disagreement-class histogram + rates for ≥ provisional ~1k classifiable fills **or** documents an honest shortfall with the actual classifiable n.
- **SC-002**: Evidence includes at least one worked example of convention-leg vs receipt-aggressor classification when aggressor evidence exists, and an explicit unavailable case when it does not.
- **SC-003**: Before publish, Useful rematerialize on scratch keeps λ-family `field_status=gated_lambda`; after publish for that version/cohort, rematerialize no longer forces `gated_lambda` solely due to unpublished KPI.
- **SC-004**: Cohort Useful λ family shows **0** `ok`+null after any publish-enabled rematerialize in the proof.
- **SC-005**: Gap-register G-050 notes record publish status and remaining deferrals (A-007; residual A-008 ceilings if still open) without claiming G-047–G-051 Closed.

## Assumptions

- Featuring-audit / scratch Postgres + dry-run tracker remain the disposable proof environment.
- Existing `signed_flow_kpi` classifiers and Useful λ producers are the starting point; this slice completes **publish + aggressor stratum honesty**, not a greenfield rewrite.
- Collection tape-order / fingerprint convention from Data.md remains authoritative for canonical-leg selection.
- Wash-adjusted demotion and funding-token work stay owned by their existing slices/gaps.
