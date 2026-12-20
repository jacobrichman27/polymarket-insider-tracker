# Evidence: 013 Signed-Flow Honesty

Scratch-only disposable receipts for G-050 / SC-001–SC-005.

- Prefer featuring-audit / scratch DB — **never burn-in**.
- Cite proof cohort id and `feature_version` when recording an evidence pack or flipping the publish latch.
- Unit fixtures under `tests/ingestor/test_signed_flow_kpi.py` are the deterministic proof; live receipts corroborate.
- Evidence pack ≠ Useful publish latch. Empty `ARCHIVE_SIGNED_FLOW_PUBLISH_FEATURE_VERSION` keeps λ overweight unpublished.

## Receipts

- [`signed-flow-honesty-20261219.md`](./signed-flow-honesty-20261219.md) — operator summary
- [`signed-flow-evidence-20261219.json`](./signed-flow-evidence-20261219.json) — dual-stratum pack, cohort `featuring_audit_scratch`, `feature_version=b.v20`, classifiable n=10757
- [`signed-flow-latch-unset-20261219.json`](./signed-flow-latch-unset-20261219.json) — Useful rematerialize with latch unset (`gated_lambda`)
- [`signed-flow-latch-set-20261219.json`](./signed-flow-latch-set-20261219.json) — Useful rematerialize with latch `b.v20` (0 `ok`+null)
- [`aggressor-role-followup-20261219.md`](./aggressor-role-followup-20261219.md) — append-only interpretation of the 19.6% aggressor agree rate (maker fills → `disagree`); does not replace the dual-stratum pack
- [`aggressor-role-followup-20261219.json`](./aggressor-role-followup-20261219.json) — 80-fill role/label sample + coverage counts
- [`signed-flow-evidence-20261219-convention-picker.json`](./signed-flow-evidence-20261219-convention-picker.json) — append-only pack after match-once + prefer-taker picker; aggressor agree 2301 / disagree 7422 / unavailable 0
- [`signed-flow-latch-unset-20261219-convention-picker.json`](./signed-flow-latch-unset-20261219-convention-picker.json) — Useful rematerialize after picker change, latch unset
- [`signed-flow-latch-set-20261219-convention-picker.json`](./signed-flow-latch-set-20261219-convention-picker.json) — Useful rematerialize after picker change, process-local latch `b.v20`
- [`signed-flow-evidence-20261219-match-pair.json`](./signed-flow-evidence-20261219-match-pair.json) — append-only pack after opposite-leg pairing, sibling taker, `log_index` strength, and Yes-fold; `b.v21`; aggressor agree 2301 / disagree 7422 / unavailable 0
- [`signed-flow-latch-unset-20261219-match-pair.json`](./signed-flow-latch-unset-20261219-match-pair.json) — Useful rematerialize after those fixes, latch unset
- [`signed-flow-latch-set-20261219-match-pair.json`](./signed-flow-latch-set-20261219-match-pair.json) — Useful rematerialize after those fixes, process-local latch `b.v21`
- [`signed-flow-numeric-recompute-20261219.md`](./signed-flow-numeric-recompute-20261219.md) — independent Useful λ / imbalance recompute vs rematerialize on mixed Yes/No and non-Yes/No windows
- [`signed-flow-numeric-recompute-20261219.json`](./signed-flow-numeric-recompute-20261219.json) — machine receipt for that recompute (`b.v21`, latch unset, 44/44 match then-current Yes/No-fold rules)
- [`signed-flow-evidence-20261219-two-outcome-fold.json`](./signed-flow-evidence-20261219-two-outcome-fold.json) — append-only pack after two-outcome complementary fold; `b.v22`; aggressor agree 2301 / disagree 7422 / unavailable 0
- [`signed-flow-latch-unset-20261219-two-outcome-fold.json`](./signed-flow-latch-unset-20261219-two-outcome-fold.json) — Useful rematerialize after that fold, latch unset
- [`signed-flow-latch-set-20261219-two-outcome-fold.json`](./signed-flow-latch-set-20261219-two-outcome-fold.json) — Useful rematerialize after that fold, process-local latch `b.v22`
- [`signed-flow-numeric-recompute-20261219-two-outcome-fold.md`](./signed-flow-numeric-recompute-20261219-two-outcome-fold.md) — independent Useful λ / imbalance and Core `price_before` recompute vs two-outcome fold
- [`signed-flow-numeric-recompute-20261219-two-outcome-fold.json`](./signed-flow-numeric-recompute-20261219-two-outcome-fold.json) — machine receipt for the Useful recompute (`b.v22`, latch unset, 44/44 match two-outcome fold)
- [`signed-flow-kind-census-20261219-two-outcome-fold.json`](./signed-flow-kind-census-20261219-two-outcome-fold.json) — full receipt kind / mixed-window / pairing census
- [`signed-flow-core-price-before-20261219-two-outcome-fold.json`](./signed-flow-core-price-before-20261219-two-outcome-fold.json) — independent Core `price_before` recompute (44/44)
- [`signed-flow-evidence-20261219-two-outcome-fold-log-index.json`](./signed-flow-evidence-20261219-two-outcome-fold-log-index.json) — re-export after match-once strength required `log_index`; aggressor agree 2301 / disagree 7422 / unavailable 0
