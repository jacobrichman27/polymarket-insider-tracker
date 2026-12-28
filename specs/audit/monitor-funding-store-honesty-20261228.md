# Monitor funding store honesty — 2026-12-28

**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-28 16:57–16:58 UTC  
**Soak:** soak30, `observed_at` 2026-12-28 07:01:40–09:01:40 UTC; wallet drain through 09:12 UTC  
**Featuring pin:** `b.v3` / $2,000  
**Featured-code pin on the soak checkout:** local uncommitted `b.v30` repair tree  
**Featured-code pin on this registration branch:** `origin/main` `05919e5` / `b.v29`  
**Cohort:** warehouse `funding_transfers` n=5,026; soak30-window rows n=288  
**Sampling rule:** first 8 soak30-window rows by `md5(tx_hash || 'soak30-monitor-funding-20261228')`, plus first 2 hashed rows in the `to_address` in `wallet_profiles` stratum  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owner:** G-078  
**Disposition:** register the monitor `funding_transfers` store as unusable funding evidence. Do not rematerialize scratch, re-enrich stored soak stamps, start Dune, 008, or research. Do not close G-047–G-052, G-051, G-054, G-055, G-073, or G-076. This note is not human validation.

The soak ran on the local repair checkout. The monitor tracer, persist
path, and table contract are the same on `origin/main`: `FundingTracer`
scans USDC.e and native USDC, stamps clocks from `PolygonClient.get_block`,
stores the raw Transfer integer, and writes `from` / `to` rows keyed only
by unique `tx_hash`. Research funding stays on `proxy_funding`. CodeGraph
was unavailable; source search used `rg`.

G-077 is reserved on a separate uncommitted docs branch for closed-position
profit honesty. This finding is G-078 so the two registrations do not
collide.

## Four checks

**Contract.** `Data.md` stores research funding in versioned
`proxy_funding`. First-funder, last-deposit, token, and exactness come
from Dune or Transfer logs to the proxy. Monitor persist writes
opportunistic `wallet_profiles` and `funding_transfers` after a
fresh-wallet signal. Scoring and alerts run before that persist, and no
detector reads the stored table back. The stored monitor rows do not
carry the research funding contract: collection-time clocks, raw token
units, a single `USDC` label, no pUSD scan, 80k-block lookback, and no
traced-wallet key.

**Census.** Warehouse `funding_transfers` has 5,026 rows from
2026-11-27 15:02 UTC through 2026-12-28 09:01:42 UTC. All 5,026 are
labeled `USDC`. 4,875 / 5,026 clocks sit within 120 seconds of insert
time. 4,363 / 5,026 amounts are at least 1,000,000. Soak30 wrote 288
rows; soak29 wrote 0 while the log provider failed. All 288 soak30
clocks sit within 120 seconds of insert. 248 / 288 soak30 amounts are at
least 1,000,000. Median soak30 stored amount is 24,750,000. 24 / 288
amounts are 0. 55 / 288 recipients are in `wallet_profiles`. 211 / 288
recipients are a named protocol or collateral contract. The same soak
window wrote 397 `proxy_funding` rows, all `transfer_logs_v4`, including
126 hits, 264 misses, 7 partials, 125 pUSD first-funding tokens, and 127
last-deposit clocks.

**Unbiased sample.** The eight hashed soak30 rows all have a recipient
outside `wallet_profiles` and outside `proxy_funding`. Six of those
recipients are the pUSD contract or the collateral adapter. Stored
amounts include 0, 10,000,000, 47,430,000, 98,039,216, 500,000,000, and
1,000,000,000. Every sampled clock is within 17 seconds of insert. The
two hashed profile-recipient rows both name the collateral adapter as
sender. `0xa4be4271…` has a research `hit` whose first funder is
`0xb111d3a9…`, token `pUSD`, last deposit `2026-12-27T02:10:52+00:00`.
The monitor row for that same profile stores amount 1,511,065,638 and a
collection-time clock. `0xe176897c…` is a fresh profile with no
`proxy_funding` row.

