# Unknown-market reclassify freeze — 2026-12-28

**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-28 17:11–17:18 UTC  
**Soak:** soak30, `observed_at` 2026-12-28 07:01:40–09:01:40 UTC  
**Featuring pin:** `b.v3` / $2,000  
**Featured-code pin on the soak checkout:** local uncommitted `b.v30` repair tree  
**Featured-code pin on this registration branch:** `origin/main` `05919e5` / `b.v29`  
**Knowability policy:** `knowability.v5`  
**Cohort:** latest `knowability.v5` `markets` rows, plus soak30 fills and the chip-export veto market  
**Sampling rule:** `md5(id || 'soak30-gamma-knowability-20261228')` inside named strata  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owner:** G-079  
**Disposition:** register the unknown-market reuse freeze. Reclassify a current `unknown` market only when a later lookup now has a source the first pass lacked. Do not rematerialize scratch, re-enrich stored soak stamps, start Dune, 008, or research. Do not close G-047–G-052, G-048, G-068, or G-079. This note is not human validation.

The soak ran on the local repair checkout. Market warm reuse is the same
contract on `origin/main`: a current-policy `markets` row is kept and never
classified again. CodeGraph was unavailable; source search used `rg`.
G-077 and G-078 already own closed-position profit honesty and the monitor
funding store. This registration uses G-079.

## Four checks

**Contract.** `Data.md` says assign a regime on first sight or when Gamma
text or series changes, and that an LLM or cache miss is not irreversible.
Trade-time joins use `known_at <= trade_ts`. Combo warm leaves regime
`unknown` (G-068). Missing `series_slug` stays `category_key_missing`
(G-058). The producer writes the first classification, then
`warm_market_metadata` returns on reuse without refetching Gamma, rereading
the series or question cache, or calling the model. That makes the first
`unknown` write permanent. G-048 backfill never starts because the regime
never upgrades.

**Census.** Latest `knowability.v5` unknown markets: 3,916 combo, 436 full
ordinary ids, 158 truncated ordinary ids. 4,510 markets first landed
`unknown`; 0 later received a classified version. Of 141 ordinary unknown
markets that have a series, 105 already have a classified series cache
(73 `private_edge_possible`, 32 `no_private_edge`). Every one of those 105
caches was written after the unknown market row, all from a model
classification. Median cache lag is about 234 hours. 246 of 594 ordinary
unknown markets already store model confidence, so the model was asked and
returned `unknown`. The 2026-12-25 soak that warmed the chip-export market
made 0 Decisions calls; all 197 ordinary unknowns from that day have null
confidence. Real token-bearing model calls resumed 2026-12-26 08:18 UTC.
Seventeen still-unknown ordinary markets hold 57 fills of $2,000 or more;
none were featured. The chip-export veto market has 9 such fills, max
$6,587.17, including a soak30 $2,519.45 sell at 07:39:11 UTC. Soak30
stored 454 fills on that market. Live and stored Gamma both omit series
for that market. Recensus at 17:18 UTC confirmed the same census counts.
The sibling title “Will Trump sign the chip export bill from December 25
to 28?” also stayed `unknown` after a 2026-12-25 23:13 UTC warm.

**Unbiased sample.** Hash salt `soak30-gamma-knowability-20261228`.

| Stratum | Row | Join |
| --- | --- | --- |
| Soak30 unknown ordinary, traded | Lecornu 2027 French president | Warmed 2026-12-04, series missing, still unknown |
| Soak30 unknown ordinary, traded | China CPI ≥ 1.1% annual | Series `inflation-china-annual` present; market unknown since 2026-12-25; series cache private-edge 2026-12-26 |
| Soak30 unknown ordinary, traded | Chile central bank no change | Market unknown 2026-12-04; series cache private-edge 2026-12-13 |
| Soak30 new unknown warm | Rockets vs. Warriors | Truncated 64-char id, `v2_tokens`, series missing, still unknown |
| Chip-veto soak30 fill | `23568829fdc2` BUY $1.00 | `regime_unknown`, price 0.04 |
| Chip-veto soak30 fill | `38f393569991` BUY $24.00 | `regime_unknown`, price 0.96 |
| Dec 25 unknown family | Vox leave Spanish government by 2027 | Gamma warm 2026-12-25 23:10, series missing, still unknown |
| Series cache already classified | 5-year Treasury 5.05% before 2027 | Market unknown 2026-12-04; series cache private-edge 2026-12-17 |

Chip-export siblings: “Will Trump sign the chip export bill on or before
December 24?” classified `private_edge_possible` / `model` on 2026-12-26
09:00 UTC. The veto market has no series, no question-cache row, and null
confidence. A later cache cannot name a regime for that title. Only a new
model call could. This note does not claim that call would succeed.

**Disposition.** Register G-079. Reclassify a current ordinary `unknown`
market when it is seen again and either its series or question cache is now
classified, Gamma text or series changed, or the first pass never got a
model answer and the model is available. If that lookup still returns
`unknown`, leave it. Append a new `markets` version. Do not rewrite as-of
joins for earlier fills. After a real upgrade to `private_edge_possible`,
G-048 backfill can feature later hot-window large fills. Do not reclassify
combo markets. Do not invent a series from the event slug. Do not blindly
retry a market whose first pass already stored a model `unknown`. Keep
G-048, G-068, and A-012 separate. This registration does not rematerialize
scratch.

## What this is not

- Missing chip-export `series_slug` is honest Gamma absence, not a parser miss.
- Combo as-of lag stays G-068.
- Insert-time unknown with a market a few seconds later stays G-048 / A-012.
- Stale `featuring_reason` after a successful upgrade stays A-012. The
  chip-export market never upgraded.
- Soak30 Gamma `/markets` 422s are the monitor volume crawl (G-080), not
  this featuring miss. Archive `condition_ids` lookup still returns the
  chip-export market.
