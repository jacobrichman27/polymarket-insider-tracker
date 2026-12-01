# Feature Specification: Featured Core Features (Phase B.1)

**Feature Branch**: `010-featured-core-features`

**Created**: 2026-11-30

**Status**: Clarified + planned + tasked (2026-11-30); reviewer checklist approved; analyze remediations applied; ready for implement

**Input**: User description: "After 007 featuring-platform honesty progress (receipt/fingerprint audits + fully_enriched wiring; mint/merge hunt deferred), specify Phase B.1 Core field delivery: every Data.md §§1–6 Priority=Core row has an owned producer, storage grain, and readiness rule; honest arm producers (no fake-ok hydrate/funding); Core trade_features snapshots under feature_version + order-as-of without overwriting live_as_of; gate wallet/funding Core on hydrate/funding honesty; match-once aggregates must fingerprint-dedupe; do not close G-047–G-051 or claim Useful/λ-aggressor readiness."

## Clarifications

### Session 2026-11-30

- Q: Must every Core row ship in the first 010 implement pass? → A: **Coverage matrix first, then staged producers.** Plan MUST inventory every §§1–6 Core row. Implement MAY stage within 010 (tape/status/receipt-adjacent → derived Core snapshots → wallet/funding Core) as long as unshipped Core rows remain explicitly **not analysis-ready** with owner and gate—not silently omitted.
- Q: Block 010 until A-013/A-014 disposable audits complete? → A: **No hard block on specify/plan.** Wallet/funding **Core** producers and readiness claims MUST stay gated until hydrate/funding honesty evidence (007 A-013/A-014 or equivalent 010 acceptance checks) lands. Other Core rows may proceed.
- Q: Does 010 publish the signed-flow aggressor gate / close G-050? → A: **No.** 010 consumes 007 signed-flow rules: convention API `side` on fingerprint-deduped canonical leg; λ / imbalance overweight remains gated on published disagreement KPI (007 / G-050). Mint/merge sampling stays deferred/not blocking.
- Q: When can 010 / G-052 be treated as complete? → A: **Matrix 100% + every Core row either producer-complete and analysis-ready, or explicitly gated** (wallet/funding honesty A-013/A-014-or-equivalent; λ / signed-imbalance overweight on G-050 KPI only). No other silent deferrals. Intermediate staged merges may land before close; they MUST NOT claim G-052 Closed.
- Q: Evidence bar for non-gated Core readiness? → A: **Deterministic fixtures required for every non-gated Core producer**; **disposable-cohort spot-check** only for fingerprint-dedupe match-once and any new live enrichment producers—not a full 007 re-audit of all Core fields.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Core Coverage Matrix Is Owned (Priority: P1)

As a research operator, every Data.md §§1–6 Priority=`Core` field has a named owner in this slice: producer path, storage grain, Partial/null rule, and when it becomes analysis-ready—so Core catalog completeness is no longer a soft MAY on 007’s optional snapshots.

**Why this priority**: Without an explicit matrix, stubs and deferred A0/A1 facts look “done” while primary studies overclaim.

**Independent Test**: Diff the matrix against Data.md §§1–6 Core rows; every row maps to producer + grain + readiness; zero Core rows unmarked or pointed only at “later Useful.”

**Acceptance Scenarios**:

1. **Given** Data.md §§1–6 Priority=`Core` rows, **When** the 010 coverage matrix is reviewed, **Then** each row lists owner slice grain (`trades` / `markets` / `trade_features` / wallet or funding dimension), producer honesty rule, and analysis-readiness gate.
2. **Given** a Core row not yet producer-complete, **When** readiness is evaluated, **Then** it is explicitly **not analysis-ready** (named deferral)—not silently treated as present.
3. **Given** Priority=`Useful` or `Optional` rows, **When** 010 scope is checked, **Then** they are out of acceptance except where needed as non-Core diagnostics that must not be relabeled Core.
4. **Given** a proposed G-052 / slice-complete claim, **When** the matrix is audited, **Then** every Core row is either analysis-ready with a working producer or listed under the locked explicit gates only (wallet/funding honesty; λ overweight)—no unnamed “later” holes.

---

### User Story 2 - Honest Core Producers Replace Stubs (Priority: P1)

