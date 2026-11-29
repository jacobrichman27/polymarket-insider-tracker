# T059 / T060 code landing (not gap close)

**Date**: 2026-11-27  
**Scope**: In-repo receipt decode + disposable-cohort audit export. Does **not** close G-047–G-051 or A-001–A-017.

## Landed

| Task | Artifact |
| --- | --- |
| T059 | `src/.../receipt_decode.py` — closed vocab `buy`/`sell`/`mint`/`merge`/`unknown`; OrderFilled + CTF split/merge; injectable `ReceiptFetcher`; pipeline wires `POLYGON_RPC_URL` |
| T059 | `run_receipt_arm` — `pending` without fetcher; `failed` on miss; `ok`/`partial` on decode |
| T060 | `src/.../audit_cohort.py` + `scripts/featured_enrichment_audit.py` — A-003–A-006 rate export with `--i-am-using-disposable-db` latch |

## Unit evidence (local)

```text
pytest tests/ingestor/test_receipt_decode.py \
       tests/ingestor/test_receipt_arm_decode.py \
       tests/ingestor/test_receipt_arm_stub_pending.py \
       tests/ingestor/test_enrichment_budget_real_arms.py \
       tests/ingestor/test_audit_cohort.py
# 16 passed (2026-11-27)
```

## Still operator-owned (T061 / T062)

1. Scratch Postgres cohort (never burn-in) with featuring + receipt RPC.
2. Run `scripts/featured_enrichment_audit.py --i-am-using-disposable-db`.
3. Stratified Polygonscan forensics; append evidence; publish signed-flow KPI only after A-006 floor.
4. Close gaps only when backlog criteria + main-verified agree.

## Follow-on (2026-11-28)

- Live cohort + forensics: [`forensics-20261128.md`](./forensics-20261128.md), [`cohort-audit-20261129T032842Z.json`](./cohort-audit-20261129T032842Z.json).
- Also fixed FR-017 status-only receipt reuse (RPC cache + per-leg decode); see contract `enrichment-budget.md` §FR-017.
- T061 partially satisfied (agree/`partial` samples); mint/merge unobserved; T062 / gap close still open.
