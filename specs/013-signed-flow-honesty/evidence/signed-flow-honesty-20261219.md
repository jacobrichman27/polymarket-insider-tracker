# Signed-flow honesty proof — 2026-12-19

**Slice:** `013-signed-flow-honesty`  
**Gap:** G-050  
**Proof cohort:** `featuring_audit_scratch` (disposable; never burn-in)  
**feature_version:** `b.v20`  
**Scratch DB:** `featuring_audit_scratch`

This receipt records the dual-stratum evidence pack and the Useful rematerialize
census. Writing the pack does **not** by itself open Useful overweight. The
publish latch remains `ARCHIVE_SIGNED_FLOW_PUBLISH_FEATURE_VERSION` (empty =
unpublished).

## Dual-stratum evidence pack (SC-001, SC-002)

Receipt: [`signed-flow-evidence-20261219.json`](./signed-flow-evidence-20261219.json)

Decoded OrderFilled maker/taker on scratch RPC (`--decode-receipts`). Classifiable
n = **10757** (no shortfall).

| Stratum | Counts |
| --- | --- |
| Wallet-side | `agree` 10757 (rate 1.0). `complement` / `mint_merge` / `true_mismatch` / `unavailable` unobserved in this classifiable set |
| Aggressor (convention canonical legs) | `agree` 1909, `disagree` 7814. No `unavailable` on kept legs after decode |

Worked aggressor example: observation
`5a1e1e304d3366b91d519b4e02478f432f2a06235ab95438311d3b7fef9cacf0`, convention
`BUY`, receipt aggressor `sell`, label `disagree`.

Honesty notes:

- **A-007:** mint/merge deferred/not blocking; `mint_merge` unobserved.
- **A-008:** `true_mismatch` residual unobserved/sparse; non-blocking.
- Wallet-side agree alone is not aggressor truth: aggressor disagree is the
  majority on this cohort.

## Useful latch rematerialize (SC-003, SC-004)

Census rebuilds Core+Useful for 25 newest strong-fingerprint receipt fills.
`--rewrite` was not used.

| Latch | Receipt | `gated_lambda` rows | `ok`+null |
| --- | --- | --- | --- |
| unset | [`signed-flow-latch-unset-20261219.json`](./signed-flow-latch-unset-20261219.json) | 25 / 25 | 0 |
| `b.v20` | [`signed-flow-latch-set-20261219.json`](./signed-flow-latch-set-20261219.json) | 0 / 25 | 0 |

After the latch matched, missing λ inputs stayed non-`ok` (spot-check:
`size_over_implied_depth=signed_flow_inputs_missing` with a null value). Wash
fields stayed `gated_wash`. λ rows remain Useful.

## Disposition

G-050 can close on this evidence + latch wiring. Default env stays unpublished
until an operator sets the latch. This slice does **not** close G-047–G-049 /
G-051 / G-052 and does **not** ship wash exclusions.

## Follow-up 2026-12-19 — aggressor disagree majority

Append-only interpretation:
[`aggressor-role-followup-20261219.md`](./aggressor-role-followup-20261219.md).

The 19.6% aggressor agree rate is **not** a 013 proof failure. An 80-fill
decode locked maker→`disagree` and taker→`agree` (63 / 17). The worked
example is a maker fill. Convention-signed λ remains inverted vs the
initiator whenever the kept leg is the maker. Featured-receipt coverage
limits and the first-strong-fingerprint picker (not prefer-taker) are
recorded in that follow-up. G-050 stays Closed; the latch stays unpublished
until an operator sets it.

## Follow-up 2026-12-19 — convention picker rematerialize

Append-only receipts after T027–T029. Historical pack JSON above is unchanged.

- Dual-stratum pack: [`signed-flow-evidence-20261219-convention-picker.json`](./signed-flow-evidence-20261219-convention-picker.json)
- Latch unset: [`signed-flow-latch-unset-20261219-convention-picker.json`](./signed-flow-latch-unset-20261219-convention-picker.json)
- Latch set: [`signed-flow-latch-set-20261219-convention-picker.json`](./signed-flow-latch-set-20261219-convention-picker.json)

