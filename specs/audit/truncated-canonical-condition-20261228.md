# Truncated ordinary ids never use the stored full condition — 2026-12-28

**Warehouse:** `featuring_audit_scratch` (`current_database()` confirmed)  
**As-of:** 2026-12-28 17:36–17:38 UTC  
**Soak:** soak30, `observed_at` 2026-12-28 07:01:40–09:01:40 UTC  
**Featuring pin:** `b.v3` / $2,000  
**Featured-code pin on the soak checkout:** local uncommitted `b.v30` repair tree  
**Featured-code pin on this registration branch:** `origin/main` `05919e5` / `b.v29`  
**Knowability policy:** `knowability.v5`  
**Cohort:** latest `knowability.v5` ordinary markets whose stored `condition_id` is 64 characters and is not a combo id, plus tape fills on those ids  
**Sampling rule:** `md5(id || 'truncated-canonical-register-20261228')` inside named strata  
**Live warehouse:** `polymarket_tracker` was not inspected  
**Owner:** G-081  
**Disposition:** register the truncated ordinary-id warm miss. Keep the stored tape id. After `/v2/tokens` warm, look up the stored canonical full condition before classification so series cache can apply. Do not copy a series `private_edge_possible` regime onto a title-rule `no_private_edge` total, exact-score, or in-event title. Do not rematerialize scratch, re-enrich stored soak stamps, start Dune, 008, or research. Do not close G-047–G-052 or G-068. This note is not human validation.

The soak ran on the local repair checkout. Truncated ordinary warm is the
same contract on `origin/main`: a 64-character non-combo id is warmed from
`/v2/tokens`, the tape id is kept, `series_slug` is stored as missing, and
the producer never looks up `canonical_condition_id`. CodeGraph was
unavailable; source search used `rg`. G-077 owns closed-position profit
honesty, G-078 owns the monitor funding store, G-079 owns frozen ordinary
`unknown` reuse, and G-080 owns the monitor Gamma volume-crawl offset cap.
This registration uses G-081.

## Four checks

**Contract.** `Data.md` classifies at market grain and joins the markets
version with `known_at <= trade_ts`. Featuring joins `trade.condition_id`.
Combo ids stay on the combo warm path (G-068). Ordinary truncated ids are a
different family: `is_truncated_ordinary_condition_id` is true for a
64-character id that is not `0x03…`. `_warm_truncated_payload` fetches
`/v2/tokens`, `truncated_token_payload` stores `canonical_condition_id` in
raw JSON, and the warm writes `source_version=v2_tokens` with
`series_slug=None`. Tests require the stored tape id to stay truncated.
Nothing in that path reads the full-id `markets` row or its series.

**Census.** Latest truncated ordinary markets: 2,983. 2,982 are
`v2_tokens` with missing series and a stored full canonical id. One
64-character ordinary id, `Bitcoin above 49,800 on December 26, 3PM ET?`,
warmed from Gamma with series `bitcoin-multi-strikes-hourly`. Latest
truncated regimes: 1,588 `title_rule` `no_private_edge`, 858 model
`private_edge_possible`, 306 question `private_edge_possible`, 158
`unknown`, 72 question `no_private_edge`, 1 series `no_private_edge`.
2,014 truncated ids have a warmed canonical twin, and every warmed twin is
classified. 969 twins are unwarmed. Of 158 still-unknown truncated
markets, 125 have a classified twin: 120 series `private_edge_possible`
and 5 series `no_private_edge`. 977 truncated markets are
`no_private_edge` while the twin is `private_edge_possible`. Those 977
are title-level exceptions, mostly O/U totals and exact-score or
in-event titles, not a license to copy the series regime onto the
truncated row. 2,980 / 2,982 stored canonical ids are 66 characters and
the tape id plus two trailing hex chars. Two stored canonical ids are
not a prefix of the tape id: `US strike on Cuba by December 31?` and
`Will China invade Taiwan by end of 2026?`. Both truncated rows are
already `private_edge_possible` from the question cache, both twins are
classified, and neither truncated id has a tape fill. Repair must look
up the stored canonical id rather than padding the tape id. Tape fills
on truncated ordinary ids: 19 fills on 6 markets, max $958.80, 0 fills
of $2,000 or more. Soak30 stored 0 truncated ordinary fills. The five
`v2_tokens` filled markets are still `unknown`; each has a classified
twin `no_private_edge` from series. The Gamma exception has 8 fills,
max $9.35. Those fills store trade-row `unknown` because the first
truncated `markets` version landed at 18:11:33, after `trade_ts`. A
later 66-character twin for that same question is also series
`no_private_edge`.

