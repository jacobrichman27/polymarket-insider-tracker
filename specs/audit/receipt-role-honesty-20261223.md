# Receipt-role honesty — A-001 / A-005 / G-047

**Logged:** 2026-12-23  
**Owners:** A-001, A-005, G-047  
**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-23T16:45Z  
**Tape span:** 2026-11-27T14:44:50Z → 2026-12-18T22:29:49Z  
**Featured-code pin:** `b.v22`  
**Scratch `trade_features` pins:** mixed `b.v1`–`b.v20`  
**Live warehouse:** not used  

This receipt continues the paused 007 featured-ops audit far enough to explain
why scratch featured `receipt_status=ok` looked maker-only. It specifies a
bounded decode rule. It does **not** change producers, rematerialize scratch,
close G-047–G-052, or authorize 008. This is an intermediate inspection, so a
sample canvas is not required.

## Four checks

1. **Contract.** Analysis-contract role uses `proxy_wallet` vs stored
   `maker_wallet` / `taker_wallet`. That rule is honest only when those fields
   come from a maker-order `OrderFilled`. V2 also emits a taker-order
   `OrderFilled` whose `maker` is the aggressor and whose `taker` is the
   exchange. Current decode treats a unique match as `ok` and more than one
   wallet/token match as `partial`. Data.md already notes that taker legs may
   show the exchange as `taker`.
2. **Census.** Featured distinct observations `n=10,788`. Tape `n=4,341,339`.
   Receipt attempts on tape equal the featured attempted set plus 30
   unfeatured `failed` rows.
3. **Unbiased sample.** One featured row per receipt-role stratum, ordered by
   `md5(observation_id || trade_ts)`, not newest / receipt-ok / maker-only.
   Each sampled tx was re-read from public Polygon RPC and decoded with the
   stored rule after converting normalized tuple logs to lists.
4. **Disposition.** Keep `partial` and both roles in primary cohorts. Repair
   the decode rule, the current tuple/`json_array` receipt regression, and
   stale `failed` rows that still carry locators. Do not treat exchange
   addresses as counterparties. Do not close G-047 from this note.

## Why `ok` looked maker-only

Polymarket CTF Exchange V2 emits one maker-order `OrderFilled` per resting
fill (`maker` = resting wallet, `taker` = aggressor wallet) and then one
taker-order `OrderFilled` (`maker` = aggressor wallet, `taker` = exchange).
`Trading.sol` `_emitTakerFilledEvents` sets `taker: address(this)`.

Current `decode_receipt_for_trade` matches every `OrderFilled` whose token
equals the observation token and whose maker or taker equals `proxy_wallet`:

- one match → `ok` when direction is buy/sell
- more than one match → `partial`, keeping the first log
- role is later read as maker if `proxy_wallet == maker_wallet`

That combination produces the scratch pattern:

| Stored role × status | n | What the receipt actually is |
| --- | ---: | --- |
| `ok` + `proxy == maker_wallet` + `taker_wallet` is a wallet | 5,159 | True maker; unique maker-order log |
| `ok` + `proxy == maker_wallet` + `taker_wallet` is an exchange | 2,482 | True **taker**; unique taker-order log because maker-order logs used the complementary token |
| `partial` + `proxy == maker_wallet` | 815 | True maker with more than one maker-order log |
| `partial` + `proxy == taker_wallet` | 2,301 | True taker; maker-order log(s) plus the taker-order echo |
| `failed` | 31 | Status `failed`, but locators remain; current re-decode succeeds |

There are **0** stored `ok` takers because a same-token taker always matches
at least the maker-order log and the taker-order echo. Complementary-token
takers match only the taker-order log, so they store as `ok` and are labeled
maker. Filtering to `receipt_status=ok` is therefore not a true maker cohort.
It is 5,159 makers plus 2,482 mislabeled takers.

True featured roles on this warehouse: makers 5,974; takers 4,783; failed 31.

Exchange addresses stored as `taker_wallet` on featured `ok` rows:

| Exchange | n |
| --- | ---: |
| `0xe111180000d2663c0091e4f400237545b87b996b` | 1,330 |
| `0xe3333700ca9d93003f00f0f71f8515005f6c00aa` | 832 |
| `0xe2222d279d744050d28e00520010520000310f59` | 320 |

All 2,482 exchange-taker `ok` rows have `token_obs_in_tx = 1` and another
wallet on a different token in the same tx.

