Manual trading policy — 8 October 2026

AI, news, calendar sentiment and market positioning are optional research only.
Their NO TRADE, veto, disagreement, expiry or quota messages apply only to the
research assessment. They do not block, delay, correlate with, or change manual
entries, stops, targets, volume or risk regime. Live manual plans use the shared
support/resistance zones and ATR. Every order needs a fresh risk acknowledgement.
The existing reward-space, sizing, spread, margin, broker, account occupancy and
loss-streak safeguards remain. Account/demo settings are unchanged.
This policy supersedes ambiguous wording in historical notes below.

Current processing semantics: see CURRENT_UPDATE.md, review processing repair.
Queue version 10 / hierarchy version 4 separates slow public Critic preparation
from a fresh, fixed 60-second Context/Senior market review. One charged Context
validation correction is allowed with capacity/freshness checks. Older timing
and no-stage-retry statements below are historical and superseded.

Current account support: see README.txt. Distinct encrypted keys can
continue the same stage under the existing shared local budget. Configure distinct keys locally; account credentials are not project instructions.

Earlier 8 October capacity/critic repair: see README.txt. All critic
evidence is batched, slow exact batches can be resumed, and gateway-denied senior
routes advance with charged fallbacks. The dashboard shows account/local limits.
The following earlier notes are retained as implementation history.

8 October repair: provider schemas omit unsupported uniqueItems; local duplicate
validation remains. Critic/context reasoning budgets are 1,024/2,048 tokens, with
critic output space scaled to evidence. Schema version 2 invalidates old reviews.
See CURRENT_UPDATE.md and build-output (historical evidence removed; regenerate verification).

# AutoGuard AI hierarchy — 7 October 2026

Public ingestion/dedup/clustering → bulk headline cards → bounded critic → compressed market context → senior → deterministic final display gate → human. No role submits orders. EA protection logic is unchanged.

Bulk retains the existing background queue, urgent and selected-instrument priority, batching and exact-content cache reuse. Event cards now contain event type and expected horizon. Card schema 2 migrates old cards explicitly to unknown classifications with legacy provenance; existing interpretations and retained raw records survive. Exact-content reuse labels novelty as a heuristic, never verified semantic novelty.

Analyze now queues a single review per symbol. Ordinary assessment GETs read/revalidate caches without spending API attempts. The archive lock covers all three review requests and prevents another process from spending the reservation. Critic selects at most 100 day clusters, prioritizing contested/uncertain clusters then weight and stable IDs. It receives supplied public title/summary excerpts, record IDs, publication times, publisher identity and bulk interpretations. Coverage includes excluded IDs/counts and weight; any omitted directional cluster, missing source record, contested/insufficient finding or unresolved contradiction blocks final directional advice. Publisher count is not proof of independent support.

Context receives short/day/week pressure, validated critic findings, the latest eight completed H1/H4 bars per frame, trend/ATR/momentum, reaction, spread and calendar/check status. It receives no archive or private account/trade fields. IDs, enums, bounds and unsupplied numeric observations are checked locally. Its reliability, novelty, regime and priced-in judgments remain subjective. Senior receives a compact digest, specialist outputs, deterministic day direction and gated decision, and actual descriptive calibration counts/definitions. Similar-case accuracy is explicitly unavailable. Reasons, counterarguments, uncertainties, invalidation and expected horizon are validated locally.

Validation and final advice are separate. A valid opposite senior verdict is retained as CRITICAL disagreement; final advice is NO_TRADE. Senior NO_TRADE vetoes. Neutral deterministic direction, mismatch with its gated decision, non-24h senior horizon, missing/failed/stale stages, incomplete/contested coverage and every existing news, source, calendar, quote/candle, H1/H4, reaction, spread and shock check block final BUY/SELL. The API keeps deterministic day/week NO TRADE boundaries and exposes canonical final_advice and senior_review.decision fields separately. Weekly and shorter views are supporting/exploratory, not new actionable signals.

Short pressure uses the existing dated clusters in trailing [now-window, now) windows. Tau is window/2 and weight decays as exp(-age/tau): 450s/1800s/7200s for 15m/1h/4h. Empty windows are unavailable with neutral scores and dated/undated coverage. Existing 24h/7d formulas, consumers and calibration horizons stay intact. Short scores are uncalibrated.

