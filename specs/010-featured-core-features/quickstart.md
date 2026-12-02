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

### 5. Core producer semantic bump → rematerialize (scratch)

Run this whenever Core producer **meaning** changes (new fields, formula/null-rule change, tape ordering contract, regime mapping). Do **not** overwrite frozen `live_as_of` under an old `feature_version`.

1. Bump `DEFAULT_FEATURE_VERSION` in `archive_defaults.py` and `.env.example` (e.g. `b.v3` → `b.v4`); update the default assertion in `tests/test_config.py`. Include `field_status` / bias-reason changes per [`contracts/core-field-honesty.md`](./contracts/core-field-honesty.md).
2. Update matrix `producer` / `evidence` for touched Core rows; keep legacy versions historical.
3. Force the new pin in the shell (uv `--env-file` does **not** override an already-exported `ARCHIVE_FEATURE_VERSION`):

```bash
unset ARCHIVE_FEATURE_VERSION
set -a && source .env.featuring-audit && set +a
export ARCHIVE_FEATURE_VERSION=<new-pin>   # must match ArchiveSettings
```

4. Rematerialize on disposable Postgres only (pass `--expect-feature-version` so a stale shell pin fails closed):

```bash
uv run python scripts/core_rematerialize_snapshots.py \
  --i-am-using-disposable-db --expect-feature-version <new-pin> --dry-run --limit 500
uv run python scripts/core_rematerialize_snapshots.py \
  --i-am-using-disposable-db --expect-feature-version <new-pin> --limit 500
```

5. Live recompute latch (expect `mismatches=0`); keep the receipt under `evidence/`:

```bash
uv run python scripts/core_field_recompute_spotcheck.py \
  --i-am-using-disposable-db --expect-feature-version <new-pin> --limit 500
```

6. Confirm stdout `feature_version=… source=…` and the receipt’s `feature_version` equal the new pin before treating stored Core as valid.

Fixture-only math changes that never alter stored payload semantics can skip rematerialize; if `trade_features.payload["core"]` would differ, do not skip.

### 6. Static gates (before merge)

```bash
uv run python scripts/verify.py --profile static
uv run --locked --group dev python -m quality.verify
```

## Non-goals for this quickstart

- Closing G-047–G-051 / T062  
- Full disposable re-audit of every Core field  
- Mint/merge hunting  
- Useful catalog (`011`)
