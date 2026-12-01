# Quickstart: Featured Core Features (Phase B.1)

**Feature**: `010-featured-core-features`  
**Activate**: `SPECIFY_FEATURE_DIRECTORY=specs/010-featured-core-features`

## Prerequisites

- Python 3.11–3.13 via project `uv` lock; `.venv` acceptable for local runs when Homebrew `uv` is too new.
- A0/A1/007 schema present (migrations applied on disposable Postgres for integration checks).
- Never point disposable audit scripts at burn-in / application DB without the safety latch.

## Validation scenarios (after implement)

### 1. Matrix cover

- Diff Data.md §§1–6 Core rows against `contracts/core-coverage-matrix.md` inventory.
- Expect exact cover; G-052 Closed only if readiness ∈ {`ready`, `gated_wallet_funding`, `gated_lambda`}.

### 2. Fixture producers

```bash
uv sync --locked --all-extras --python 3.13
uv run pytest tests/ingestor/test_core_* tests/ingestor/test_fingerprint_* -q
```

Expect: non-gated Core producers green; fake-success paths absent; `live_as_of` immutable; `fully_enriched` carries post-locator Core content.

### 3. Fingerprint-dedupe spot-check (disposable)

On scratch Postgres only:

1. Ensure featured cohort with shared strong logs exists (or reuse prior 007 scratch).
2. Run the 010 spot-check export/helper (task-defined) with `--i-am-using-disposable-db`.
3. Confirm match-once Core aggregates do not double-count maker+taker shared fingerprints.
4. Append receipt under `evidence/`.

### 4. Gate fail-closed

- Wallet/funding Core readiness fails without honesty receipt.
- λ overweight readiness fails without G-050 KPI publish artifact.
- Dry-run featuring does not deliver real notifications.

### 5. Static gates (before merge)

```bash
uv run python scripts/verify.py --profile static
uv run --locked --group dev python -m quality.verify
```

## Non-goals for this quickstart

- Closing G-047–G-051 / T062  
- Full disposable re-audit of every Core field  
- Mint/merge hunting  
- Useful catalog (`011`)