As a researcher, enrichment and derived-feature producers that feed Core fields only claim success when the underlying work actually ran—especially markets/Gamma, receipt, funding, and hydrate arms—so Partial nulls remain interpretable.

**Why this priority**: Fake-`ok` or status-less convenience columns poison denominators and wallet/funding studies.

**Independent Test**: Drive success, miss, budget-skip, failure, and pending paths for each Core-feeding arm or producer; verify statuses explain nulls; verify hydrate/funding never report durable Core success without the honesty gate.

**Acceptance Scenarios**:

1. **Given** a featured fill whose receipt arm cannot decode, **When** Core receipt-backed fields are read, **Then** nulls are explained by `receipt_status` (or equivalent)—never by an implied success.
2. **Given** funding or hydrate Core fields, **When** the corresponding arm did not honestly complete, **Then** those Core fields stay null/not analysis-ready and arm status is not upgraded to fake success.
3. **Given** markets/Gamma Core joins (titles, tags, category, end dates used by Core derived fields), **When** snapshot join misses or fails, **Then** status and Partial rules match Data.md—enrichment does not invent market facts.
4. **Given** budget pressure, **When** an arm is skipped, **Then** Core dependents remain unexplained-null-free via explicit `skipped_budget` (or equivalent) and degrade-from-bottom order from 007 is preserved.

---

### User Story 3 - Core Snapshots Respect Order-As-Of and Fingerprint Grain (Priority: P1)

As a researcher materializing Core convenience snapshots, writes use versioned `feature_version`, locked `fingerprint_version`, and `order_as_of_contract` ∈ {`live_as_of`, `fully_enriched`}, never overwrite frozen `live_as_of`, and treat match-once aggregates as fingerprint grain (including maker+taker shared logs)—not raw observation counts.

**Why this priority**: Observation grain ≠ fill grain; locator arrival moves ranks; double-counting maker+taker views inflates volume/λ inputs.

**Independent Test**: Materialize Core snapshots before and after locators; confirm immutability + `fully_enriched` rematerialize; confirm fingerprint-deduped match-once fixtures reject observation double-count.

**Acceptance Scenarios**:

1. **Given** Core derived fields written to feature snapshots, **When** they are persisted, **Then** each row records `feature_version`, `fingerprint_version`, and `order_as_of_contract` as required by the field’s order sensitivity.
2. **Given** a frozen `live_as_of` Core snapshot, **When** locators later arrive, **Then** the frozen row is unchanged and post-locator Core order uses `fully_enriched` (or a new feature version)—not in-place mutation.
3. **Given** two API observations that share the same strong fingerprint material (maker + taker of one fill), **When** match-once Core aggregates are computed, **Then** they count once per fingerprint (or documented equivalent)—not twice.
4. **Given** weak fingerprints only, **When** primary Core match-once readiness is evaluated, **Then** those aggregates stay not analysis-ready unless explicitly labeled sensitivity-only under the locked fingerprint policy.

---

### User Story 4 - Wallet/Funding Core Stays Dualism-Safe (Priority: P2)

As a researcher using lifetime hydrate or funding Core fields, lifetime and archive-path stories stay distinct, `wallet_hydrate_status` (and funding exactness flags where applicable) stratify every primary cohort, and Core claims wait on hydrate/funding honesty evidence.

**Why this priority**: Silent lifetime↔archive hybrids and premature Core funding fields recreate G-051-class failures inside “Core complete” branding.

**Independent Test**: Fixture incomplete hydrate, partial funding, and rematerialize-as-of trade time; verify stratification and that Core readiness fails closed without honesty evidence.

**Acceptance Scenarios**:

1. **Given** lifetime hydrate Core outputs, **When** hydrate is incomplete, **Then** status stratification is mandatory and first-trade / lifetime flags follow Data.md null-unless-complete rules.
2. **Given** funding Core fields, **When** rematerializing at trade time, **Then** snapshot/event time rules (`known_at` ≤ `trade_ts` / event before trade) hold; miss/top-up paths do not invent exactness.
3. **Given** missing A-013/A-014 (or equivalent) honesty evidence, **When** 010 readiness for wallet/funding Core is evaluated, **Then** those fields remain not analysis-ready even if producers exist in draft form.