The persisted cap stays 50 explicit HTTP attempts per UTC day: total-count headline ceilings 31 normal and 41 urgent, preserving nine attempts for hierarchy. Every explicit network attempt is durably charged before sending, including failures, explicit model fallbacks and key failovers. Critic pages, fallbacks and a bounded context correction may require more than three attempts; reservations cover every remaining stage. Cache hits cost zero. Requests obey the four-second interval and shared failure cooldown. Cancellation and failures release the lock. No limits, billing or key settings changed.

Current role routes (26 October 2026): bulk Dots then Nemotron with reasoning off; critic Nemotron then Dots with 1,024 reasoning tokens; context Nemotron then Dots with 2,048; senior Dots then Nemotron with 2,048. All are explicit :free routes. Ling was removed after its live catalog reported paid pricing. Every role uses strict JSON schema plus local validation. Provider routing prefers low latency while retaining zero prompt/completion/request price caps and supported-parameter requirements. Resolved model, fallback and reported reasoning usage are stored. Model reuse is not independent analyst consensus or a trading-accuracy ranking.

Capabilities and zero pricing were inspected on 26 October 2026 in the official [OpenRouter catalog](https://openrouter.ai/api/v1/models). Two synthetic structured-output probes, bulk and senior, succeeded across the two configured keys at zero reported cost, in 1.01 and 1.53 seconds respectively. These small probes are not a complete market review or a throughput guarantee. See build-output/ai-update-live.json. Prices and capabilities can change; zero-price routing fails closed.

Usable keys rotate across requests and the rotation survives restart. Capacity probes run concurrently (up to four workers), report free request usage and per-key credit cap metadata, and preserve an observed daily zero through failed refreshes. Authentication failures are excluded from routing while awaiting recheck. Exhausted/blocked keys are skipped; temporary 429 throttles retain the shared cooldown instead of triggering a burst on another key. Missing/stale metadata is explicitly unverified. Quota estimates are never added across keys because the endpoint does not establish independent quota ownership. OpenRouter states that additional keys do not multiply global limits: [provider limits](https://openrouter.ai/docs/api_reference/limits). Credit-cap availability never permits paid routes. Existing daily reserves and UTC reset remain.

Stage persistence includes schema/prompt versions, input hashes, selected IDs/coverage, output/status, timestamps, actual model, usage and generation. The initial maximum 60s lifetime is never extended after slow responses. State is rebuilt before/after each stage; full day evidence/provenance, source-health states, completed bars, checks, reaction and window membership invalidate changes. Harmless quote/spread noise within unchanged checks and continuous pressure decay are tolerated. Context retains its exact input hash for audit. Source freshness or coverage changes can make a review expire early; slow free providers may consume attempts without producing current advice.

Dashboard shows bulk coverage/model/budget, specialist progress/errors/model/fallback/reasoning availability, critic truncation/weight, deterministic/senior directions, final advice, CRITICAL disagreement, stable blocker codes, conviction/counterarguments/uncertainties/invalidation/horizon and expiry. External/model text is escaped; desktop/mobile states have browser checks and screenshots.

Delivery runs build.ps1 to staging and deliver.ps1 verifies every embedded tracker entry and EA hash, closes only the configured MT5 gracefully and necessary launcher processes, replaces root AutoGuard.exe, synchronizes AutoGuard.zip, verifies archive hashes and explicitly removes recognized obsolete launcher copies. Test/runtime executables are preserved. Validation comes from a recorded source-hashed report, or is explicitly unverified; no hardcoded test/live-cost claims. The running tracker is preserved and keeps its previously loaded backend. Open root AutoGuard.exe and use its tray menu → Restart tracker when ready to activate this backend. Browser refresh alone is insufficient.

Material limitations: free provider availability, slow responses, the shared daily cap and backlog; no guaranteed record throughput, forecasting accuracy or profitability; critic bound blocks omitted directional evidence; undocumented public feed/calendar availability remains subject to existing health gates. No archive trimming was performed for capacity claims. Backlog on the old running backend is not a validation of this new pipeline.

Backlog observation: the existing queue-version-6 backend reported 1,551 retained/reviewed records, zero pending headlines and 21/50 attempts used at 09:41 on 7 October 2026 (Asia/Shanghai). This is a snapshot of the old backend, not live validation of the new hierarchy or a capacity promise. Counters may change with collection.

