Manual trading policy — 8 October 2026

AI, news, calendar sentiment and market positioning are optional research only.
Their NO TRADE, veto, disagreement, expiry or quota messages apply only to the
research assessment. They do not block, delay, correlate with, or change manual
entries, stops, targets, volume or risk regime. Live manual plans use the shared
support/resistance zones and ATR. Every order needs a fresh risk acknowledgement.
The existing reward-space, sizing, spread, margin, broker, account occupancy and
loss-streak safeguards remain. Account/demo settings are unchanged.
This policy supersedes ambiguous wording in historical notes below.

# Market news and instrument assessments

## Current four-role review (7 October 2026)

See [AI_HIERARCHY.md](AI_HIERARCHY.md) for the current implementation. The bulk worker stays in the background; Analyze now queues critic, context and senior requests over public data. Separate final advice applies all deterministic checks. Opposite senior recommendations are retained as CRITICAL disagreement / NO TRADE. Polling spends no requests. Headline ceilings are 31 normal/41 urgent of 50 total UTC daily attempts, with nine reserved hierarchy attempts. All attempts, including failures, count. Cached current reviews cost zero.

15m/1h/4h pressure uses a decay time constant of half each trailing window, with explicit empty/undated coverage. Day/week behavior and descriptive calibration remain intact. Short windows and non-24h senior horizons are exploratory. Advice expires at the original assessment's maximum 60s lifetime; slow providers cannot extend it. Actual models, reuse/fallback, stage progress, coverage, blockers and reasoning reporting are shown. Zero-price routing and strict local validation remain mandatory. No model is claimed to be the best for trading, and no billing/key setting was changed for this update.

Open the current root AutoGuard.exe and restart the tracker through its tray menu when ready. Delivery preserves the old running backend until that restart. Current test/delivery evidence is in CURRENT_UPDATE.md and build-output (historical evidence removed; regenerate verification). Older sections below describe unchanged ingestion and deterministic analysis unless superseded here.

## Background OpenRouter AI analysis

The AI worker uses `dots-studio/dots-3-note-preview:free`, with
`nvidia/nemotron-3-super-120b-a12b:free` as a fallback. Both support structured outputs.
Requests require a strict per-record JSON schema with short record aliases, mandatory
record keys and evidence constrained to exact supplied excerpts. Reasoning is disabled
and output budgets scale with the batch size. Schema limits bound summary, uncertainty and effect lengths; local validation still checks every field.
Only free models are allowed; prompt, completion and request prices are capped at zero.
The responding model is recorded in the audit. Only the public news field allowlist is sent;
account balances, positions, trades, broker details and credentials are excluded from the prompt.

Create an OpenRouter key at https://openrouter.ai/settings/keys. To store it securely on Windows,
run `python src/tracker/openrouter_key.py` from the project directory and paste the key into its
hidden prompt. It is encrypted with Windows DPAPI for the current user and saved outside the
project at `%APPDATA%\AutoGuard\openrouter-key.dpapi`. It is never embedded in the launcher or ZIP.
Alternatively set `OPENROUTER_API_KEY` in the tracker's environment. Restart the tracker to load
this update. The AI worker reads the encrypted key dynamically, so key setup itself requires no
additional restart once the new backend is active.

