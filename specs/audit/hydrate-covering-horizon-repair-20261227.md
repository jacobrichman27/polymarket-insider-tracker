# Hydrate covering-horizon repair — 2026-12-27

**Warehouse:** `featuring_audit_scratch`  
**As-of:** 2026-12-27 17:58–17:59 UTC stored-row census; landing verification 2026-12-27  
**Featured-code pin after this change:** `b.v28`  
**Stored scratch snapshots:** mixed `b.v1`–`b.v26`; soak28 finished snapshots are `b.v26`; `b.v27` / `b.v28` snapshots: 0  
**Featuring pin:** `b.v3` / $2,000  
**Latest soak:** soak28, `observed_at` 2026-12-27 01:46:54–03:46:54 UTC  
**Cohorts:** `featuring_reason=eligible` n=11,344; soak-window eligible n=543; current-featuring eligible `b.v3` n=2,916; `classifier_control` n=4,109  
**Sampling rule:** `ORDER BY md5(observation_id || observed_at::text || 'covering-horizon-repair-20261227')`, then first rows in the named strata  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owners:** G-069 / G-051 / A-013  
**Disposition:** producer and covering join repaired for this landing. Scratch not rematerialized. Stored soak28 stamps stay. G-069, G-051, and G-047–G-052 stay Open. This note is not human validation.

This note records the G-069 repair after the covering-horizon dive
[`hydrate-covering-horizon-20261227.md`](./hydrate-covering-horizon-20261227.md).
CodeGraph was unavailable; source search used `rg`. No post-repair
enrichment ran, so the warehouse cannot prove `b.v28` stamps. Stored
wallet dims were not rewritten.

## Repair

- Every completed hydrate attempt (`hit`, `partial`, `miss`, `failed`,
  and `ok` if that status is persisted) writes the walked fill's
  `trade_ts` onto `event_horizon_at`.
- Persist stamps that fill horizon even when a runner omits it.
- Stub `pending` and `skipped_budget` stay uncovered.
- `wallet_covers_trade` covers only when `event_horizon_at` is set and
  `<= trade_ts`. A missing last-trade clock is not cover-all.
  `last_trade_ts` is not coverage proof.
- Heavy hydrate upgrade still reads a stored truncated prior when that
  row no longer covers, so a later dim rewrite is not required for the
  upgrade path.
- `live_as_of` stays frozen.

The diagnosed bug and pre-repair census remain in the dive note.

## Stored-row census after the join change

Wallet dims n=10,908. Horizon is still set only on the 3,263 hits.
Partial 5,847, pending 1,762, failed 24, and miss 12 still store a null
horizon. Latest wallet `known_at` is 2026-12-27 03:46:36 UTC. Writes
after the dive: 0.

Simulated repaired covering join on those stored rows:

| Cohort | Covering `hit` | Covering none | Shadowed hits recovered |
| --- | ---: | ---: | ---: |
| Warehouse-wide eligible | 4,857 | 6,487 | 360 |
| Soak28 eligible | 310 | 233 | 30 |
| Current `b.v3` eligible | 1,675 | 1,241 | 142 |
| Classifier-control | 492 | 3,617 | 6 |

The pre-repair join covered 4,497 eligible hits and left 111 eligible
fills with no covering dim. After the join change, a stored
null-horizon `partial`, `pending`, `failed`, or `miss` no longer covers.
No covering hit is lost. Eligible covering hits with horizon after the
fill: 0. Eligible covering `last_trade_ts` after the fill: 0.

Of the 4,857 eligible covering hits, 1,922 have `event_horizon_at`
equal to the fill and 2,935 reuse an earlier hit whose horizon is
before the fill. 2,831 of those covering hits have no payload
`last_trade_ts`. 2,573 / 3,263 stored hits omit that clock.

Soak28 `b.v26` live snapshots still freeze hydrate as `not_attempted`
on 535 / 535 finished eligible rows. Fully-enriched soak stamps remain
the stored testing-only values, including 57 `partial` stamps against a
covering `hit` on the pre-repair join.

## Unbiased samples

Eligible first md5
`5caa5290acca07d10c5cdb03c11828434c523af094011d573db810fb27e13621`,
fill 2026-12-26 00:21:43 UTC, trade hydrate `partial`. The pre-repair
join covered a later truncated partial with a null horizon. The
repaired join covers an earlier hit whose horizon is 2026-12-26
00:21:19 UTC, 24 seconds before this fill. Stored `b.v26`
fully-enriched still follows the trade `partial` and leaves
`lifetime_trades` null.

Soak first md5
`a72261498c48583f9a8a4a23278b551d822bb0bdaf190e872345e52d4aa8537c`,
fill 2026-12-27 03:44:23 UTC, trade hydrate `partial`. The latest
wallet row is a truncated partial with a null horizon and
`last_trade_ts` equal to the fill. The repaired join covers none.
Stored live hydrate is `not_attempted`; stored fully-enriched is
`partial`.

Eligible first uncovered
`cca6139a9bd3a057dec6122cac57151ba9295a61ab2c5b71161772d7ff58d680`:
latest truncated partial, null horizon, `last_trade_ts` after the fill.
The repaired join covers none.

Eligible trade-stamp `hit` with no covering dim
`43650d53d5a36ce723cff17efb03b6804028d4100095d0d7826deaba3bdbbdc0`:
latest hit horizon is after the fill, so that later walk does not
cover. The pre-repair join covered a later stub `pending`.

Classifier-control first md5
`901a33f08d891f431a6a8fc43e6a8a75f112c48c4ec1c2cd73693fecf91c65cc`
is older `b.v2` tape: latest truncated partial, both clocks empty, no
repaired covering dim.

## Local verification

- Failing regression first: null horizon covered every fill; a truncated
  `last_trade_ts` counted as coverage; completed partial / miss / failed
  walks left the horizon null.
- After the repair, `tests/ingestor/test_hydrate_covering_horizon.py`
  covers null-horizon refusal, last-trade non-proof, horizon `<=` fill,
  completed-walk horizon writes, skipped-budget null horizon, persist
  stamping, stub pending non-coverage, and a later null-horizon partial
  that no longer hides a covering hit.
- `/Users/jacobrichman27/.local/share/mise/installs/aqua-astral-sh-uv/0.11.26/uv-aarch64-apple-darwin/uv run python scripts/verify.py --profile static`:
  passed.
- Same `uv` `scripts/verify.py --profile compatibility`: 5093 passed,
  20 skipped.
- Same `uv` `--env-file .env python scripts/verify.py --profile services`:
  passed.
- `quality.verify` on this dirty checkout fails the working-tree
  gitleaks scan on ignored local `.env` and `BackupPythonAnywhereFiles/`.
  A tracked-tree plus this branch's new files scan found 0 leaks.
  Post-cutover history scan found 0 leaks. Hosted Relentless CI runs
  on a clean checkout.

## Still open

- Scratch `trade_features` not rematerialized (G-059). Stored
  null-horizon dims stay until a later rewrite.
- Stored soak28 hydrate stamps stay. Owner decision 2026-12-27: those
  rows are testing-only.
- After landing, newly enriched fills write the fill horizon. Stored
  soak stamps are not proof of that write.
- G-051 / A-013 / G-069 stay Open.
- Funding covering still treats missing clocks as cover-all. G-070
  remains queued and was not started.
- G-047–G-052 stay Open.
- Owner-review canvas waits until this product update lands.
