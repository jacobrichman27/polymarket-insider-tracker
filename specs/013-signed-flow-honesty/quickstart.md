# Quickstart: Signed-Flow Honesty

**Feature**: `013-signed-flow-honesty`  
**Activate**: `SPECIFY_FEATURE_DIRECTORY=specs/013-signed-flow-honesty`

## Prerequisites

- Branch `013-signed-flow-honesty` (or main after merge).
- `uv` / `.venv` with locked deps (Python 3.11–3.13).
- For live proof only: disposable DB + `.env.featuring-audit` (never burn-in).

## Deterministic validation

```bash
.venv/bin/python -m pytest \
  tests/ingestor/test_signed_flow_kpi.py \
  tests/ingestor/test_signed_flow_latch.py \
  tests/ingestor/test_useful_readiness.py \
  tests/ingestor/test_useful_producer_honesty.py \
  tests/ingestor/test_core_signed_flow_gates.py \
  tests/ingestor/test_enrichment_health_isolation.py \
  -q
```

**Expect**:

- Wallet-side classes unchanged for agree / complement / unavailable fixtures.
- Aggressor stratum: agree/disagree only when maker/taker (or fixture aggressor) present; else `unavailable` (never invented agree).
- Latch unset / mismatched `feature_version` → Useful λ family `gated_lambda`.
- Latch matches active `feature_version` → overweight gate no longer forced by unpublished KPI; **0** `ok`+null for λ family in honesty fixtures.

## Disposable dual-stratum evidence + latch proof

Latch env: `ARCHIVE_SIGNED_FLOW_PUBLISH_FEATURE_VERSION` (empty = unpublished).

1. Point featuring-audit at scratch DB with enriched `receipt_status∈{ok,partial}` fills. Never burn-in.
2. Export the dual-stratum pack (decode maker/taker when RPC is available):

```bash
uv run --env-file .env.featuring-audit python scripts/signed_flow_evidence_export.py \
  --i-am-using-disposable-db --decode-receipts \
  --output specs/013-signed-flow-honesty/evidence/signed-flow-evidence-latest.json
```

3. Keep the pack under `specs/013-signed-flow-honesty/evidence/` with classifiable n, shortfall note if needed, A-007/A-008 notes, proof cohort id, `feature_version`.
4. Rematerialize Useful with **publish latch unset** → confirm λ family `gated_lambda`:

```bash
ARCHIVE_SIGNED_FLOW_PUBLISH_FEATURE_VERSION= \
uv run --env-file .env.featuring-audit python scripts/signed_flow_latch_proof.py \
  --i-am-using-disposable-db --limit 25 \
  --output specs/013-signed-flow-honesty/evidence/signed-flow-latch-unset-latest.json
```

5. After the evidence pack exists, set the latch to that `feature_version` and rematerialize → gate not forced by unpublished KPI; **0** `ok`+null:

```bash
ARCHIVE_SIGNED_FLOW_PUBLISH_FEATURE_VERSION=b.v22 \
uv run --env-file .env.featuring-audit python scripts/signed_flow_latch_proof.py \
  --i-am-using-disposable-db --limit 25 \
  --output specs/013-signed-flow-honesty/evidence/signed-flow-latch-set-latest.json
```

6. Update gap-register G-050 disposition (publish + deferrals); do not claim G-047–G-051 Closed.

Live 2026-12-19 receipts: [evidence/signed-flow-honesty-20261219.md](./evidence/signed-flow-honesty-20261219.md). Aggressor-disagree interpretation: [evidence/aggressor-role-followup-20261219.md](./evidence/aggressor-role-followup-20261219.md). Prefer-taker rematerialize pack: [evidence/signed-flow-evidence-20261219-convention-picker.json](./evidence/signed-flow-evidence-20261219-convention-picker.json). Match-pair / Yes-fold pack: [evidence/signed-flow-evidence-20261219-match-pair.json](./evidence/signed-flow-evidence-20261219-match-pair.json). Two-outcome fold pack: [evidence/signed-flow-evidence-20261219-two-outcome-fold.json](./evidence/signed-flow-evidence-20261219-two-outcome-fold.json).

## Out-of-scope checks (must stay true)

- Wash still `gated_wash` until a wash slice.
- λ rows remain Useful (not Core).
- A-007 mint/merge hunt not required to pass.