---

### User Story 5 - Signed-Flow and λ Core Stay Gated (Priority: P2)

As a researcher, market-tape signed Core inputs continue to use API `side` on the fingerprint-deduped convention canonical leg, and λ / imbalance overweight remains blocked until the published signed-flow disagreement KPI gate from 007/G-050 is met—mint/merge unobserved does not reopen that gate.

**Why this priority**: Agree-only wallet-side samples are not aggressor truth; 010 must not launder λ into Core primary inputs early.

**Independent Test**: Attempt to mark λ/imbalance Core analysis-ready without KPI publish; verify rejection; verify convention-leg path still uses API `side` + fingerprint dedupe.

**Acceptance Scenarios**:

1. **Given** Core signed-flow convention inputs, **When** aggregates are built, **Then** they use API `side` on the fingerprint-deduped canonical leg—not arrival order as aggressor.
2. **Given** no published aggressor/disagreement KPI meeting 007 gate criteria, **When** readiness for λ / signed imbalance Core overweight is evaluated, **Then** those uses stay not analysis-ready.
3. **Given** mint/merge still deferred/unobserved, **When** 010 acceptance is scored, **Then** that absence does not by itself fail Core delivery for non-λ fields, and does not authorize skipping the KPI gate for λ.

---

### Edge Cases

- Core field listed in Data.md but producer only exists as a 007 stub: must appear on the matrix as not analysis-ready until replaced.
- `fully_enriched` rematerialize after honesty retry when `live_as_of` was frozen weak: Core order-dependent fields must read the rematerialized contract, not stale live payload strength alone.
- Featured-only denominators for size-vs-market Core ratios: rejected—Data.md requires admitted-tape fingerprint-once bases where specified.
- Wash-cleaned volume offered as a Core denominator: rejected until a separate approved promotion (stays Useful/Partial under featuring gate).
- Regime still `unknown` / unfeatured rows: Core convenience snapshots remain featured-scoped where Data.md says so; full-tape Core facts on `trades`/`markets` stay available for denominators.
- Dry-run featuring enabled: no real notification delivery; no execution surfaces.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST maintain a coverage matrix of every Data.md §§1–6 Priority=`Core` field with producer owner, storage grain, Partial/null rule, and analysis-readiness gate.
- **FR-001a**: G-052 / slice completion MUST require matrix completeness and that every Core row is either producer-complete and analysis-ready **or** explicitly gated under only (1) wallet/funding honesty evidence or (2) λ / signed-imbalance overweight awaiting G-050 KPI publish. Other deferrals are rejected; staged merges before close MUST NOT claim G-052 Closed.
- **FR-002**: System MUST deliver honest producers for Core-feeding enrichment arms and derived fields; MUST NOT mark arm success or Core readiness when the underlying work did not complete.
- **FR-003**: Core convenience snapshots MUST be a hard delivery obligation for all non-gated Core derived fields (007’s optional MAY is insufficient acceptance for this slice).
- **FR-004**: Core snapshot writes MUST record `feature_version`, locked `fingerprint_version`, and `order_as_of_contract` where order- or match-sensitive; frozen `live_as_of` MUST NOT be overwritten in place.
- **FR-005**: Match-once Core aggregates MUST dedupe on the locked fill fingerprint (strong when available), including maker+taker observations that share locator material.
- **FR-006**: Weak-fingerprint Core match-once results MUST NOT be primary-analysis-ready unless explicitly labeled sensitivity-only under the locked fingerprint policy.
- **FR-007**: Wallet-history and funding Core fields MUST preserve lifetime vs archive dualism and MUST expose stratification statuses (`wallet_hydrate_status` and applicable funding exactness flags).
- **FR-008**: Wallet/funding Core analysis-readiness MUST fail closed until hydrate/funding honesty evidence (007 A-013/A-014 or equivalent acceptance checks owned here) is recorded.
- **FR-009**: Market-tape signed Core inputs MUST use API `side` on the fingerprint-deduped convention canonical leg; arrival-order-as-aggressor is rejected.
- **FR-010**: λ / signed imbalance Core overweight MUST remain gated on the published signed-flow disagreement KPI criteria owned with 007/G-050; this slice MUST NOT publish that gate by assertion alone.
- **FR-011**: Wash-adjusted stats MUST NOT be promoted to Core denominators in this slice.
- **FR-012**: Useful/Optional catalog completion is out of scope (owned by `011` / G-053) except to prevent mislabeling those rows as Core.
- **FR-013**: This slice MUST NOT close G-047–G-051; it may append evidence pointers but T062 remains 007-owned.
- **FR-014**: Observation emission and trades-tape insert MUST remain non-blocking relative to Core feature materialization.
- **FR-015**: Dry-run MUST NOT deliver real notifications or poison real-delivery deduplication; no trading execution surfaces.
- **FR-016**: Non-gated Core analysis-readiness MUST be proven with deterministic fixtures for every such producer. Fingerprint-dedupe match-once Core aggregates and any newly introduced live enrichment producers MUST also pass a disposable-cohort spot-check before readiness claims; a full disposable re-audit of every Core field is not required.