All raw retained records enter the AI queue, including calendar rows and duplicate publisher
reports. Exact title/summary and public context from the same publisher and event time share
one review, even across different URLs/IDs. Each destination quote is validated again, and
every original record retains its own fingerprint and generation provenance. Changed text,
publisher, publication time or calendar values require another review. Approximate matches
never share AI results. The visible headline limit does not limit processing. Every response must include
exactly one result per submitted ID, bounded finite scores, valid asset effects and an exact quote
from its supplied title or summary. Truncated responses and batches with missing, duplicate or unknown IDs are rejected.
Each row is then validated independently: valid rows are saved even when another row has
bad evidence or scores. Rejected rows stay pending and retry after 60–600 seconds;
failed rows never count as processed. Records with changed content are requeued. Output-length
failures or partially invalid batches halve the next batch, with an eight-record floor.
Clean batches gradually grow back toward 64; the size persists across restarts. Other transport
failures preserve batch size. Provider overloads retry
after 15–120 seconds; rate limits honor Retry-After. Successful batches save immediately and
continue with the next batch, including newly collected records. A successful retry clears its
previous diagnostic. Whitespace keepalives cannot leave a worker waiting indefinitely;
response chunks enforce a three-minute deadline with a 45-second socket timeout. The older shrinking-queue cooldown is retired on upgrade.

The dashboard keeps request, token and retry diagnostics out of the market news view.
Validated AI summaries appear in the compact headline cards; collector summaries remain
available while analysis is pending. Calendar, source health and analysis details expand on demand.
Instrument and headline lists scroll within bounded panels. AI scores are model judgments,
not calibrated accuracy or profit probabilities. Exact quotes establish grounding in supplied
text, not independent factual truth.
The full `/api/news/ai` audit lists every retained record, its pending/validated state and results.
`data/research/news/ai-analysis.json` stores fingerprints, generation IDs and a recent batch audit.

