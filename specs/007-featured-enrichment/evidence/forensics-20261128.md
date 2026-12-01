# Forensic sample — featured receipt decode (2026-11-28)

**Cohort**: disposable `featuring_audit_scratch`  
**Export**: [`cohort-audit-20261129T032842Z.json`](./cohort-audit-20261129T032842Z.json)  
**Prerequisite fix**: [`receipt-reuse-honesty-20261127.md`](./receipt-reuse-honesty-20261127.md)

## Automated rates (post-reuse fix + drain)

- `lying_ok_partial` = 0 (no `ok`/`partial` without `onchain_direction`)
- Classifiable ≈ 5176 in DB; export slice 5000 (script limit)
- Disagreement histogram on directed rows: **100% agree** (0 complement / mint_merge / true_mismatch)
- Weak collision suspects: 26 / 4697 keys
- Strong FP on all exported directed rows
- **No `mint`/`merge` labels** observed in cohort (A-007 still open / unobserved)

## Manual Polygonscan samples (operator + agent assist)

### `ok` / agree

| tx | wallet | log | API | onchain | Result |
| --- | --- | --- | --- | --- | --- |
| `0x9bb423eb…0921` | `0x84cfffc3…2f63` | 173 | BUY | buy | **Pass** — maker BUY, matching token |
| Additional listed `ok` BUY/SELL samples | (see session list) | | | | Operator: looks good |

### `partial` (multi-match sweep)

| tx | wallet | first log | matches | API | onchain | Result |
| --- | --- | --- | --- | --- | --- | --- |
| `0x095cc96b…ed38` | `0xf8f0c5e6…fd07` | 892 | 3 (892, 902, 914) | BUY | buy | **Pass** — wallet is **taker**; maker side SELL → taker buy; `partial` justified by multi-match |

Operator confirmation (2026-11-28): sampled `ok` and `partial` rows validate on Polygonscan Logs.

## Interpretation (critical)

1. **Receipt decode + V2 OrderFilled path** is trustworthy for wallet-level `onchain_direction` when status is `ok`/`partial` with locators present.
2. **100% agree** means API `side` and wallet on-chain direction align in this cohort when decode succeeds — expected if both measure the same wallet leg. It does **not** by itself prove convention-canonical-leg vs aggressor-role KPI.
3. **`partial`** correctly flags multi-`OrderFilled` sweeps; direction can still be right; fingerprint grain remains the residual risk (A-004/A-005 sensitivity).
4. **A-007 mint/merge** not exercised here — do not claim mint/merge decoder proven from this run.

## Disposition suggestion

| Item | Suggested |
| --- | --- |
| A-001 (vocab + decode honesty) | Strong progress; reuse fix + forensics support |
| A-003 / A-005 | A-003 sampled 2026-11-29 ([weak-collision-a003-20261129.md](./weak-collision-a003-20261129.md)); A-004/A-005 sampled 2026-11-30 ([rematerialize-sweep-a004-a005-20261130.md](./rematerialize-sweep-a004-a005-20261130.md)) |
| A-006 signed-flow histogram | Sample floor met; class mix is agree-only — document as wallet-side agreement, not full aggressor gate close |
| A-007 mint/merge | Still open (unobserved) |
| G-047–G-051 | Do **not** close solely on this; append evidence, close only when backlog criteria + main-verified agree (T062) |