Scratch `featuring_audit_scratch` / `b.v20`. Additive `maker_wallet` /
`taker_wallet` columns (`010_receipt_maker_taker`) were upgraded, downgraded,
and re-upgraded on that disposable DB only. Decode persisted roles on all
10757 receipt rows.

Signed tape now match-once per strong fingerprint, preferring the receipt
taker when known, else Collection tape order. Newest-first load order is not
canonical.

| Stratum | Counts |
| --- | --- |
| Wallet-side | `agree` 10757; `complement` / `mint_merge` / `true_mismatch` / `unavailable` **0** |
| Aggressor (prefer-taker canonical legs) | `agree` 2301, `disagree` 7422, `unavailable` **0** on 9723 kept legs |

Worked example: observation
`a6d04053dd8228a6a3abc8eb137ef327b7c2561a927ab7cb4456113bc6150bfe`, convention
`BUY`, receipt aggressor `sell`, label `disagree`.

Prefer-taker raised aggressor agree from 1909/9723 (19.6%) to 2301/9723
(23.7%). Disagree remains the majority: strong fingerprints are
`tx|token|log_index`, so maker and taker logs often do not share a key, and
featured receipts stay maker-heavy. Convention is still not aggressor truth.

Latch rematerialize after the picker change: unset → 25/25 `gated_lambda`,
0 `ok`+null; process-local `b.v20` → 0/25 `gated_lambda`, 0 `ok`+null.
`.env.featuring-audit` was not flipped. Default latch stays unpublished.

## Follow-up 2026-12-19 — match pairing, sibling taker, Yes-fold

Append-only receipts after the signed-flow aggregation fixes. Historical
pack JSON above is unchanged. `DEFAULT_FEATURE_VERSION` is now `b.v21`
because rematerialized λ / imbalance can change. The publish latch stays
unpublished.

- Dual-stratum pack: [`signed-flow-evidence-20261219-match-pair.json`](./signed-flow-evidence-20261219-match-pair.json)
- Latch unset: [`signed-flow-latch-unset-20261219-match-pair.json`](./signed-flow-latch-unset-20261219-match-pair.json)
- Latch set: [`signed-flow-latch-set-20261219-match-pair.json`](./signed-flow-latch-set-20261219-match-pair.json)

Scratch `featuring_audit_scratch` / `b.v21`. Roles were already persisted on
all 10757 receipt rows, so this export did not re-decode.

Signed tape now:

- pairs a remaining opposite-leg group only when it is exactly two fills on
  the same `transaction_hash`+`token_id`, and either receipt maker/taker
  identity names those two wallets or price and size match;
- prefers a taker identified by any sibling receipt, not only the kept
  row’s own `taker_wallet`;
- treats fingerprint strength as strong only when `log_index` is present;
- folds binary Yes/No onto the subject token before λ / imbalance, flipping
  side (buying No is selling Yes). Multi-outcome stays per token. Unknown
  outcomes keep the subject token only.

Stored `fingerprint_version` is not rewritten. Grouping is not by
transaction alone. Multi-maker same-size sweeps stay uncollapsed.

| Stratum | Counts |
| --- | --- |
| Wallet-side | `agree` 10757; `complement` / `mint_merge` / `true_mismatch` / `unavailable` **0** |
| Aggressor (kept canonical legs) | `agree` 2301, `disagree` 7422, `unavailable` **0** on 9723 kept legs |

Worked example: observation
`a6d04053dd8228a6a3abc8eb137ef327b7c2561a927ab7cb4456113bc6150bfe`, convention
`BUY`, receipt aggressor `sell`, label `disagree`.

On this featured receipt cohort the aggressor histogram is unchanged from
the prefer-taker pack. Opposite-side receipt pairs that already share a
strong fingerprint were already match-once. The remaining 223 opposite
`tx`+`token` groups after that collapse are two makers sharing one taker,
not a clean two-wallet match, so they stay split. Higher aggressor agree is
not the success criterion. Convention is still not aggressor truth.

Latch rematerialize: unset → 25/25 `gated_lambda`, 0 `ok`+null;
process-local `b.v21` → 0/25 `gated_lambda`, 0 `ok`+null.
`.env.featuring-audit` latch key is still absent. G-050 stays Closed.

## Follow-up 2026-12-19 — independent numeric recompute

