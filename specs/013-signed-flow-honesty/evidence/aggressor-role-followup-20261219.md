# Aggressor disagree follow-up — 2026-12-19

**Slice:** `013-signed-flow-honesty`  
**Gap:** G-050 (already Closed on the dual-stratum pack; this receipt does **not** reopen it)  
**Proof cohort:** `featuring_audit_scratch` (disposable; never burn-in)  
**feature_version:** `b.v20`  
**JSON:** [`aggressor-role-followup-20261219.json`](./aggressor-role-followup-20261219.json)

This is an append-only interpretation receipt. It does **not** replace
[`signed-flow-evidence-20261219.json`](./signed-flow-evidence-20261219.json).

## Pack result being interpreted

Kept convention legs: **9723**. Aggressor `agree` **1909** (19.6%) /
`disagree` **7814** (80.4%). Wallet-side agree remains **10757 / 10757**.

013 success criteria required the aggressor table to be measured and labeled.
They did **not** require a high agree rate. The publish latch still must not
flip from rates alone. Default latch remains unpublished.

## Why disagree is the majority

Receipt aggressor is the **taker** direction. The current convention picker
keeps the first strong-fingerprint observation (`dedupe_by_strong_fingerprint`,
first wins). When that kept fill’s wallet is the **maker**, API `side` is the
opposite of the taker, so the aggressor label is `disagree`.

Follow-up decode of the **80 newest** scratch receipt fills:

| Role | Count | Aggressor label |
| --- | --- | --- |
| maker | 63 | `disagree` 63 |
| taker | 17 | `agree` 17 |

Role and label locked **80 / 80**. Worked pack example
`5a1e1e304d3366b91d519b4e02478f432f2a06235ab95438311d3b7fef9cacf0` is a
**maker** `BUY` against receipt aggressor `sell`.

This is convention error, not a wallet-side decode failure. Wallet-side
`side` vs `onchain_direction` still agrees on the classifiable set.

## Coverage limits (report beside the KPI)

Data.md requires featured-receipt coverage limits beside the signed-flow KPI.

On this scratch set:

- 10757 receipt `ok`/`partial` fills, all with `log_index`
- 9723 strong-fingerprint groups; **8756** singletons
- 736 opposite-side strong-fingerprint pairs
- opposite-leg wallet present on the same tx/token for **4886 / 10757** fills

Featured-only receipts bias the sample toward featured wallets. On this
cohort those fills are mostly makers, so convention-signed flow is inverted
relative to the initiator more often than a 50/50 maker–taker mix would be.

Strong fingerprints use `tx|token|log_index`. Maker and taker `OrderFilled`
logs usually do **not** share that key, so match-once often cannot collapse
the pair even when both legs exist on the tape.

## Analysis contract

- λ / imbalance / depth stay **convention-signed** Useful fields.
- Publishing G-050 does **not** make convention aggressor truth.
- After a latch, primary studies still need the disagreement class labeled;
  19.6% agree is **not** initiator-ready evidence.
- Data.md signed-flow convention is prefer taker when the receipt identifies
  one, else Collection tape order. The current picker is first strong
  fingerprint. That picker gap is recorded here; 013 did not rewrite tape
  signing to prefer taker.

## Disposition

G-050 stays Closed. Default `ARCHIVE_SIGNED_FLOW_PUBLISH_FEATURE_VERSION`
stays empty. This follow-up does **not** close G-047–G-049 / G-051 / G-052
and does **not** ship wash exclusions.

## Follow-up 2026-12-19 — picker now prefer-taker

The 19.6% / first-strong-fingerprint notes above remain the historical
record of the first pack. T027–T029 then changed signed tape to match-once
and prefer the receipt taker when known, else Collection tape order.

Append-only pack:
[`signed-flow-evidence-20261219-convention-picker.json`](./signed-flow-evidence-20261219-convention-picker.json).
On the same scratch cohort, aggressor agree moved to 2301 / 9723 kept legs
(23.7%); disagree stayed the majority. Strong fingerprints still rarely
collapse maker+taker logs, so prefer-taker cannot by itself make convention
initiator-ready.
