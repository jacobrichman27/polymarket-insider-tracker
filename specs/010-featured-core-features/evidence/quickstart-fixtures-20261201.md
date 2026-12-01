# Quickstart fixture receipt — 2026-12-01

**Slice:** `010-featured-core-features`  
**Task:** T038  
**Scratch / burn-in:** fixtures only (no burn-in DB)

## Commands

```bash
.venv/bin/python -m pytest \
  tests/ingestor/test_core_coverage_matrix.py \
  tests/ingestor/test_core_producer_honesty.py \
  tests/ingestor/test_core_readiness.py \
  tests/ingestor/test_core_snapshots.py \
  tests/ingestor/test_core_fp_spotcheck.py \
  tests/ingestor/test_core_wallet_funding_gates.py \
  tests/ingestor/test_core_signed_flow_gates.py \
  tests/ingestor/test_fingerprint_match_once.py \
  tests/ingestor/test_fingerprint_analysis_gate.py -q

.venv/bin/python scripts/core_fp_dedupe_spotcheck.py --i-am-using-disposable-db --dry-run
```

## Results

- **37 passed** (fixture suite above).
- Spot-check dry-run: `dry_run ok match_once_count=2` (latch required; no DB write).
- Matrix exact cover holds; readiness counts at receipt time: **35 ready / 24 gated_wallet_funding / 19 not_ready** (G-052 Open).
- Wallet/funding and λ overweight gates fail closed without honesty / KPI publish.

## Static / quality (T041)

| Gate | Result |
| --- | --- |
| format / lint / complexipy | Pass (uv 0.11.13 on PATH for lock) |
| mypy (`uv run --isolated --locked --all-extras --python 3.11 mypy`) | **Success** (564 files); fixed 010 + several pre-existing strict-types holes |
| pyright on 010-owned `src/.../archive/{core_*,single_trade_core,trade_features,signed_flow_kpi,enrichment*,fingerprint}.py` + spotcheck script | **0 errors** |
| full-tree `verify.py --profile static` / `quality.verify` | **Blocked** on pre-existing pyright debt (~63 errors: `decisions_client`, `receipt_decode`, burn-in script, private-symbol test imports, etc.) — not introduced by 010 Core modules |

## Not claimed

- G-052 Closed  
- Full-tree pyright green / Relentless `quality.verify` green  
- Full disposable Postgres cohort rematerialize  
- Closing G-047–G-051 / G-050 KPI publish