**Unbiased sample.** Hash salt `truncated-canonical-register-20261228`.

| Stratum | Row | Join |
| --- | --- | --- |
| Unknown truncated, classified private twin | `0x01471aae5379796e82e11f351b5bd8c2de0000000000000000000000000000` Commanders vs. Vikings | Truncated id `unknown` confidence 0.450, series missing; twin `0x01471aae5379796e82e11f351b5bd8c2de000000000000000000000000000000` `nfl-2026` series `private_edge_possible` |
| Unknown truncated, classified private twin | `0x01c57a2395195f260441576fbaaec86e080000000000000000000000000000` Jazz vs. Kings | Truncated id `unknown` confidence 0.610; twin `nba-2026` series `private_edge_possible` |
| Unknown truncated, classified private twin | `0x0151a83cf67d717a7287ada76ccbbbef170000000000000000000000000000` 76ers vs. Suns | Truncated id `unknown` confidence 0.790; twin `nba-2026` series `private_edge_possible` |
| Unknown truncated, classified private twin | `0x02b2747551b29b59330db07b548b3321910003000000000000000000000002` Will Abo Qir Semad SC win on 2026-12-28? | Truncated id `unknown` confidence 0.400; twin `egypt-1` series `private_edge_possible` |
| Title-rule total, twin private | `0x019abe55a37749fa7e3898f3c517073af10000000000000000000000000000` Thunder Team Total: O/U 100.5 | Truncated `title_rule` `no_private_edge`; twin `nba-2026` series `private_edge_possible` |
| Title-rule total, twin private | `0x01ae422de9f470462af88920d91dbbfc670000000000000000000000000000` George Pickens: Receptions O/U 5.5 | Same split on `nfl-2026` |
| Title-rule total, twin private | `0x01532404139fcd5995d5ee65ce3eda75510000000000000000000000000000` Jaguars 1H Team Total: O/U 6.5 | Truncated `title_rule` `no_private_edge`; twin `nfl-2026` series `private_edge_possible` |
| Title-rule exact score, twin private | `0x02d657d9bb61a68744410f2878996551dd0025000000000000000000000004` Exact Score: Crystal Palace FC 1 - 1 Arsenal FC? | Truncated `title_rule` `no_private_edge`; twin `premier-league-2025` series `private_edge_possible` |
| Unknown truncated, twin unwarmed | `0x01adb5fa2e293212c9754d0ded35b4d3f10000000000000000000000000000` W35 Pune: Rhea Arora vs Saily Prashantkumar Thakkar | Confidence 0.960; canonical full id stored; full-id market absent |
| Unknown truncated, twin unwarmed | `0x013d4447c11a4170d0d321185775a117060000000000000000000000000000` Seahawks vs. Panthers | Confidence 0.820; canonical full id stored; full-id market absent |
| Unknown truncated, twin unwarmed | `0x01bd4e6746ff5892b5b994f695223bf0200000000000000000000000000000` Houston vs. Oregon | Confidence 0.890; canonical full id stored; full-id market absent |
| Census exception, not a hash sample | `0x01a17b7e32f2953ab05efed82315fee6d40000000000000000000000000000` Will China invade Taiwan by end of 2026? | Truncated question-cache `private_edge_possible`, series missing; stored canonical `0xd9fb1184af0064e5e34b129f5b79afa5a17b7e32f2953ab05efed82315fee6d4` series `china-invade-taiwan` |
| Truncated fill | `fbf8d8b29c4c91000cd135925a6538466bf3ac6fd391008e0d59125f5fe06434` $958.80 BUY 0.940 | `Will Bitcoin dip to $41,000 on December 18?` tape `0x014e73541f081a689012f05e6c638ff72f0000000000000000000000000000` trade-row `unknown`; latest truncated market `unknown`; twin `bitcoin-hit-price-daily` series `no_private_edge`; featuring `regime_unknown` |
| Truncated fill | `38167c9b17408ffdc725a5b86995c906b42b13091bd18b262046f5c577848d96` $1.20 BUY 0.060 | Same truncated market and twin as the $958.80 fill; trade-row `unknown`; featuring `regime_unknown` |
| Truncated fill | `e45ac79adfc4c514ea532f9cc357d30f70fd1287b74669f168f2c6995d383078` $220.77 | `Bitcoin above 47,000 on December 14, 8PM ET?` tape `0x011f8e0d836611ab98a02d4ccf5d45d2ed0000000000000000000000000000` trade-row `unknown`; twin series `no_private_edge`; featuring `regime_unknown` |
| Truncated fill | `c51d8a4bdd30f34d777ca829e321ae18dc4db2cdfbe5fa3e24de4f363df6e077` $1.12 | `Bitcoin above 46,000 on December 14, 8PM ET?` tape `0x019bc3f6f6eb43e9fc9b515a8a6fc80db30000000000000000000000000000` trade-row `unknown`; twin series `no_private_edge`; featuring `regime_unknown` |
| Truncated fill | `19c549f2ed0bdb27731c9bb31c2a062d0fcc9f23d905723f9316d15e8056e272` $0.16 | `Bitcoin above 49,800 on December 26, 3PM ET?` tape `0x01641161c80efb42946c45dc96abbb9b790000000000000000000000000000` trade-row `unknown`; later truncated market series `no_private_edge`; featuring `regime_unknown` |
| Truncated fill | `5e3ff56807b69721c0578e18784c5f5eeab6123d2bc9161d4decd08dd8b18c6b` $60.00 | Same truncated Bitcoin-dip market as the $958.80 fill; trade-row `unknown`; featuring `regime_unknown` |

