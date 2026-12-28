# Funding-scan and covering-join repair — 2026-12-28

**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-28 06:07 UTC  
**Featured-code pin after this change:** `b.v30`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v28`; `b.v29` and `b.v30` rows: 0  
**Featuring pin:** `b.v3` / $2,000  
**Enrichment budget:** default `b.v3` (64 RPC calls); soak `b.v4` (128 RPC calls)  
**Funding writer schema:** `transfer_logs_v4`  
**Latest soak:** soak29, `observed_at` 2026-12-27 19:44:10–2026-12-28 00:44:10 UTC  
**Cohorts:** soak29 eligible fills n=2,378; collateral sample n=30 wallets; recently created sample n=20 wallets  
**Sampling rules:** fills `ORDER BY md5(observation_id || 'bv30-repair')`, first row in each join outcome; wallets `ORDER BY md5(proxy_wallet || 'collateral')`; recently created wallets `ORDER BY md5(proxy_wallet || 'fresh-pusd')`  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owners:** G-072 / G-076 / G-070 / G-067 / G-054 / G-055  
**Disposition:** repair implemented. Scratch was not changed. G-072, G-076, G-070, G-067, G-054, G-055, G-069, G-051, and G-047–G-052 stay Open. This note is not human validation.

This note records the repairs queued in
[`soak29-enrichment-repair-queue-20261228.md`](./soak29-enrichment-repair-queue-20261228.md)
and [`funding-covering-clocks-20261227.md`](./funding-covering-clocks-20261227.md).
CodeGraph was unavailable; source search used `rg`. No post-repair
enrichment ran, so the warehouse cannot yet prove `b.v30` behavior.

## Collateral sample

Thirty soak29 wallets with a fill of at least $2,000 and a known block.
Inbound Transfer logs of every token were read over the 90,000 blocks
ending at each wallet's first fill block. No request failed.

| Token | Wallets | Transfers |
| --- | ---: | ---: |
| pUSD `0xc011a7e12a19f7b1f670d46f03b03f3342e82dfb` | 30 | 10,005 |
| USDC.e | 3 | 3 |
| Native USDC | 0 | 0 |

All three USDC.e transfers came from the protocol contract
`0xc417fd8e9661c0d2120b64a04bb3278c17e99db1`.

pUSD arrived from 51 senders:

| Sender | Transfers | Wallets |
| --- | ---: | ---: |
| `0xa1200000d0002264c9a1698e001292d00e1b00af` | 5,591 | 22 |
| Zero address (mint) | 4,201 | 18 |
| `0xe3333700ca9d93003f00f0f71f8515005f6c00aa` (exchange) | 47 | 12 |
| `0x2c2795ea295d5eb51f9121b728ed2ea4e936a709` | 13 | 12 |
| `0xfdb1b8dc7f5789a0c9a398026585b8b10fba5507` | 10 | 10 |

The missing pUSD scan explains the miss-heavy funding results.

Classifying each of the 10,005 pUSD inflows by its transaction:

| Kind | Inflows |
| --- | ---: |
| Batched redemption payouts | 5,591 |
| Zero-value transfers | 3,590 |
| Position payouts | 599 |
| Trade settlements | 96 |
| Exchange payments | 74 |
| Rewards and rebates | 33 |
| Onramp deposits | 12 |
| Direct transfers | 10 |

A prototype of the rule over 250,000 blocks found external deposits for
11 of the 30 wallets (6 direct, 5 routed). Of 477 soak29 wallets, 23 were
created after 2026-12-24. All 20 sampled from those had an external
deposit, and 17 were routed. One wallet is in both samples. The deposit
contract `0xc8a6871d4ec4dae64f605db0f8a0b3d9ef928d64` funded 7 of the 49
distinct wallets.

## Repair

### Covering-row order (G-072)

- The G-069 covering predicate is unchanged.
- The join picks the closest covering `hit`, else the closest covering
  row, then the latest `known_at`.
- Rows the hydrate arm cannot reuse rank last, so an outdated hit does
  not hide a newer walk and cause another walk on every fill.
- Upgrade retirement and `scripts/core_field_recompute_spotcheck.py` use
  the same order.

### Funding scan reliability (G-076)

- `ARCHIVE_FUNDING_LOGS_RPC_URL` selects a dedicated log provider. It is
  stored as a secret, and logs show only its host.
- Workers share one guard per provider host: 8 requests per second, two
  retries with backoff, and a 60 s pause after five failed chunks.
- The scan window ends at the fill's block. When the block is unknown it
  is estimated from the chain head.
- All collateral tokens are read in one request, and every request is
  charged to the RPC budget. The second pass reuses chunks already read.
- After an incomplete scan, that wallet is not rescanned for 30 minutes.
- The failure cause is stored in `scan_failure`, apart from
  `exactness_reason`.
- The V2 exchanges are treated as protocol senders.

### Funding covering clocks (G-070)

- First and last deposit clocks are written independently. Log
  timestamps are used when the provider returns them.
- A row with deposits covers a fill only when the last deposit clock or
  block is at or before the fill. A Dune row with only a first deposit
  uses that clock.
- An empty complete scan covers only fills at or after its
  `scan_horizon_at`, while its lookback still overlaps.
- Pending rows and truncated empty partials do not cover.
- A covering `hit` outranks a later partial or empty scan.
- Funding reuse is recomputed after receipt decoding supplies the fill
  block.

### `neg_risk` copy (G-067)

- Featuring copies boolean as-of Gamma `negRisk` onto every fill it
  stamps. The markets arm copies it again for enriched fills.
- Fills with no as-of market, and combo payloads without `negRisk`, stay
  null.

### Monitor-queue filter (G-054)

- Under collect-priority, trades below the fresh-wallet detector floor
  skip the monitor queue. They are counted inline so health and
  processed-trade counts stay intact.
- `polymarket_ingest_monitor_filtered_total` counts those trades.

### pUSD funding scan (G-055)

- `transfer_logs_v4` reads pUSD with USDC.e and native USDC in one request
  and labels pUSD deposits `pUSD`. Older rows are rescanned on the next fill.
- Inflows under $1 are ignored.
- Protocol inflows include the exchanges, the batched payout contract
  `0xa1200000d0002264c9a1698e001292d00e1b00af`, collateral adapters,
  reward and rebate distributors, and Perps deposit withdrawals.
- Only pUSD mints made by the onramp
  `0x93070a847efef7f70739046a929d47a521f5b8ee` can be deposits.
- An inflow in the same transaction as the wallet's exchange fill is a
  trade settlement.
- Remaining candidates are checked by receipt. Exchange or position-token
  activity, or a sender paying 20 or more recipients, is protocol.
- For a mint, the funder is the address that supplied the USDC.
- `funding_route` is `router_or_deposit` for onramp deposits, senders that
  wrapped pUSD in the same transaction, and known deposit services.
  Otherwise it is `direct`.
- Routed funding keeps its timing and amount and stays out of funder
  clusters with status `routed_funding`. `first_funding_exact` is unchanged.
- A stored creation time was mapped to a block at a fixed 2 s per block.
  Polygon now produces a block about every 1.5 s, so the scan could start
  after creation and miss the first deposit while claiming exactness. The
  scan now starts at or before creation using measured block time.

### RPC budget

- The default RPC cap rises from 8 to 64 under `enrichment_budget_version`
  `b.v3`. That covers the receipt, the creation search, the 80,000-block
  funding walk, follow-ups, and retries.
- The soak configuration uses 128 calls under `b.v4` for its 250,000-block
  lookback and the inflow checks.
- Regime-upgrade backfill skips any fill that already has enrichment work
  under any budget version, so the bump does not re-enrich stored fills.

## Four checks

**Contract.** `Data.md` asks for lifetime and funding facts from before
the fill and a durable `trades.neg_risk` copy.

**Census.** New joins applied read-only to stored soak29 eligible fills:

| Wallet join outcome | Fills |
| --- | ---: |
| Same hit | 1,047 |
| Closer hit | 202 |
| Partial replaced by a hit | 15 |
| Same partial | 401 |
| Closer partial | 704 |
| Same miss | 4 |
| No covering row | 5 |

Funding: 260 fills have a covering hit under the new rule and 2,118 have
no covering row. Of 438 stored hits, 181 have no deposit clock or block.
No stored hit uses `transfer_logs_v4`, so wallets are scanned again on
their next fill. No stored row has `first_funding_exact` true.

`neg_risk`: all 2,378 fills have a boolean as-of `negRisk` (247 true,
2,131 false). Across stored markets, 69,978 rows carry a boolean
`negRisk` and 6,458 combo payloads omit it.

**Unbiased sample.**

- Closer hit: `109c7da4258569edc62c5be4561353d7e71d5a94b32fb296b9886f4f847019f5`,
  fill 2026-12-28 00:07:23 UTC. Horizon moves from 2026-12-25 22:54:56 to
  22:55:01 UTC.
- Partial replaced by a hit: `f338e0511ff43ebf5904b47e2c1c3ea92927040b67bfa1607b8cecfb216a31c0`,
  fill 2026-12-27 20:47:35 UTC. A partial with horizon 2026-12-18 05:15:06
  UTC gives way to a hit with horizon 17:00:46 UTC.
- Closer partial: `cbce0e2cb52779cb77f6afab811149dc34d08030ed15d11186d737cf055e8893`,
  fill 2026-12-28 00:22:47 UTC. Horizon moves from 2026-12-26 18:48:22 UTC
  to the fill itself. Its covering funding hit was written 2026-12-04,
  with last deposit 2026-12-04 03:37:01 UTC.

**Live scan check before pUSD.** The scanner ran on the first three sampled
wallets in an in-memory database through
`polygon-bor-rpc.publicnode.com`, with a 250,000-block lookback. Each
finished as `miss`, ended at the fill block, took about 8 s, and used 56
of 64 RPC calls including the receipt call.

**Live pUSD scan check.** `transfer_logs_v4` ran in an in-memory database
with the soak RPC configuration and each wallet's fill time.

| Wallet | Result | Route | RPC calls | Seconds |
| --- | --- | --- | ---: | ---: |
| `0x7c3db723` | hit | direct | 75 | 15.9 |
| `0x709800e7` | hit | router_or_deposit | 51 | 7.3 |
| `0x72e2c237` | miss | — | 55 | 8.9 |
| `0x228b8d11` | miss | — | 71 | 24.2 |
| `0x821dab05` | hit | direct | 85 | 45.9 |

Each included the creation search. The first three are the start of the
sample; the last two are the busiest sampled wallets. The first four used
35–43 calls under the default 64-call cap and 80,000-block lookback. The
`0x821dab05` hit is a $1 transfer from another wallet.

The first four recently created wallets, scanned from their stored
creation times, were all exact routed hits in 5–28 calls. `0x24b9bb9e`
now finds its 2026-12-24 11:12 UTC deposit.

**Disposition.** Land the repair, then use the next soak to prove it.

## Local verification

- New tests: `tests/ingestor/test_covering_join_order.py`,
  `tests/ingestor/test_funding_scan_reliability.py`,
  `tests/ingestor/test_neg_risk_copy.py`,
  `tests/ingestor/test_funding_inflow.py`.
- `scripts/verify.py --profile static`: passed.
- `scripts/verify.py --profile compatibility`: 5,143 passed, 24 skipped.
  Four of the skips are security-gate tests that need a clean checkout.
- After the RPC budget increase, `static` passed and `compatibility`
  reported 5,144 passed, 24 skipped.
- After the pUSD scan, `static` passed and `compatibility` reported
  5,153 passed, 24 skipped.
- `scripts/verify.py --profile services`: passed.
- `quality.verify` was not run on this checkout.

## Still open

- Reward distributors and deposit services are fixed address lists. A new
  distributor paying fewer than 20 recipients would look like a deposit,
  and a new deposit service would be labeled `direct`.
- A curated Dune first fund with no `funding_route` can still be clustered.
- The default 80,000-block lookback is about 33 hours, so most older
  wallets will miss on that setting.
- Scratch still holds unfinished `b.v2` work. It will run with the new
  caps while its work rows keep the `b.v2` stamp. Hydrate upgrades are
  limited per budget version, so a wallet can receive a `b.v4` upgrade
  after a `b.v2` one.
- At 8 log requests per second, a full 250,000-block scan takes at least
  3.5 s of shared provider time, plus the inflow checks. Very active
  wallets return thousands of logs and can take most of a minute.
- Two workers that start on a new wallet at the same moment can both
  scan it.
- A fill enriched after a later fill of the same wallet may have no
  covering funding row and scans again.
- `neg_risk` is copied onto unfeatured fills only while featuring runs.
  64 of 66 pending regime upgrades have no as-of market.
- G-071 and G-073 follow the next soak.
- Scratch `trade_features` not rematerialized (G-059).