### Key Entities

- **Core coverage matrix row**: One Data.md Core field mapped to producer, grain, Partial rule, and readiness gate.
- **Core feature snapshot**: Versioned derived convenience record for featured (or otherwise specified) observations under order-as-of contracts.
- **Fill fingerprint**: Locked match-once key distinct from `observation_id`; strong when locators exist.
- **Honesty evidence receipt**: Append-only audit pointer required before wallet/funding Core readiness (and before λ overweight).
- **Analysis-readiness gate**: Explicit pass/fail for primary studies per Core field or field family.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of Data.md §§1–6 Priority=`Core` rows appear in the 010 coverage matrix with non-empty producer, grain, and readiness fields; a G-052 Closed claim is valid only when every row is analysis-ready or under the two locked explicit gates (wallet/funding honesty; λ overweight).
- **SC-002**: In acceptance fixtures, every null Core enriched field is explained by an explicit arm/producer status; zero fake-success paths for hydrate/funding/receipt/markets.
- **SC-003**: Primary-analysis checks reject Core match-once aggregates that double-count shared strong fingerprints across maker+taker observations.
- **SC-004**: Frozen `live_as_of` Core snapshots remain byte-stable under locator arrival; post-locator Core order appears only under `fully_enriched` or a new feature version.
- **SC-005**: Wallet/funding Core readiness remains failed-closed in acceptance evidence until honesty receipts exist; cohorts that proceed always show hydrate/funding stratification.
- **SC-006**: λ / signed imbalance Core overweight remains failed-closed without a published signed-flow KPI meeting 007 gate criteria.
- **SC-007**: Useful-only fields are absent from Core acceptance, or explicitly marked non-Core if referenced as diagnostics.
- **SC-008**: Dry-run + Core materialization produces zero real notification deliveries and introduces no execution configuration.
- **SC-009**: Acceptance evidence for non-gated Core includes fixture coverage for each producer; fingerprint-dedupe and new live producers include a disposable spot-check receipt (not a full Core-field cohort audit).

## Assumptions

- Phase A0 tape, A1 markets/knowability/outcome-repair, and 007 featuring platform (gate, budgets, arm statuses, fingerprint, order-as-of helpers, signed-flow classifiers) are available on the branch under test.
- 007 ops-audit items A-001/A-003–A-005 plus `fully_enriched` wiring provide enough receipt/fingerprint honesty to start Core delivery; G-047–G-051 remain Open; A-007 mint/merge hunt is deferred/not blocking.
- Hydrate/funding Core claims require additional honesty evidence (A-013/A-014 or equivalent)—not assumed proven by 007 unit tests.
- Data.md remains normative for field definitions; 010 does not silently change Priority/Feasible without an approved Data.md amendment.
- Burn-in / `archive_start_at` windows still apply to windowed Core features per Data.md; 010 does not redefine burn-in policy.
- Phase C labels, Phase D compaction, trading execution, web UI, and constitution changes are out of scope.
- Remote warehouse access patterns from the research-archive roadmap remain preferred; this slice does not require downloading the full tape locally for acceptance.
- Disposable spot-checks reuse scratch Postgres (never burn-in) under the same safety latches as 007 audit scripts when live producer evidence is required.
