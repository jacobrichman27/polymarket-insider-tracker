# Feature Specification: Signed-Flow Honesty (aggressor gate / λ KPI)

**Feature Branch**: `013-signed-flow-honesty`

**Created**: 2026-12-18

**Status**: Implemented — merged and main-verified on fork `main` `457c738` (PR #3, 2026-12-21); G-050 Closed; default publish latch remains empty/unpublished

**Input**: User description: "Close G-050 signed-flow / aggressor honesty: publish a versioned disagreement KPI (API side vs on-chain direction; convention canonical leg vs receipt aggressor when available) so λ / signed imbalance / depth Useful fields can leave gated_lambda overweight when the gate passes—without treating convention as aggressor truth."

## Clarifications

### Session 2026-12-18 (specify defaults)

- Q: New slice vs reopen 007? → A: **New narrow slice `013`.** 007 keeps platform ownership (G-047–G-051 / T062). This slice owns **G-050 close criteria**: publishable signed-flow KPI + wiring Useful λ overweight readiness when that KPI is published for the deployed cohort/`feature_version`.
- Q: Promote λ to Core? → A: **No.** λ / imbalance / depth stay Useful. Do not reopen G-052 Core catalog acceptance for these rows.
- Q: Mint/merge (A-007) required to close? → A: **No — remains deferred/not blocking** (per 007 evidence 2026-12-01). Unobserved mint/merge must stay an explicit honesty note, not a silent “agree=100%” claim.
- Q: Wash exclusions? → A: **Out of scope.** Wash families stay `gated_wash` until a separate wash slice.

### Session 2026-12-18 (clarify)

- Q: Before Useful λ overweight can leave `gated_lambda`, must we publish both the wallet-side API `side` vs `onchain_direction` histogram and a convention-leg vs receipt-aggressor stratum? → A: **Yes — both strata required before publish.** The aggressor stratum MAY be mostly `unavailable` when maker/taker evidence is rare; it MUST NOT invent `agree`. Wallet-side histogram alone is insufficient to flip publish.
- Q: If the disposable cohort has fewer than about 1,000 classifiable receipt fills, can we still publish the signed-flow KPI and flip Useful λ overweight? → A: **Yes — publish allowed below ~1k only with an explicit shortfall note and the real classifiable n** (no fake volume). Shortfall does not waive FR-004 dual-stratum requirements.
- Q: How should `signed_flow_kpi_published` become true after dual-stratum evidence exists? → A: **Explicit publish latch** (versioned config / operator flag) after evidence is recorded — **not** automatic from disagreement rates alone.
- Q: Must a reviewed `true_mismatch` residual sample finish before the publish latch can flip? → A: **No** — latch may flip after dual-stratum evidence + shortfall notes; A-008 residual notes are **required in the evidence pack** (including “unobserved/sparse”) but do **not** block the latch.
- Q: After featuring-audit evidence is recorded, does flipping the publish latch authorize Useful λ overweight for every rematerialize of that `feature_version`? → A: **Yes for the `feature_version`** — proof cohort is cited in evidence; latch applies wherever that version rematerializes (no second burn-in KPI required).

### Session 2026-12-19 (signed-flow aggregation follow-up)

- Q: Should signed λ / imbalance keep only literal Yes/No folds? → A: **No.** Any two-outcome complementary market folds onto the subject token (`1 − p`, side flip). Multi-outcome stays per-token. Missing trade-time `markets.token_outcomes` fails closed to the subject token; a later snapshot MUST NOT be used.
- Q: Does this follow-up change G-050 latch rules? → A: **No.** Dual-stratum evidence + explicit latch remain the publish gate. Numeric honesty of the signed tape is still required before overweighting.
- Q: How should signed tape treat remaining opposite legs, sibling taker identity, and fingerprint strength? → A: **Match-once first** on a strong fingerprint only when `log_index` is present. Prefer a taker identified by any sibling receipt. Remaining opposite fills on the same `transaction_hash`+`token_id` MAY collapse only when they are exactly two fills and either unique receipt maker+taker name those two wallets or price and size match. Stored fingerprints are not rewritten. Grouping is never by transaction alone.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Operators can publish a signed-flow disagreement KPI (Priority: P1)

As a research operator, I can run a disposable featuring-audit (or equivalent scratch) cohort of enriched fills with receipts and get a **versioned** disagreement histogram—not a one-off notebook—so λ overweight is gated on measured convention error, not hope.

**Why this priority**: Data.md locks the aggressor gate: convention-signed λ is soft until disagreement classes are labeled and a KPI is published for the deployed enrichment cohort.

**Independent Test**: On a disposable cohort (≥ provisional ~1k classifiable `receipt_status∈{ok,partial}` fills, or the largest available with an honest shortfall note), produce an append-only **dual-stratum evidence pack**: (a) wallet-side disagreement histogram (`agree` / `complement` / `mint_merge` / `true_mismatch` / `unavailable`) with rates, and (b) convention-leg vs receipt-aggressor stratum counts (`agree` / `disagree` / `unavailable`). Wallet-side alone is insufficient.

**Acceptance Scenarios**:

1. **Given** enriched fills with usable receipt direction, **When** the evidence-pack job/audit runs, **Then** each classifiable row maps to exactly one locked wallet-side disagreement class and contributes to the dual-stratum evidence pack for a named cohort/`feature_version`.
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

As a researcher rematerializing Useful, λ-family fields stay `gated_lambda` until the signed-flow KPI is **published** for the active `feature_version`; after publish, overweight readiness may become `ok` without inventing values when windows are thin.

**Why this priority**: Today Useful build hard-wires `signed_flow_kpi_published=False`, so λ never leaves the gate even if evidence exists. Closing G-050 requires both evidence **and** an honest publish switch.

**Independent Test**: With publish=false, Useful λ statuses remain `gated_lambda`; after a controlled publish for the test cohort/version, rematerialize shows `ok` (or honest null statuses when inputs missing)—never `ok`+null for the family when values are absent.

**Acceptance Scenarios**:

1. **Given** KPI not published for the active version/cohort, **When** Useful is built, **Then** `kyle_lambda_*`, `lambda_percentile`, `size_over_implied_depth`, and `buy_imbalance_1h` stay `gated_lambda` (values may still persist under gate).
2. **Given** the explicit publish latch is set for that `feature_version` after dual-stratum evidence (proof cohort cited), **When** Useful is rematerialized for that version in any environment, **Then** overweight readiness is no longer forced to `gated_lambda` solely for lack of publish.
3. **Given** published KPI but thin/null λ inputs, **When** Useful is built, **Then** field honesty remains non-`ok`+null (explainable null / missing-input statuses as already contracted)—publish does not invent numbers.

---

### Edge Cases

- Cohort smaller than provisional ~1k classifiable rows: publish **and** Useful overweight flip are allowed only with an explicit shortfall note stating the real classifiable n; still require both FR-004 strata; do not fake volume.
- `true_mismatch` residual (A-008): evidence pack MUST include a residual note (decoder bug vs real anomaly, or honest “unobserved/sparse”); residual sampling does **not** hard-block the publish latch.
- Complement disagreements: counted and labeled; not treated as silent success.
- Dry-run / scratch only for live RPC forensics; never burn-in as the audit DB.
- Health: signed-flow KPI degraded must not redefine A0 tape `/ready` failure (007 Decision 11 preserved).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST classify enriched fills with receipts into a locked disagreement vocabulary including at least `agree`, `complement`, `mint_merge`, `true_mismatch`, and `unavailable` (or an approved equivalent closed set documented in the slice contract).
- **FR-002**: The system MUST publish a versioned signed-flow disagreement KPI (histogram + rates) for a named disposable cohort tied to `feature_version` / enrichment identity—append-only evidence, not a disposable notebook alone. Provisional floor is ~1k classifiable fills; below that, publish MAY proceed only with an explicit shortfall note and the actual classifiable n (no fabricated volume).
- **FR-003**: Market-tape signed aggregates MUST continue to use API `side` on the fingerprint-deduped convention canonical leg; the slice MUST NOT redefine that convention as aggressor truth.
- **FR-003a**: Signed λ / imbalance MUST count each match once, prefer a taker identified by any sibling receipt when known, else Collection tape order, and MUST NOT treat arrival order as aggressor truth. Fingerprint strength for that match-once collapse MUST be strong only when `log_index` is present.
- **FR-003b**: Binary signed λ / imbalance / Core `price_before` MUST fold the complementary outcome onto the subject token for every two-outcome market, including Up/Down, Over/Under, and named binaries. Multi-outcome markets stay per-token. Missing trade-time outcome labels MUST fail closed to the subject token.
- **FR-003c**: After strong-fingerprint collapse, remaining opposite fills MAY pair only when they are exactly two fills on the same `transaction_hash`+`token_id` and either unique receipt maker+taker name those two wallets or price and size match. Stored fingerprints MUST NOT be rewritten. Grouping MUST NOT be by transaction alone.
- **FR-004**: The published KPI MUST include **both** (a) wallet-side API `side` vs `onchain_direction` disagreement histogram and (b) a convention-leg vs receipt-aggressor stratum. When aggressor evidence is missing, stratum (b) MUST be `unavailable` (honest)—never invented `agree`. Wallet-side (a) alone MUST NOT authorize publish.
- **FR-005**: Useful λ-family overweight readiness MUST remain gated until an **explicit publish latch** is set for the active `feature_version` after FR-004 evidence is recorded; Useful build MUST honor that latch (no permanent hard-coded “unpublished”). Disagreement rates alone MUST NOT auto-flip the latch.
- **FR-005a**: The publish latch MUST be keyed by `feature_version`, auditable, and documented in gap-register / slice evidence when flipped. Evidence MUST cite the disposable proof cohort id used for FR-004. Once latched for a `feature_version`, Useful rematerialize for that version MUST honor the latch in any environment—operators MUST NOT require a second burn-in KPI.
- **FR-006**: Publish MUST NOT invent λ / imbalance / depth numeric values; thin windows stay honestly null/non-ok as already specified for those producers.
- **FR-007**: A-007 mint/merge observation remains deferred/not blocking; evidence MUST state that explicitly when the class is empty.
- **FR-007a**: A-008 `true_mismatch` residual review MUST appear in the publish evidence pack (worked sample when rows exist; otherwise an honest unobserved/sparse note). Residual incompleteness MUST NOT by itself block the publish latch.
- **FR-008**: This slice MUST NOT close G-047–G-049 / G-051 / G-052, MUST NOT ship wash exclusions, MUST NOT promote λ rows to Core, and MUST NOT require burn-in DB use.
- **FR-009**: Operators MUST be able to find G-050 disposition updates and the publish decision from gap-register + slice evidence without reading code.

### Key Entities

- **Disagreement class**: Locked label for one enriched fill’s signed-flow honesty outcome.
- **Signed-flow KPI publication**: Explicit latch keyed by `feature_version` (proof cohort cited in evidence) asserting dual-stratum evidence is recorded and overweight eligibility may proceed—not an automatic rate threshold.
- **Convention canonical leg**: Fingerprint-deduped tape leg used for signed aggregates (taker-if-known else tape-order rule).
- **Receipt aggressor evidence**: Optional maker/taker (or equivalent) from `OrderFilled` / approved receipt decode when present.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A disposable cohort receipt shows disagreement-class histogram + rates for ≥ provisional ~1k classifiable fills **or**, if smaller, documents an honest shortfall with the actual classifiable n and still completes FR-004 dual-stratum publish before any Useful overweight flip.
- **SC-002**: Publish evidence includes both strata: wallet-side disagreement histogram **and** convention-leg vs receipt-aggressor counts (including explicit `unavailable`); plus at least one worked example when aggressor evidence exists, if any such rows appear in the cohort.
- **SC-003**: Before publish, Useful rematerialize on scratch keeps λ-family `field_status=gated_lambda`; after FR-004-complete latch for that `feature_version`, rematerialize of that version no longer forces `gated_lambda` solely due to unpublished KPI.
- **SC-004**: Cohort Useful λ family shows **0** `ok`+null after any publish-enabled rematerialize in the proof.
- **SC-005**: Gap-register G-050 notes record publish status, A-007 deferral, and A-008 residual disposition (sampled vs unobserved/sparse; non-blocking) without claiming G-047–G-051 Closed.

## Assumptions

- Featuring-audit / scratch Postgres + dry-run tracker remain the disposable proof environment.
- Existing `signed_flow_kpi` classifiers and Useful λ producers are the starting point; this slice completes **publish + aggressor stratum honesty**, not a greenfield rewrite.
- Collection tape-order / fingerprint convention from Data.md remains authoritative for canonical-leg selection.
- Data.md binary fold applies to every two-outcome complementary market, not only labels spelled Yes/No.
- Wash-adjusted demotion and funding-token work stay owned by their existing slices/gaps.