**Disposition.** Keep research funding on `proxy_funding`. Do not treat
`funding_transfers` as first-funder, last-deposit, token, amount, clock,
or cluster evidence. Keep G-055, G-073, and G-076 on the research
Transfer path. Register G-078. Do not close anything from this reading.
This hold does not block G-059 rematerialize of featured snapshots.

## Root cause

Five producer facts stack. They are still in the current monitor code.

1. **Clock.** `PolygonClient.get_block` has no Polygon POA middleware.
   The research Transfer scanner already installs it. On `get_block`
   failure the tracer stamps `datetime.now`. A soak30 chain check of
   block 99,748,558 found chain time 2026-12-26 23:39:29 UTC against a
   stored timestamp of 2026-12-28 08:59:42 UTC.
2. **Amount and token.** The tracer stores `Decimal(raw integer)` and
   labels every scanned row `USDC`. Research funding stores decimal
   token amounts and a distinct token label.
3. **Token set and lookback.** The monitor scan covers USDC.e and native
   USDC only, with `DEFAULT_MAX_LOOKBACK_BLOCKS = 80_000`. Research
   scans pUSD and uses the soak lookback.
4. **Wallet key.** `funding_transfers` stores `from_address` /
   `to_address` only. Later hops store the previous sender as recipient,
   often a protocol contract. Unique `tx_hash` drops a later wallet's
   identical hop.
5. **Path split.** Persist happens after fresh-wallet detection. The
   table is not the featured `proxy_funding` writer.

## Sample rows

Hashed soak30 rows:

| id | from | to | amount | block | timestamp | created_at |
| --- | --- | --- | ---: | ---: | --- | --- |
| 6571 | `0xc011a7e1…` | `0xc417fd8e…` | 0 | 99,748,427 | 2026-12-28 08:56:23 UTC | 2026-12-28 08:56:41 UTC |
| 6467 | `0xada100db…` | `0xc011a7e1…` | 0 | 99,746,421 | 2026-12-28 08:06:16 UTC | 2026-12-28 08:06:16 UTC |
| 6281 | `0x7f3ac567…` | `0x632da7ec…` | 500,000,000 | 99,744,670 | 2026-12-28 07:22:11 UTC | 2026-12-28 07:22:11 UTC |
| 6505 | `0xc011a7e1…` | `0xc417fd8e…` | 0 | 99,747,043 | 2026-12-28 08:21:55 UTC | 2026-12-28 08:22:11 UTC |
| 6374 | `0xc417fd8e…` | `0xada10087…` | 98,039,216 | 99,745,269 | 2026-12-28 07:37:19 UTC | 2026-12-28 07:37:19 UTC |
| 6385 | `0xc011a7e1…` | `0xc417fd8e…` | 47,430,000 | 99,745,463 | 2026-12-28 07:42:16 UTC | 2026-12-28 07:42:31 UTC |
| 6292 | `0xc011a7e1…` | `0xc417fd8e…` | 1,000,000,000 | 99,744,702 | 2026-12-28 07:23:18 UTC | 2026-12-28 07:23:35 UTC |
| 6536 | `0xada20000…` | `0xc011a7e1…` | 10,000,000 | 99,747,542 | 2026-12-28 08:34:20 UTC | 2026-12-28 08:34:20 UTC |

Profile-recipient strata:

| id | profile | monitor from | monitor amount | research funding |
| --- | --- | --- | ---: | --- |
| 6402 | `0xa4be4271…` | collateral adapter | 1,511,065,638 | `hit` / pUSD / first funder `0xb111d3a9…` / last deposit 2026-12-27 02:10:52 UTC |
| 6237 | `0xe176897c…` | collateral adapter | 10,000,000 | no `proxy_funding` row |
