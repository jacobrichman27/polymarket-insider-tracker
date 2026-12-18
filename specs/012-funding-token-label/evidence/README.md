# Evidence: 012 Funding Token Label

Scratch-only disposable receipts for FR-007 / SC-001–SC-002.

- Prefer featuring-audit / scratch DB — **never burn-in**.
- Append rematerialize receipts here after a fresh transfer_logs funding hit carries `first_funding_token` and Useful shows `ok` (not `ok`+null).
- Unit fixtures under `tests/ingestor/test_funding_transfer.py` are the primary deterministic proof; live receipts are corroboration only.

## Receipts

- [`unit-writer-labels-20261218.md`](./unit-writer-labels-20261218.md) — deterministic pytest path
- [`t018-rematerialize-20261218.md`](./t018-rematerialize-20261218.md) / [`.json`](./t018-rematerialize-20261218.json) — scratch funding refresh + Useful rematerialize (USDC.e + native USDC; cohort `ok`+null = 0)
- [`token-soak-start-20261218.md`](./token-soak-start-20261218.md) / [`token-soak-20261218.md`](./token-soak-20261218.md) — organic featuring-audit soak (**PASS**; 1 new `USDC.e` hit; `ok`+null = 0)