The free tier is finite: AutoGuard caps attempts at 50 per UTC day, up to 64 records per request,
and reserves ten additional attempts for urgent news plus the last nine for manual hierarchy review. Fresh (within 24 hours) CPI/PCE, payroll,
rate-decision and abrupt geopolitical/supply headlines precede routine headlines. High-impact
calendar rows within one hour before/after release also have urgent priority. Other calendars
follow headlines. Failed rows rotate within their priority tier. At 35 attempts, background work
waits for the next UTC day; urgent arrivals can still use the reserve. No record is marked reviewed
because it was deferred, and an incomplete archive still blocks BUY/SELL. This deliberately
favours available capacity during major releases over completing old background records.
Additional keys do not expand OpenRouter rate limits (https://github.com/OpenRouterTeam/docs/blob/main/api_reference/limits.mdx).
The worker runs
with at least four seconds between request starts. A Windows archive lock shares the budget and cache
across workers. Mandatory short record keys prevent long-ID transcription errors; constrained evidence prevents invented quotes.
Low reasoning and concise output leave space for complete JSON batches.
Both failed and successful calls consume this local
budget. A large archive may require several days; incoming volume or provider outages can leave
records pending. Coverage remains available through the audit endpoint and processing cannot guarantee completion
before 35-day retention expires. Unavailable news was never gathered and cannot be analyzed.
Only headline/summary text and supplied calendar values are analyzed, not full linked articles.

AI summaries appear in the headline feed alongside the existing instrument verdicts. The existing event,
publisher corroboration, price-confirmation and calibration code remains active. Every
record cited in a decision must have current validated AI analysis; pending or unavailable
AI evidence blocks BUY/SELL and displays NO TRADE with a reason. Newest records are
processed before older backlog. Validated AI output does not establish factual truth or profitability. This update
does not convert AI output into orders or replace market-confirmed instrument decisions.

Run the current root `AutoGuard.exe`, open **Market news**, and connect MT5.
Click **Refresh broker list**, search or filter contracts, then click a symbol.
The list comes from the connected broker's MT5 symbol catalog, including suffixes,
descriptions, contract categories and base/profit currencies. Availability in the
catalog does not guarantee that a contract is currently open for trading.

The day and week cards show a **BUY**, **SELL**, or **NO TRADE** verdict, their evidence strength,
news pressure, publisher diversity, disagreements and linked explanations.
These are news-driven directional perceptions, not orders, entry prices,
probabilities of profit, or calibrated price forecasts. Trading remains manual.

## Collection and storage

Nine public publisher feed endpoints cover FXStreet, CNBC Markets/Economy/Investing,
BBC Business, Federal Reserve monetary policy, ECB, EIA energy and OilPrice.
All usable entries supplied by those RSS/Atom feeds are collected concurrently
every 30 seconds while the tracker runs, including when the news tab is closed.
Forex Factory's official current-week JSON calendar export is collected every 15 minutes, including after failures.
It supplies scheduled times with timezone offsets, currencies, expected impact, forecasts and previous values.
It does not supply confirmed actual results; scheduled entries never count as bullish/bearish evidence.
A separate calendar panel shows upcoming events and the last 12 hours. Its times use your local timezone.
Forex Factory news is linked from the panel; its news stories are not scraped.
TradingView's public economic calendar is also collected every 15 minutes and supplies
actual, forecast and previous values where available. TradingView calendar events appear
in the calendar panel; this integration does not collect TradingView news articles.
Source health shows a separate TradingView status and event count, including failures.

Calendar duplicates are merged by country, currency, exact release time and normalized
event name, including known provider aliases and word-order differences. Core/headline,
monthly/yearly, preliminary/final and different countries remain distinct. A merged row
names both providers and expands to their original titles and numeric values. TradingView
values are preferred without mixing numbers from providers with different units; the
highest reported impact is kept for release-risk checks. All original rows remain archived.
The headline feed also groups matching reports within six hours, including differently
worded drivers with matching extracted events, release qualifiers and numeric prints.
Both publisher names are shown. Ambiguous matches remain separate: heuristic grouping
cannot guarantee recognition of every paraphrase. Analysis retains original reports for
publisher corroboration and uses merged calendar events to avoid repeated release warnings.

Headlines, publisher summaries, source links, publication times and first/last
observation times are saved. Full publisher articles are not downloaded.
The dashboard displays up to 300 of the most recent 500 returned entries;
assessments use the retained archive rather than just the visible headlines.

Feeds can delay, cap, omit or repeat stories. This does not retrieve every
available market story or provide exchange-grade real-time coverage. Expand
**Source health, coverage & archive** to see individual successes, failures,
latest publication times and archive counts. Failed feeds keep previously
collected stories, but stale evidence cannot independently support a trade bias.
HTTP requests remain responsive while network collection runs separately.

The bundled tracker stores daily `news-YYYY-MM-DD.json` files under
`%APPDATA%\AutoGuard\tracker\data\research\news\`.
A custom tracker folder uses its own `data\research\news\` directory.
Automatic deletion covers generated daily news files and matching expired AI cache entries. AI request budgets and calibration outcomes are preserved.
The cutoff is exactly 35 rolling days, covering the longest existing news baseline.
Cleanup runs at startup and hourly; settings, broker/trade history,
research datasets and other files are preserved. Records older than the cutoff
are excluded at cleanup; partial daily files are trimmed at the next checkpoint.
Archives survive restarts. Collection and cleanup require the tracker to run.
Historical coverage builds from the entries publishers supply when collection
starts; the app does not manufacture an earlier archive.

## How the interpretation works (v2: events, transmission, clusters, calibration)

**1. News becomes data.** Each article is converted once into structured events: what happened
(central-bank tone, release versus consensus, energy supply or inventories, risk-on/risk-off,
geopolitics, safe-haven demand, US yields, or a reported price move), whether it is a **cause**
(driver) or merely **reports a move already made** (price echo), and its signed effect on abstract
assets (currencies, gold, oil, equities). Standard cross-asset spillovers are included only where the
channel is textbook: USD policy and data to gold; USD policy and inflation to equities; risk events to
AUD, NZD, JPY, CHF, gold and equities; oil to CAD. Verbs attach to their own subject (a weakening yen
"per dollar" is a yen move, not a dollar move), "against another currency" describes one pair only,
and negated easing ("no hurry to cut", "fewer cuts", "dents hopes for cuts") is read as hawkish.
Hedged, hypothetical, question and forward-looking statements ("may", "could", "possible",
"expected to") abstain.

**2. Events reach your instrument.** Forex adds the base currency effect and subtracts the quote
currency effect. Gold, silver, oil, gas, copper and grains read their own asset. Indices read their own
named index plus broad equity/risk effects; a move in one named index is not mapped onto another.
Stocks use company/ticker matches, guidance, earnings and reported direction. Unmapped contracts and
unresolved language abstain. Positive pressure means favorable for a long position.

**3. Group repeated reports conservatively.** Reports must agree in direction, event type, asset keys,
numeric prints and a six-hour window. Near-identical text can group; differently worded drivers also need
matching explanations and text overlap. Every member must match, preventing chains across the window.
Opposing reports, different releases and changed numeric prints stay separate. This is heuristic grouping,
not verified event identity. CNBC sections count as one publisher.

**4. Fusion.** Events decay exponentially with age (windows unchanged: trailing 24 hours versus the
preceding seven days; trailing seven days versus the preceding 28). Pressure is
`agreement x (1 - exp(-evidence/1.2))`, so a lone story no longer scores a saturated 100: the score
rises with both agreement and the amount of evidence. Conflicting headlines add uncertainty.

**5. Output tiers.** **BUY / SELL** needs two independent confirming events from two publishers, or one
cause-type event confirmed by a second publisher (or a primary source such as the Fed, ECB or EIA);
fresh evidence from a healthy feed; pressure of at least 35 (at least 60 if drivers disagree). Price
echoes count half toward the independence test; at least one confirming cause-type event is required.
Only evidence agreeing with the displayed direction can satisfy confirmation and freshness. Primary-source
authority is restricted to the source's own policy or energy announcement. Otherwise the internal news bias is **WAIT**,
with the missing evidence explained. A **WAIT that shows "leaning BUY/SELL"** means thin but
consistent, fresh evidence points that way; it is explicitly not a signal. Evidence strength is an
ordinal measure of coverage and agreement, never a probability of profit.

**Known gaps.** Plain release prints without a stated consensus are skipped (they may already be
expected), as are many phrasings the lexicon does not contain (for example "deposit rate" cuts or
"job openings fall short"). The engine does not verify publisher claims or predict pricing-in. The final
instrument verdict additionally checks live price structure and observed post-news reaction. Check linked evidence, current price, liquidity, spread, calendar
and risk before a manual decision. This archive does not replace the EA's economic calendar protection
or the Lab's required historical calendar input.

## Accuracy check (calibration)

Open **Accuracy check against real price moves** and click **Check accuracy**. Every assessment you view is
eligible for logging to `calibration.jsonl` beside the news archive (capped at 20,000 rows, separate from
news-file expiry). Each symbol is recorded at most once per non-overlapping day/week horizon, so repeated
refreshes do not manufacture samples. When the horizon has passed, MT5 H1 bar opens approximate endpoints
by less than one hour. Missing history or closed-market gaps remain pending. At most 100 pending calls are
attempted per click. The move uses the prior 15 completed UTC days' available daily ranges, scaled to the
horizon; at least three days are required, and moves under 0.25 count as flat.
The report shows hit rates excluding flats, flat counts, 95% Wilson intervals, the observed up-rate and
mean signed move. Spread, slippage and trading costs are excluded. Intervals assume independent samples;
shared news and instruments can still be correlated. Small samples, particularly fewer than 30 decisive
calls per tier, are especially uncertain. This is a descriptive audit, not demonstrated predictive accuracy.
**Automatic event-weight learning is disabled; all weights remain 1.0.** Selected viewed assessments and
overlapping market events do not justify training a live model merely because a count reaches 30.
Only instruments you opened are measured. MT5 and the tracker must be available to resolve outcomes;
calls never viewed cannot be backfilled. A failed log write is displayed on the assessment.

## Updating an existing installation

Use `AutoGuard.exe` at the project root. `AutoGuard.zip` contains that same launcher
and EA. The launcher embeds the updated tracker and preserves data/config when
extracting it. A tracker already running uses its previously loaded Python code:
exit/reopen the tracker/dashboard after loading the new launcher to activate the
new endpoints. Reloading the browser alone does not replace a running backend.
There is no EA change in this news update; the current compiled EA is retained. This update adds `news_events.py` and
`news_calibration.py` to the tracker; `build.ps1` embeds every file under `src\tracker`, so rebuild the launcher with
`build.ps1` as usual and then restart the tracker.


## Volatility levels and multi-factor conclusions

Every headline and evidence entry has High, Medium, Low or Unknown expected volatility.
Forex Factory calendar entries retain its publisher rating (holidays are Non-economic).
Other news uses an explicit topic-based AutoGuard estimate: major policy/inflation/jobs/shock
catalysts are High; other macro, company and inventory catalysts are Medium; price echoes
are Low; insufficient context is Unknown. This is expected impact potential, not measured
realized volatility, instrument relevance, or a forecast magnitude. A High item can be unrelated
to the selected contract. Hover a headline label for its reason.

Each assessment presents the bull case, bear case, source confirmation and freshness,
previous-period comparison, relevant calendar events and conditions that change the verdict.
It also fetches 80 completed candles for each of H1 and H4, requiring at least 50, and computes
20/50-bar mean alignment, 14-bar ATR, five-bar momentum, and 20-bar support/resistance.
The live quote must be no older than five minutes; stale, missing or invalid prices are explicit blockers.
These are deterministic analysis rules, not a language-model review of full articles.

BUY/SELL conclusions require the original independently supported news bias plus both H1 and H4
trends agreeing, spread no more than 15% of H1 ATR, last H1 range no more than 2.5 ATR,
a successful Forex Factory calendar collection within 30 minutes, and no relevant High event
in the next hour or previous 30 minutes. Energy events map to oil/gas and CAD; currency
releases map to base/quote currencies and supported macro-sensitive contracts.
The available export covers the current week, not every possible future event.
An unavailable calendar is reported as unverified risk; it does not silently become clear risk.

Otherwise the conclusion is NO TRADE with precise blockers and any tentative BUY/SELL
news direction. It never promises that waiting will produce a signal, or fabricates a direction
from forecasts. News bias and calibration retain the original BUY/SELL/WAIT/lean classification;
calibration measures news direction, not the new combined verdict. No orders are placed.

Open the updated root AutoGuard.exe, then restart the tracker when ready to activate the
new backend. A running tracker is preserved during launcher delivery and continues its loaded
code until restarted. Browser refresh alone updates neither a running Python backend nor its logic.


## TradingView public calendar collection (5 October 2026)

AutoGuard collects the same factual events exposed by the public TradingView economic-calendar page,
without an account or subscription. This adds a source to the existing calendar/archive; no widget or
Trading Economics subscription is used. Collection runs every 15 minutes while the tracker runs, even
when Market news is closed, and includes the previous 24 hours through seven days ahead across countries.
A live verification returned 536 events from 97 country/region codes, including 49 released actuals.
Counts change with the time window and publisher updates; this is not a guarantee of complete coverage.

The collector uses `https://economic-calendar.tradingview.com/events` with the public page's normal
Origin/Referer headers. It sends no login cookies or credentials and does not bypass subscription gates,
CAPTCHAs or access restrictions. The endpoint is undocumented and can change or block access. Source
health reports failures, and cached records remain available with the last-success time. A failed fetch
is not a successful empty calendar. Future events removed by a successful provider response are removed
only from that provider's records, preserving Forex Factory entries. Provider IDs keep revisions stable.

Stored fields include name, UTC schedule, country/currency, impact, actual, forecast, prior, unit where
supplied, reference period and releasing institution. Unknown currencies remain unmapped rather than
being guessed. Impact -1/0/1 maps to Low/Medium/High; missing values remain missing and zero remains zero.
Calendar records remain risk context, not directional news votes. Relevant High events supplement the
existing calendar risk window; the existing Forex Factory freshness requirement and MT5 EA protection
remain unchanged. Duplicate reports from different calendar providers keep their source labels and do
not count as independent headline evidence. Archive retention remains 35 rolling days.

TradingView's terms restrict automated processing/non-display reuse, including analysis and risk
management. Public technical accessibility does not grant data-use rights. Review permissions before
using this collection in those workflows:
https://www.tradingview.com/policies/ (section 3).
Public page: https://www.tradingview.com/economic-calendar/

Run the current root `AutoGuard.exe`, then restart the tracker when convenient to load the new collector.
The tracker is preserved during launcher delivery; its running Python code cannot update by browser refresh.


## Shared social data gatherer and market reaction (5 October 2026)

Financial Times (`financialtimes.com`) and Bloomberg (`bloomberg.com`) original Bluesky
posts are collected through the public Bluesky API every two minutes. Reuters (`Reuters`),
Federal Reserve (`federalreserve`), FXStreet (`FXStreetNews`) and CNBC (`CNBC`) X posts
use the official X recent-search API. Set the Windows user environment variable
`AUTOGUARD_X_BEARER_TOKEN` to your approved X app bearer token, then restart the launcher
and tracker. API access must permit recent search. The token is never stored in the archive
or delivery ZIP; source health says Not configured until it is available. X access may require
provider billing; AutoGuard does not purchase access. There is no collection from arbitrary
social accounts, Facebook, Instagram, TikTok, or private groups.

All accepted posts enter the same 35-day archive, event extractor, deduplication and
instrument assessment as RSS stories. Reposts, replies, other authors and invalid timestamps
are excluded. Social channels and RSS from the same publisher count as one publisher,
preventing fake independent corroboration. The maximum response is 100 posts per social
source per collection; this is recent coverage, not exhaustive historical retrieval.
Bluesky documentation: https://docs.bsky.app/docs/api/app-bsky-feed-get-author-feed
X documentation: https://docs.x.com/x-api/posts/search/quickstart/recent-search

HTTPS retains certificate and hostname verification. A bundled Mozilla CA store supplements
Windows roots, fixing the tested ECB certificate-chain failure. FXStreet polls every two minutes;
failed sources apply exponential backoff and honor bounded Retry-After delays. Cached stories
remain archived, errors remain visible and unhealthy sources cannot provide fresh confirmation.
Rate limiting can still prevent collection; no access restriction is bypassed.

News pressure is displayed as bullish, bearish or neutral/unresolved. Its percentage evidence
rating is absolute fused pressure: agreement multiplied by evidence-mass shrinkage and decay,
scaled from 0 to 100. It is not a win rate, probability of profit, or protection against losses.
Ambiguous stories remain unresolved rather than receiving a forced directional vote.

The final selected-instrument verdict is BUY, SELL or NO TRADE. BUY/SELL additionally needs
H1 and H4 five-bar moves in its direction of at least 0.25 ATR, and an observed completed H1
move of at least 0.1 ATR after the latest supporting cause-type news, measured from the last
completed pre-news candle. The current quote must not reverse that completed move by more
than 0.25 ATR. Missing before/after candles or a contrary reaction blocks confirmation.
This is an observed response, not proof that the news caused the price move.

Both timeframes mixed or below 0.25 ATR momentum classify the underlier as SIDEWAYS.
NO TRADE literally means no supported entry: no leaning BUY/SELL badge is shown beside it,
and `action_allowed` is false. Missing news, calendar or price confirmation also produces
NO TRADE, labeled UNCONFIRMED so it is not confused with a measured sideways market.
The news panel remains advisory and places no orders; this change does not add an EA order gate.

Run the root AutoGuard.exe and use tray menu > Restart tracker when ready. Delivery preserves
any running tracker, which continues its previously loaded code until restarted. EA is unchanged.

Additional OpenRouter keys do not increase rate limits. Model fallback handles capacity failures;
see https://openrouter.ai/docs/api_reference/limits. Open-source model weights do not provide a hosted API key.

Broker timestamps: when MT5 quotes use broker time, the tracker verifies the active
account and broker against a fresh AutoGuard EA heartbeat with UTC and BrokerTime.
It normalizes quotes and candle timestamps before news-reaction comparisons.
Missing, stopped, mismatched or stale clock heartbeats block price readiness.
Quotes still must be fresh after normalization; no timezone is guessed from a stale quote.

Completed HTTP responses that are truncated or filtered also rotate to the other validated free model on the next budgeted attempt. Successful responder preference persists across restarts. No incomplete response is accepted.

Calendar readiness uses the fresh Forex Factory feed or the configured TradingView
feed when fresh records cover the instrument currencies. Missing currency coverage,
stale records and source errors prevent fallback. Known high-impact events from either
provider continue to block entries within the existing risk window. The responding
calendar providers are exposed in the assessment; Forex Factory outages remain visible.

BUY/SELL requires complete review of all decision evidence and its corroborating reports. The full horizon is checked before the visible evidence list is capped at 100. Unrelated archive backlog is shown as background coverage, rather than blocking the instrument. Exact AI asset directions must agree with each directional event; opposite or unresolved readings are contested and block confirmation. This coverage refers to rule-recognized instrument evidence, not every possible economic influence in the archive.


## Reduced disk writes

Collection and assessments use RAM. The first collection is checkpointed, then
changed daily news files are saved at most every 15 minutes. Unchanged files are
not rewritten, including at restart. Cleanup runs hourly and on startup, retaining
35 days because the existing weekly baseline reads days 8 through 35. Older news
and its AI cache entries are deleted; calibration outcomes, trade data, research
datasets and settings remain. We keep text inside that window because company
analysis, exact AI evidence validation and cross-publisher clustering use it.

Normal Python exit attempts a final checkpoint. A forced stop, crash or power
failure can lose up to 15 minutes of newly collected news. Publisher feeds can
re-supply some of it, but this is not guaranteed. AI request budgets and completed
AI batches are still persisted immediately, so usage limits survive restarts.
Dashboard AI-cache reads reuse RAM until the file timestamp or size changes.
This reduces application writes, not all Windows writes or physical device wear.
There is no RAM-disk dependency, per-headline disk archive, or scheduled VACUUM.

Delivery: run the project-root AutoGuard.exe; AutoGuard.zip contains the same
launcher and EA. A tracker already running must be restarted to load updated
Python code; its process is preserved during launcher delivery.

Risk-plan polling also skips identical EA fields. Actual plan and excursion changes are still saved immediately; no trade-protection state is buffered by the news checkpoint policy.

## Decision evidence retention — 8 October 2026

New outcome samples embed a versioned snapshot of available public decision
inputs, gate blockers, pressure and baseline change, price/calendar context and
AI review metadata. Existing rows without snapshots remain readable.
`news_decisions.jsonl` in the tracker research data directory independently
appends viewed gate/evidence/review transitions and five-minute samples of
unchanged gates. It is not pruned with the 35-day feed or the calibration row cap;
include it in backups and monitor its disk usage. Settings and API keys are not
copied. Logging failures continue to produce a dashboard calibration warning.

The journal is observational: it does not change news gates or learn live weights.
It does not backfill missing history, label every transition with an outcome, or
preserve all raw baseline stories for exact historical re-scoring. Existing
calibration outcomes measure H1 endpoint direction, not executable profit after
stops, targets, spread or other costs. See CURRENT_UPDATE.md for the source-based
assessment of the supplied suggestions and activation steps.

