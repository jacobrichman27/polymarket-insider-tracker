# 013 — Signed-Flow Honesty (G-050)

**Owns:** Publishable signed-flow / aggressor-gate KPI and Useful λ overweight publish wiring so `gated_lambda` is not permanent.

**Status:** Merged and main-verified on fork `main` `457c738` (PR #3, 2026-12-21). Dual-stratum evidence + latch rematerialize receipts are under [evidence/](./evidence/). Default latch remains unpublished. Follow-up 2026-12-19 recorded that 19.6% aggressor agree is maker-side convention error, not a decode failure ([evidence/aggressor-role-followup-20261219.md](./evidence/aggressor-role-followup-20261219.md)). Convergence T027–T029 then made signed tape match-once and prefer-taker; the append-only picker pack is [`evidence/signed-flow-evidence-20261219-convention-picker.json`](./evidence/signed-flow-evidence-20261219-convention-picker.json) (aggressor agree 2301 / disagree 7422). Follow-up the same day added opposite-leg pairing, sibling taker identity, `log_index` strength, and binary Yes-fold under `b.v21`; the append-only pack is [`evidence/signed-flow-evidence-20261219-match-pair.json`](./evidence/signed-flow-evidence-20261219-match-pair.json). Follow-up the same day folded every two-outcome complement, including Up/Down, Over/Under, and named binaries, under `b.v22`; the append-only pack is [`evidence/signed-flow-evidence-20261219-two-outcome-fold.json`](./evidence/signed-flow-evidence-20261219-two-outcome-fold.json).

**Does not own:** G-047–G-049 / G-051 / T062 wholesale close; wash exclusions; λ→Core promotion; A-007 mint/merge observation (deferred/not blocking); burn-in DB; Phase C labels.

Activate every Spec Kit command with:

```bash
SPECIFY_FEATURE_DIRECTORY=specs/013-signed-flow-honesty
```
