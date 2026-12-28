# Gamma volume-crawl offset cap — 2026-12-28

**Warehouse:** `featuring_audit_scratch` was used only to confirm soak30
collection context. This finding is from soak30 logs and live public Gamma
probes.  
**As-of:** 2026-12-28 17:11–17:18 UTC  
**Soak:** soak30, 2026-12-28 07:01:40–09:01:40 UTC  
**Log:** `/tmp/soak30_tracker.log`  
**Owner:** G-080  
**Disposition:** register the monitor `/markets` list-crawl offset cap.
Move the crawl to Gamma keyset pagination. Do not treat this as the cause
of unfeatured chip-export fills (G-079). Do not rematerialize scratch or
close G-047–G-052. This note is not human validation.

## Four checks

**Contract.** Monitor size-anomaly uses a Gamma `/markets` crawl of active
markets sorted by `volume24hr`. The client asks for 50 pages of 100.
Archive knowability uses a separate `GET /markets?condition_ids=` lookup.

**Census.** Soak30 logged 140 / 139 / 139 list-crawl failures on attempts
1/3, 2/3, and 3/3. All 28 completed crawls stored 2,069–2,094 markets and
logged `truncated`. The client comments still assume an offset cap near
10,000 and a 5,000-market walk. Live Gamma on 2026-12-28: offset 2,000
returns HTTP 200; offset 2,099 and 2,100 return HTTP 422 `offset too
large, use /markets/keyset for deeper pagination`. Archive
`condition_ids` lookup for the chip-export market returned HTTP 200. A
log recensus at 17:18 UTC confirmed the same 140 / 139 / 139 failures and
28 truncated crawls.

**Unbiased sample.** The 422s are crawl-page failures, not warehouse rows.
The chip-export market is the contrast case: per-condition Gamma succeeded
while the list crawl truncated.

**Disposition.** Register G-080. Repair the monitor crawl to keyset
pagination and stop retrying offsets past the provider cap. Keep archive
per-condition lookup on its current path. This does not close G-079.

## What this is not

G-079 owns frozen `unknown` markets. G-080 owns truncated monitor 24h
volume. The two findings share a soak, not a producer.