## Census

### Featured receipt × stored role

| receipt_status | stored role | n |
| --- | --- | ---: |
| ok | maker | 7,641 |
| partial | maker | 815 |
| partial | taker | 2,301 |
| failed | role_unknown | 31 |

Tape attempted receipts: `ok` 7,641 / `partial` 3,116 / `failed` 61 /
`not_attempted` 4,330,521. Featured rows are the receipt-attempt population
except 30 unfeatured `failed` rows.

### Grain

Every featured stored taker has exactly one API observation for that wallet
in the tx. `fills_in_tx` counted from API rows therefore cannot see a taker
sweep. 1,245 featured stored takers share `(tx, token)` with exactly one
other tape row, always the decoded maker. Of those, 559 makers are featured
`ok` and share `log_index`; 686 makers are unfeatured `not_attempted`.

8,750 / 10,788 featured observations have at least one same-tx tape leg with
`receipt_status=not_attempted`.

### Failed leftovers

All 31 featured `failed` rows still store `onchain_direction` and `log_index`.
Re-decode of those 31 receipts with the stored rule, after the tuple workaround,
returns `ok` 15 / `partial` 16 / `failed` 0. Leftover `log_index` matches the
fresh decode. `failed` is not a current no-match result.

## Current decoder regression

On 2026-12-21, `json_array` began requiring a `list`. `normalize_receipt`
still stores `logs` and `topics` as tuples. The live HTTP fetcher returns
`normalize_receipt(...)`, and `decode_receipt_for_trade` then sees no logs.
A current re-decode of the first stratified sample through that path returns
`failed`. Scratch rows were decoded before that tightening. Tests build list
receipts, so they do not catch this. Any new receipt attempt or rematerialize
on current code would fail closed to `failed`.

## Unbiased samples

Sampling rule: featured rows in each stratum, `ORDER BY md5(observation_id ||
trade_ts)`, first row. Public RPC re-read 2026-12-23.

| Stratum | observation_id | Stored | Chain / stored-rule re-decode |
| --- | --- | --- | --- |
| exchange-taker `ok` | `92828e02…b932` | BUY 0.39, $3,900, `ok`, log 175, taker=`0xe333…00aa` | True taker. Seven complementary maker-order logs; unique same-token match is taker-order log 175. |
| true maker `ok` | `a1a90067…1b49` | BUY 0.654, $6,327.45, `ok`, log 172, taker wallet `0x9140…2449` | Unique maker-order log 172. |
| maker `partial` | `5bc7c96a…4ae` | BUY 0.46, $4,264.46, `partial`, log 62 | Two maker-order logs, 62 and 64. |
| stored `failed` | `ee0a80b5…c04` | BUY 0.82, $7,265.20, `failed`, leftover log 449, maker/taker null | Fresh decode `ok`, unique maker-order log 449, taker `0x84cf…2f63`. |
| taker `partial`, alone on token | `0ea941ca…9bff` | SELL 0.9906, $2,662.93, `partial`, log 26 | Three same-token maker-order logs plus taker-order log 34. Harvest price. |
| taker `partial`, featured maker pair | `f594105a…b555` | BUY 0.38, $79.42, `partial`, log 572 | Same-token maker-order log 572 plus taker-order log 576. Complementary maker-order log 570 ignored by token filter. |
| taker `partial`, unfeatured maker pair | `39dcfd86…a538` | SELL 0.39, $3.90, `classifier_control`, `partial`, log 411 | Maker-order log 411 plus taker-order log 413. |
| taker `partial` sweep | `350ed47a…840f` | SELL 0.996, $11,973.92, `partial`, log 2403 | Two maker-order logs plus taker-order log 2409. Harvest price. |

G-056 `maker_ok` sample `13a2326c…` is a true maker (`taker_wallet` is a
wallet). G-056 `taker_partial` sample `8b4c0864…` is a true taker stored
from the first maker-order log.

## Bounded decode rule

A repair is needed. The stored `ok` / maker-only reading is a decoder
artifact, not a market fact.

1. Read normalized receipt logs and topics as sequences, including the tuples
   produced by `normalize_receipt`. Add a regression that
   `decode_receipt_for_trade(normalize_receipt(receipt))` matches the same
   fill as a list-shaped receipt.
