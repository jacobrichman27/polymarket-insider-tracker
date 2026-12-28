# Featured funding top-up refresh — 2026-12-27

**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-27 19:03–19:11 UTC  
**Featured-code pin on `main`:** `b.v27`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v26`; soak28 finished snapshots are `b.v26`  
**Featuring pin:** `b.v3` / $2,000  
**Latest soak:** soak28, `observed_at` 2026-12-27 01:46:54–03:46:54 UTC  
**Cohorts:** `proxy_funding` n=9,539; funding `hit` rows n=438; current-schema reusable latest `hit` wallets n=3; later eligible fills after those latest reusable hits n=4  
**Sampling rule:** `ORDER BY md5(observation_id || 'funding-topup-refresh-20261227' || trade_ts::text)` on later eligible fills after a first current-schema non-protocol hit  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owners:** G-073 / G-051 / A-014  
**Disposition:** register G-073. Repair the featured top-up refresh after G-070 and before G-059 rematerialize. Do not rematerialize scratch. Do not re-enrich stored soak stamps. G-051 and G-047–G-052 stay Open. This note is not human validation.

This note records the dive after completed funding hits were found reused
without the featured top-up refresh named in `Data.md`. CodeGraph was
unavailable; source search used `rg`. Monitor-path `funding_transfers` is
not archive Transfer evidence. This dive did not call Polygon.

## Four checks

1. **Contract.** `Data.md` runs Transfer logs on funding-cache miss or
   featured top-up refresh. `last_deposit_at` is the most recent inbound
   stablecoin transfer before this trade. Funding inbounds are
   event-sourced and rebuilt by event time before `trade_ts`. Current
   reuse keeps a current-schema completed hit unless the payload still
   names a protocol funder, creation is unfinished, a miss cooldown has
   elapsed, or a partial scan is incomplete. A completed hit with
   creation set is reused. The Transfer walk itself stops at the
   enriching fill's block.
2. **Census.** Funding hits 438: schema `transfer_logs_v1` 184, null 181,
   `v2` 69, `v3` 4. Latest current-schema hits with clocks, creation set,
   and no protocol funder: 3 wallets. Later eligible fills after those
   latest reusable hits: 4 fills / 1 wallet. Wallet
   `0x60a92c8620846d81f5ea17b0564e0d4b7c545a71` wrote one `v3` hit at
   2026-12-18 22:06:24 UTC with `last_deposit_at` 2026-12-16 22:05:02 UTC
   and no later funding version. Four later `b.v3` eligible fills on
   2026-12-26/27 reuse that hit. Fully-enriched `last_deposit_at` stays
   2026-12-16 22:05:02 UTC and `last_deposit_at` `field_status=ok`.
   Wallet `0x9a3fa403a6666eef75f92f181fcf13f9c051914a` wrote a `v3` hit
   at 2026-12-16 00:27:46 UTC with `last_deposit_at` 2026-12-12 00:39:22
   UTC and `wallet_created_at` null. A later 2026-12-18 fill rescanned
   because creation was unfinished, then stored `last_deposit_at`
   2026-12-18 06:25:27 UTC. That later clock is warehouse proof that a
   later deposit can exist after an earlier hit. The later completed
   `0x9a3f…` hit is now reusable. Archive `proxy_funding` stores a
   summary payload, not inbound source rows. Later eligible fills after
   any first hit: 1,035.
3. **Unbiased sample.** Later eligible fills after a first current-schema
   non-protocol hit, sampling rule above. The first five matches include
   frozen `0x60a9…` fills and one `0x9a3f…` fill whose later rescan
   changed `last_deposit_at`.
4. **Disposition.** Register G-073. A reused hit whose scan stopped at an
   earlier fill is not this fill's last deposit. Repair after G-070 so
   the refresh writes deposit clocks, and before G-059 rematerialize.
   Do not treat A-014's older miss/top-up name as proof that hit reuse
   refreshes later deposits. G-070 stays the covering-clock join.

## What was ruled out

| Candidate | Result |
| --- | --- |
| Every stored hit is reused forever | Ruled out. Old schema, protocol-funder payloads, unfinished creation, miss cooldown, and incomplete partials still block reuse. Scratch currently has only 3 reusable `v3` hit wallets. |
| Miss cooldown is the featured top-up refresh | Ruled out. Miss rescan collects a later first deposit after a miss. It does not refresh `last_deposit_at` on a completed hit. |
| G-070 covering clocks already own this | Ruled out. G-070 is missing clocks and cover-all. This finding is later-fill last-deposit freeze after a clocked reusable hit. |
| Monitor `funding_transfers` proves or disproves later archive deposits | Ruled out as archive evidence. That table is the monitor path and ends 2026-12-18 22:29:49 UTC. |

## Root cause

The funding arm treats a current completed hit as a finished cache. Later
featured fills stamp that hit and copy its `last_deposit_at`. The
producer does not persist inbound Transfer rows, does not record a scan
horizon at the enriching fill, and does not refresh deposits between that
earlier scan and this fill. `Data.md` asked for a featured top-up
refresh. The implemented later-deposit path is miss cooldown, protocol
rescan, unfinished creation, and schema upgrade.

On wallet `0x60a9…`, creation was already set, so the Dec 18 hit stayed
reusable. Four later eligible fills kept `last_deposit_at`
2026-12-16 22:05:02 UTC and published `last_deposit_to_trade_secs` of
848,255–878,295 seconds with `field_status=ok`. The warehouse does not
prove that this wallet received a later external deposit; it proves that
reuse copies the earlier last-deposit clock and cannot see a top-up that
landed after that scan. On wallet `0x9a3f…`, creation was still null, so
a later fill rescanned and found `last_deposit_at` 2026-12-18 06:25:27
UTC. If that later fill had reused the Dec 16 hit, last-deposit timing
would have stayed on 2026-12-12.

## Impact

`last_deposit_to_trade_secs` and `funding_to_notional_ratio` are Core
reactivation fields. A later fill that reuses an earlier hit can hide a
top-up that landed after the earlier scan and before this fill. Current
scratch exposes few reusable `v3` hits, so the stored freeze is small
today. Continuous collection will create more later fills on the same
wallets, and hit reuse will then be the common path. Covering-clock
repair (G-070) does not by itself refresh those later deposits.

## Proposed solution

On a later featured fill, refresh last-deposit facts through this fill
when the covering hit's scan stops before the fill. Persist inbound
Transfer rows, or scan from the prior horizon to this fill's block, then
rebuild `last_deposit_at`, `last_funder`, and `last_deposit_usdc` with
event time before `trade_ts`. Keep first-funding exactness and Dune
identity on their current paths. Do not treat a reused earlier hit as
this fill's last deposit. Do not rematerialize scratch or re-enrich
stored soak stamps from this registration.

## Unbiased rows

Later eligible fills after a first current-schema non-protocol hit:

| observation_id | wallet | trade_ts | stored last_deposit_at | later funding versions | note |
| --- | --- | --- | --- | ---: | --- |
| `7761fabd86d68b9aecf9169554ff22eb06bdce022c6bdb25403a3c032423ba90` | `0x60a92c86…5a71` | 2026-12-26 19:06:08Z | 2026-12-16 22:05:02Z | 0 | reused Dec 18 hit |
| `10045fc34b6b6a1c1d3a9169b6c5fe475f6cf4d2d0a2635c1bb6d5f4b5cb5215` | `0x9a3fa403…144a` | 2026-12-18 19:19:58Z | 2026-12-18 06:25:27Z | 2 | later rescan found a newer deposit |
| `bcf541e158fb2b6e83362e417a5604ad65c591d8c8907e29a2b7e133e937e7a1` | `0x60a92c86…5a71` | 2026-12-27 02:03:17Z | 2026-12-16 22:05:02Z | 0 | soak28 fill, freeze still `ok` |
| `6f286cfc14f44a5bc6f275b2ae53705bf4dd99892f6522028133a7101ff6e788` | `0x9a3fa403…144a` | 2026-12-16 00:32:09Z | 2026-12-12 00:39:22Z | 2 | later fill minutes after first hit |
| `e223cb93a7f335317de4917c7d875b6617a21ceafdaf146d17c09d310503e5e4` | `0x60a92c86…5a71` | 2026-12-26 17:42:37Z | 2026-12-16 22:05:02Z | 0 | reused Dec 18 hit |

The remaining later `0x60a9…` fill
`66f7a4b2300e10f5e0fffccac3f085834a21094c89f7cbf4d849a99cc70571f6` at
2026-12-26 22:17:20 UTC stores the same frozen last deposit.

## Registration follow-up — 2026-12-28

This note was written before G-069 landed. G-069 is now on `main`
`078e445` under `b.v28`. The finding is registered in the gap register
with the soak29 repair queue. Soak29 evidence and the current repair
order are in
[`soak29-enrichment-repair-queue-20261228.md`](./soak29-enrichment-repair-queue-20261228.md).