Append-only receipt:
[`signed-flow-numeric-recompute-20261219.md`](./signed-flow-numeric-recompute-20261219.md).

In-memory Useful rematerialize on 44 mixed-window receipt fills matched an
independent Yes/No-fold recompute for `buy_imbalance_1h` and Kyle λ
(**44/44**). Yes/No fold changes live imbalance versus token-only on all 16
Yes/No samples. Non-Yes/No binaries stay per-token: 28/28 of those samples
match token-only and diverge from a complementary two-outcome fold. 482
receipt fills have no trade-time market snapshot, so fold cannot run without
leaking a later `markets` row. Pairing remains unexercised on this receipt
cohort (151 distinct-fingerprint opposite pairs, 0 receipt-linkable). Latch
stays unpublished.

## Follow-up 2026-12-19 — two-outcome complementary fold

Append-only receipts after folding every two-outcome market, not only
literal Yes/No labels. Historical pack JSON above is unchanged.
`DEFAULT_FEATURE_VERSION` is now `b.v22` because rematerialized λ /
imbalance / `price_before` can change. The publish latch stays unpublished.

- Dual-stratum pack: [`signed-flow-evidence-20261219-two-outcome-fold.json`](./signed-flow-evidence-20261219-two-outcome-fold.json)
- Latch unset: [`signed-flow-latch-unset-20261219-two-outcome-fold.json`](./signed-flow-latch-unset-20261219-two-outcome-fold.json)
- Latch set: [`signed-flow-latch-set-20261219-two-outcome-fold.json`](./signed-flow-latch-set-20261219-two-outcome-fold.json)
- Numeric recompute: [`signed-flow-numeric-recompute-20261219-two-outcome-fold.md`](./signed-flow-numeric-recompute-20261219-two-outcome-fold.md)

Scratch `featuring_audit_scratch` / `b.v22`. Roles were already persisted on
all 10757 receipt rows, so this export did not re-decode.

Shared `yes_equivalent_price` and Useful `fold_signed_flow_fills` now fold
any two-outcome complement onto the subject token (`1 − p`, side flip).
That includes Yes/No, Up/Down, Over/Under, and named binaries. Multi-outcome
stays per-token. Missing trade-time labels fail closed. A later `markets`
snapshot is not used.

| Stratum | Counts |
| --- | --- |
| Wallet-side | `agree` 10757; `complement` / `mint_merge` / `true_mismatch` / `unavailable` **0** |
| Aggressor (kept canonical legs) | `agree` 2301, `disagree` 7422, `unavailable` **0** on 9723 kept legs |

Worked aggressor example on this pack: observation
`5a1e1e304d3366b91d519b4e02478f432f2a06235ab95438311d3b7fef9cacf0`, convention
`BUY`, receipt aggressor `sell`, label `disagree`. Histogram counts are
unchanged from the match-pair pack. Higher aggressor agree is not the
success criterion.

Independent Useful recompute matched the producer on **44/44** mixed-window
samples. Token-only matched **0/44**. Independent Core `price_before_*`
matched **44/44**. Named example `5a1e1e30…` now rematerializes imbalance
`0.38` rather than token-only `1.0`.

Recounted mixed 1h priors with `trade_ts < subject`: **9551 / 10757**. The
earlier **10483** figure is not reproduced by that window. 482 fills still
lack a trade-time snapshot. Pairing remains inert on this receipt cohort
(151 / 0 / 0).

Latch rematerialize: unset → 25/25 `gated_lambda`, 0 `ok`+null;
process-local `b.v22` → 0/25 `gated_lambda`, 0 `ok`+null. After the latch
matched, missing inputs stayed non-`ok` (`size_over_implied_depth` ok on
12/25). `.env.featuring-audit` latch key is still absent. `--rewrite` was
not used. G-050 stays Closed.

Match-once strength is now strong only when `log_index` is present; stored
`strong` without `log_index` no longer collapses. Re-export after that
tightening kept the same histogram:
[`signed-flow-evidence-20261219-two-outcome-fold-log-index.json`](./signed-flow-evidence-20261219-two-outcome-fold-log-index.json).
This receipt cohort has `log_index` on all 10757 fills, so the live counts
did not move.