2. Keep the three exchange addresses as a closed set:
   `0xe111180000d2663c0091e4f400237545b87b996b`,
   `0xe2222d279d744050d28e00520010520000310f59`,
   `0xe3333700ca9d93003f00f0f71f8515005f6c00aa`.
3. Classify a V2 `OrderFilled` as a **taker-order event** when `taker` is one
   of those exchanges, and as a **maker-order event** otherwise.
4. Role: maker if the observation wallet is `maker` on a maker-order event;
   taker if the observation wallet is `taker` on a maker-order event or
   `maker` on a taker-order event. Never store an exchange as
   `counterparty_wallets`.
5. Status: `ok` when the observation maps to one economic fill. A taker-order
   echo of the same aggressor/token is not a second fill. `partial` remains
   for a maker with multiple maker-order logs, or a taker whose maker-order
   legs cannot be assigned to this API observation. A complementary-token
   taker with one complementary maker is `ok` and role taker. A
   complementary-token taker sweep with multiple makers stays `partial`.
6. Direction stays the wallet’s buy/sell. On a taker-order event, `side` is
   the aggressor’s side. On a maker-order event, taker direction is the
   inverse of maker `side`.
7. Locators: makers keep the maker-order `log_index`. Takers should keep a
   stable fill locator; preferred is the assigned maker-order log when one
   exists, else the taker-order log. Do not treat maker and taker
   `log_index` as automatically shared.
8. Failed decode must clear direction, locators, fee, maker, taker, and
   counterparties. Re-decode the 31 featured `failed` leftovers after the
   rule lands.
9. Below-notional counterparties: research that needs opposite-leg role or
   counterparty should decode already-fetched receipts for same-tx
   unfeatured legs. FR-017 already caches one receipt per tx. Featuring those
   legs is not required for that decode. 8,750 featured observations currently
   sit next to unattempted same-tx legs.

Until that repair and a scratch receipt rematerialize, keep the G-056
primary-cohort rule: include makers and takers, including `partial`. Do not
read stored `ok` as maker. Do not read stored `proxy == maker_wallet` as
aggressor truth when `taker_wallet` is an exchange.

## Disposition

| Finding | Keep / repair / exclude / register |
| --- | --- |
| Stored `ok` is maker-only | Repair. 2,482 of those rows are takers. |
| Stored takers sit in `partial` | Repair the taker-order echo; keep remaining true multi-fill `partial`. |
| Exchange stored as `taker_wallet` | Repair. Not a counterparty. |
| Current `normalize_receipt` + `json_array` decode | Repaired on `main` `f087a4c`. Scratch rows still need re-decode. |
| 31 featured `failed` with leftover locators | Repair / re-decode. |
| Same-tx unfeatured `not_attempted` legs | Decode from cached receipts if opposite-leg research needs them. |
| Harvest prices 0.9906 / 0.996 in taker samples | Keep labeled extreme-price strata. |
| G-047–G-052 | Remain Open. This note does not close them. |

## Follow-up — 2026-12-23 decoder landing, fees, and pair-assist

Decoder repair landed on `main` `f087a4c`. Scratch receipts are still not
re-decoded. Stored featured roles, statuses, and fees remain the pre-repair
values.

A later fee / leftover-failed dive and a pair-assist dive are recorded in
[`counterparty-fee-honesty-20261223.md`](./counterparty-fee-honesty-20261223.md).
Stored same-token taker fees still follow the pre-repair maker-order log.
Complementary-token taker fees already match the taker-order event. High
dollar fees on large complementary BUY fills are real chain fees. All 31
featured `failed` rows still store leftover locators, fees, and
counterparties. `apply_tape_pair_assist` then overwrites counterparties
with every other same-tx tape wallet. G-065 owns that pair-assist repair.

## Next

Repair pair-assist / counterparty honesty (G-065 / A-011) before scratch
receipt re-decode. Then re-decode scratch receipts with the landed V2 rule,
including taker-order fees and the 31 featured `failed` leftovers. Do not
specify 008 until that re-decode and the remaining research-readiness
queue land. Hydrate/funding snapshot honesty remains the next producer item
after pair-assist repair and receipt re-decode are queued.

## Follow-up — 2026-12-24

Owner decision: paid Dune populate waits until just before the continuous
research run. 008 specify does not wait on that paid sync. Fully-enriched
identity bind was later repaired locally under `b.v26`. The current
queue lives on [`docs/research-archive-roadmap.md`](../../docs/research-archive-roadmap.md).
This note does not close G-047.