**Disposition.** Register G-081. Keep the stored truncated tape id. After
token warm, look up the stored canonical full condition. Use that stored
id even when it is not a zero-padded prefix of the tape id. If that full
market has a series, use that series in the ordinary lookup order. Keep
title-rule `no_private_edge` for totals, exact scores, and in-event
titles. Append a new truncated-id `markets` version when the regime
changes. Do not rewrite earlier as-of joins. Do not rewrite tape ids to
the full condition. After a real upgrade to `private_edge_possible`,
G-048 backfill can feature later hot-window large fills. Current
truncated tape has no such fills. Keep combo ids on G-068. Frozen
ordinary `unknown` reuse on a full id is G-079, not this first-warm miss.
This registration does not rematerialize scratch.

## What this is not

- Combo as-of lag and combo `unknown` stay G-068.
- A later classified series cache that a full-id market never rereads is
  the G-079 reuse freeze, not this first-warm miss.
- Title-rule `no_private_edge` on an O/U or exact-score title can honestly
  disagree with a series-level `private_edge_possible` twin.
- Missing Gamma `series_slug` on a full ordinary id stays
  `category_key_missing`.
- Trade-row `unknown` after a later market version stays a research-join
  hazard. Join as-of markets.
- A stored canonical id that is not a zero-padded prefix of the tape id
  is still this lookup miss. Use the stored full condition.
