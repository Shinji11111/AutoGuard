AutoGuard 4.82 — Reliability, parity, and full test-suite verification (4 December 2026)

Run AutoGuard.exe (or click Check for updates / Install update & restart once published).
Changes:
- Restored 100 ms coalesced `RefreshLiveReview()` fast-path in `AutoGuard.mq5` (`OnTick`/`OnTimer`), keeping live review quotes responsive without redundant `PublishSidebar()` writes or full protection scans.
- Restored fail-closed unknown-commission handling (`-1` when commission history is loading or missing within 30 days) in `Commission.mqh`, matching `live_rules.json` and `RULEBOOK.md`.
- Hardened GitHub auto-updater API/install verification (`src/Updater.cs`, `src/Api.cs`, `src/Program.cs`).
- Fixed `live_rules.py` weighted-exit & prior-day `INOUT` parity and brought all regression, protection, sidebar, C#, and Python suites to 100% pass.

---

AutoGuard 4.81 — Unlimited daily trades, previous-win 50% cap & GitHub auto-update (4 December 2026)

Run AutoGuard.exe (or click Check for updates / Install update & restart once published).
Changes:
- Removed the 2-trades-per-day cap (`EntryDiscipline.mqh`, `live_rules.py`, `live_rules.json`).
  Single-position occupancy (1 open position / pending order per account) and the 1-hour
  cooldown after a net loss on the day's first trade remain active.
- Generalized the 50% win sizing cap: after any qualifying winning trade opened today closes,
  the immediately following trade aims for 50% of that previous trade's net win (with the
  broker minimum-lot exception up to 100% of that previous net win, never exceeding chosen risk
  or 1% balance). Any loss, break-even, non-qualifying exit, or UTC midnight reset returns
  sizing to normal chosen risk.
- Added GitHub Releases auto-updater (`src/Updater.cs`) with SHA-256 + PE header verification,
  background startup/periodic checks, tray/Settings/Dashboard controls, and user-confirmed
  Install & restart (never force-closes MT5 mid-trade).
- Added `.gitignore` and `publish-release.ps1` for publishing `AutoGuard.exe` and `AutoGuard.zip`
  with `.sha256` checksums to GitHub Releases.

---

AutoGuard AI reliability repair — 24 November 2026

Run AutoGuard.exe, use the tray menu’s Restart tracker command to activate the
updated Python backend, and reload the dashboard.

Fixes:
- Replaced the removed `nvidia/nemotron-3-super-120b-a12b:free` route with active
  zero-price `nvidia/nemotron-3.5-super-vl:free` alongside `dots-studio/dots-3-note-preview:free`.
- Raised `context` and `senior` completion token limits to 8,192 (and Strategy Maker
  to 10,000) with balanced reasoning budgets so reasoning models no longer truncate
  with `AI response was incomplete (length)`.
- Added 5-minute batch coalescing for routine non-urgent headlines so single-article
  RSS drips stop exhausting the daily request budget while urgent and selected-instrument
  evidence still process immediately.
- Fixed event extraction false positives in `news_events.py` (no inverted forward
  binding across `against/versus`, no untracked exotic slash pairs like `USD/SGD`
  polluting broad USD signals, and no dismissed/past selloffs triggering risk-off).
- Normalized exact asset/currency/commodity/index identities and USD-quoted metal
  transmission in `news_advisor.py`, refined the Critic rubric, allowed valid rounded/
  percentage/count values in `validate_context()`, stripped nested `$schema` in
  `provider_schema()`, and handled fenced JSON and explicit `rules: null` cleanly.
- Added automatic 3-second polling in Market News while an AI review is running and
  deduplicated/cleaned pre-run blockers in `dashboard/news.js`.

All manual trading rules, EA protection logic, and AI/news research isolation are
unchanged.

---

AutoGuard dashboard theme — 24 November 2026

Run AutoGuard.exe and reload the dashboard. The overview brings together the
net P/L curve, a trade outcomes ring and the profit calendar. The ring uses
the selected account's closed trades for the chosen period.

Effects controls the gold header contours, pointer lighting and chart
entrance. The dashboard saves the setting and honors system reduced motion.

---

AutoGuard interface redesign — 24 November 2026

Run AutoGuard.exe and reload any open dashboard. The dashboard opens on
account performance, with the profit calendar beside the chart on wide
screens. Accounts, Indicator Lab, market news and settings use the same
type, controls and focus states. The attached MT5 console keeps bid and ask
side by side at compact widths and puts editable stop and risk fields near
the top of trade review.

This release updates the launcher interface and dashboard assets. The EA
binary and Python backend are unchanged. AutoGuard.zip includes the same
launcher and EA. Browser and WebView checks use isolated fixture accounts,
quotes and review commands.

---

Strategy Maker rules and backtesting — 9 November 2026

Run AutoGuard.exe, use the tray menu’s Restart tracker command if an older tracker is running, and reload the dashboard. Open Indicator Lab → Strategy Maker, select a broker symbol and generate a report. AI interpretation now requests schema-validated machine-readable rules alongside the existing text. Invalid rules warn and preserve the free text. With valid rules, set per-side fees/slippage and a chronological training split, then run the closed-candle backtest. Results include win rate, profit factor, maximum drawdown, trade count and training/holdout metrics with an overfitting warning. Export JSON to retain rules, settings and results. The senior-review system prompt and manual trading controls are unchanged. See RESEARCH_GUIDE.md for supported rules and execution assumptions.

Platform design update - 5 November 2026

Open AutoGuard.exe for the midnight dashboard and matching MT5 console. The dashboard header uses animated contour lighting. The Effects control remembers your preference, and reduced-motion mode takes priority. Green and coral identify gains and losses.

Sidebar startup repair — 5 November 2026

The sidebar now initializes without waiting for optional chart history or ATR.
Disconnected/unsynchronized charts defer zone and session-timeline reads. Offline
readiness and commission refresh do not request broker account history. Normal
history processing retries after reconnection; the 2,000-candle request and all
manual-entry/protection rules remain in place.

Run AutoGuard.exe. AutoGuard.zip contains the matching launcher and EA. The
tracker is unchanged. Broker login failures still require correction in MT5;
they must not prevent the sidebar from showing the disconnected state.

Verified: native EA compile (zero errors/warnings), 16 regression suites covering
startup, docking/focus, rendering, permissions, daily discipline, commissions,
manual protection and six structure parity suites. Local analyzers have no MQL5
coverage; native compilation, source review and regression checks were used.

---
Code-review fixes — 2 November 2026

Run the updated AutoGuard.exe. If the tracker is already running, use the tray
menu's Restart tracker action to activate the Python changes, then reload the
dashboard. AutoGuard.zip contains the matching launcher, unchanged EA and source.

Replay, smart-money structure and news interpretation now have smaller stages.
Differential cases preserve their previous outputs, including every replay frame;
88 MQL/Python structure parity cases passed. Dashboard and Lab external labels are
escaped, and account comparison checks membership before selection.

Verified: 434 Python tests, 589 differential cases, 88 structure parity cases,
seven hostile-rendering checks and the existing dashboard/console refresh tests.
Both local scanners ran: zero critical structural findings remain, but other
heuristic warnings remain documented in build-output/code-check-review.md.
Manual trading rules, mobile exclusions, protection and EA inputs are unchanged.

---
Quality review and interface polish — 2 November 2026

Run the updated AutoGuard.exe, then reload the dashboard. The Python backend
and EA are unchanged; this update needs no tracker restart. AutoGuard.zip
contains the matching launcher, EA, source and verification evidence.

Dashboard titles are simpler and take less space. Phone research fields use
full-width rows and larger controls so labels and selected values remain readable.
Offline news and rule-contract failures now show usable recovery states.
C# saved-profile discovery now reads the original file without a no-op rewrite
path. Regression fixtures use current protocol/rule stamps, preserve saved EA
permissions, retain quote-only acknowledgement and isolate account/protection
storage. Delivery now includes AI_QUALITY.md, which AGENTS.md references.

Verified: 426 Python tests, 20 release regression groups, protection/rendering
and six structure-parity suites, browser research/replay and refresh workflows,
and all five dashboard sections at desktop/tablet/phone widths. Both installed
code analyzers ran. Their remaining complexity warnings are documented in
build-output/quality-review.md; C# and MQL require native checks because the
structural analyzer does not cover them. No live broker orders or native input
were used. Tests and scans do not establish defect-free software or profits.

---
Indicator Lab logic audit — 30 October 2026

Run AutoGuard.exe, choose tray menu > Restart tracker, and reload Indicator Lab.
This backend update supersedes the reload-only instructions below.

Corrected EMA arithmetic parity (including MACD crossover direction), numeric
parameter parsing and default indicator labels in combinations. Automatic search
checks the selected VWAP volume source in every candidate and confirmation and
reports an empty candidate set clearly. Batch and replay validate signal-timeframe
spacing separately from execution candles. Cached history cannot extend beyond
the current closed-candle cutoff. Unchanged older archives are preserved.

Verified with 156 distinct Python regression tests and two isolated headless
browser suites covering the real research engine, replay, offline data, wallet
recovery and desktop/mobile workflows. Build evidence is in build-output/lab-logic-*
and packaged with AutoGuard.zip. No live order or native input was used for tests.
The EA and live trading rules are unchanged. The running tracker is preserved
during packaging; restart it to load this Python update. OHLC modelling limits
remain documented; passing tests do not guarantee defect-free software or profits.

Indicator Lab navigation — 30 October 2026
Run AutoGuard.exe and reload the dashboard after installing this UI update.
Indicator Lab opens directly on Test strategy. Home opens the dashboard.
Market data, Test strategy, History, Replay, Results, Compare and Notebook
now have separate views. Selecting data takes you to strategy setup; starting
a replay opens Replay, and batch completion opens Results when still testing.
Background replay polling preserves your selected view. Replay recovery stays
available from Replay or Open current replay without displacing strategy setup.
Replay hides batch-only inputs; Compare shows its independent batch settings.
Failed playback controls recover and continue observing the simulation.
Desktop/mobile navigation and real-engine replay/batch workflows were verified
in isolated headless browsers. No native input or live trading test was used.
This update changes dashboard files only; Python, EA and trading rules are unchanged.
AutoGuard.zip contains the matching launcher and EA. Existing tracker processes,
saved data and wallet are preserved. With updated dashboard files installed,
reloading is sufficient; no backend restart is required for this UI update.

Replay startup recovery and simulated wallet — 29 October 2026
Run AutoGuard.exe. This build removes abandoned, trading-disabled AGLAB_ chart
tabs after an owner-liveness grace period and returns to the broker chart.
The tracker has a persistent 5,000 USD simulated wallet in Indicator Lab.
Candle replay uses that wallet, your selected strategy and Lab execution settings.
Balance, equity, trades and frozen strategy/candle inputs survive restarts.
Restart recovery pauses in the tracker; it does not reopen a replay tab in MT5.
Stop settles open paper lots at the last observed Bid/Ask with configured
slippage and closing commission. Repeated Stop cannot charge the wallet twice.
Batch validation uses an independent starting balance (default 5,000) and does
not debit the wallet. Broker balances do not fund the wallet.
Install preserves tracker data. Restart tracker once to load this backend,
then reload Indicator Lab. The packaged launcher is AutoGuard.exe.
Execution shares the Lab engine: saved spreads, broker lot steps, margin,
commission, slippage, gaps and conservative SL/TP ordering. Saved M1 is preferred.
OHLC is not tick-accurate: swap, intrabar spreads, historical FX conversion and
liquidity are not reproduced. Non-USD real contracts require USD specifications.
Live manual entries, mobile exclusions and position protection remain unchanged.

# Logic audit corrections — 29 October 2026

AutoGuard 4.80 corrects the 15 findings in the 28 October logic audit. Account-wide stop ownership and durable shared authority replace independent terminal-local managers. Canonical server/login identities now reach tracker storage, APIs, dashboard selection, journal notes and exports. Native membership requires verified prior membership and explicit complete observations; removals use versioned atomic storage. Copy reviews bind to chart instances within account sessions, closed mobile lifecycles cannot synchronize peers, opening-fill evidence survives remainder cancellation, and startup preserves trading permissions. Commission discovery is indexed outside review calls, linked costs enter lifecycle net P/L, and recorded-live replay retains accepted/pending protection state.

Run **AutoGuard.exe**, use **Restart tracker** in its tray menu, and reload the dashboard to activate Python changes. Installation preserves the running tracker and closes associated MT5 sessions gracefully for migration and EA replacement. Reopen MT5 and check reported protection health. The new build never enables trading permissions during startup. See **PROJECT_REVIEW.md** for current architecture, migration paths and validation boundaries.

---

# Simulation return and response — 28 October 2026

Stop, completion, expiry and clean tracker shutdown now dispose of the native replay chart and return to the previously selected live chart. If the user has selected another live chart, it stays selected. Native Stop closes locally on the next 100 ms EA timer tick without waiting for the tracker to acknowledge or render another candle. A run tombstone rejects delayed frames. A tracker process killed without cleanup loses its lease and the running EA closes the replay after three seconds without a fresh lease. This requires MT5 and the EA to remain running; paused runs keep their lease independently of the browser.

Starting replay against a ready MT5 session skips the launcher entirely. Startup readiness retries use 250 ms instead of one second. Acknowledgement polls reuse the published frame and update browser status without rebuilding unchanged candles and tables. Play, Pause, Next and Stop provide immediate feedback; Stop remains available during other control requests. Stop transport failures report watchdog fallback. Completion keeps the report exportable; stopping early does not process another phase or liquidate the simulated position. Broker positions, protection and settings remain untouched.

Run **AutoGuard.exe**, use its **Restart tracker** tray command, then reload Indicator Lab. Installation preserves the running tracker; the new Python backend takes effect after that restart. The root launcher, EA and **AutoGuard.zip** are synchronized. Validation includes Python replay regressions, the native source lifecycle fixture, an isolated headless browser workflow and an EA build with zero errors or warnings. See `build-output/replay-return-validation.json` for the checks and their scope. No user mouse or keyboard input is used during verification.

---

# Indicator Lab playback repair — 28 October 2026

The default single-strategy test now opens MT5 and runs a clock-driven historical replay. Select saved or downloaded candles, configure a strategy and costs, and press **Start live candle replay**. A separate `AGLAB_` custom symbol chart receives only reached candles. Each candle first appears at its open; the simulated entry and labeled SL/TP are visible before the candle's completed range is processed. MT5 must acknowledge each frame before the next phase advances. The tracker owns the playback clock, so MT5 continues advancing when the dashboard is hidden or closed. Play, Pause, Next, Slower, Faster and Stop are available on the MT5 chart and in Indicator Lab. Reloading the dashboard reconnects to its current playback state. Charts use filled green/red candlesticks, without artificial volume columns. The scale includes observed entry/SL/TP levels so targets cannot disappear off-screen. Starting a new run replaces obsolete trading-disabled AutoGuard replay tabs.

**Accuracy boundary:** this is an OHLC research replay, not MT5 Strategy Tester real-tick execution. There is no invented intrabar animation. Signals are calculated incrementally from completed candles; higher-timeframe signals wait for close. One fixed setup is selected before replay. Batch and interactive execution share one state machine; gaps, spread, commission, adverse slippage and conservative stop-first ambiguity remain. Historical research rules still differ from live manual-stop and 25%/50% protection; swap and variable intrabar spreads are not modeled. Use **Batch validation report** for walk-forward comparison and **Live candle replay here** for offline viewing without an MT5 EA.

Run the root **AutoGuard.exe**. Delivery updates the launcher, embedded tracker and EA, and synchronizes **AutoGuard.zip**. The running tracker is preserved during installation: use the launcher tray menu **Restart tracker**, then reload Indicator Lab to activate the new endpoints. MT5 replay needs an updated AutoGuard EA attached in the selected session. Failed or missing acknowledgement remains visible and cannot advance the simulation. Native replay symbols have trading disabled; the display bridge never submits or manages broker orders. Saved settings, history, copy preferences and live trade rules are preserved.

Verification: 100 Python regressions covering all 44 indicator configurations plus combinations, future-suffix invariance, higher-timeframe closure, open-before-range entry, stop-first ambiguity, exact batch/stream result equality across seven timeframes, retries and native acknowledgements. Two isolated headless browser workflows cover independent playback with the page closed, pause/step, remote controls, reload recovery, SL/TP display, saved offline studies, CSV, comparison and mobile layout. EA compilation requires zero errors and warnings. See `build-output/lab-playback-release-validation.json` and the post-install native verification report for the actual verification scope.

---

# Indicator Lab offline fix — 27 October 2026

Saved broker datasets now run and compare with no MT5 accounts connected, including datasets from different original logins. Set **Offline test balance**; the saved contract supplies currency and sizing assumptions. Tests use available saved history without reconnecting or downloading. Matching saved M1 coverage is preferred; otherwise results explicitly show native-timeframe OHLC fills and their coarser execution limits. Shorter saved histories carry a warning instead of demanding a new download. Missing contracts, invalid inputs and insufficient candles still produce useful errors.

Run the updated project-root **AutoGuard.exe**, use its tray menu **Restart tracker**, then reload Indicator Lab to activate the Python changes. **AutoGuard.zip** contains the matching launcher and unchanged EA. The running tracker is preserved during delivery; live trading rules, settings and saved data are unchanged.

Validation: 87 Python regression tests plus an isolated headless browser workflow with an empty account list, two saved H1 datasets from different accounts, single tests, native fill labels, offline balance, desktop/mobile layout, and existing demo/CSV flows. No user mouse/keyboard input or live broker orders were used.

---

# Strategy Research Lab update — 27 October 2026

The Indicator Lab now provides ten strategy families, up to 44 candidate configurations, a searchable full broker instrument catalogue with asset classes, guided research costs/settings, CSV contract inputs, and comparisons across up to six saved datasets. Results prioritize chronological out-of-sample windows, cost stress and trade diagnostics. Reports include data hashes and effective inputs; a local notebook retains experiment summaries.

Open **AutoGuard.exe** at the project root. If the tracker was already running, use the launcher tray menu **Restart tracker**, then reload the dashboard. The running tracker is preserved during installation. **AutoGuard.zip** is synchronized with this launcher and the unchanged EA. See **RESEARCH_GUIDE.md** and the in-app guide for instructions and limitations.

Research remains read-only and separate from live manual entry, mobile exclusions, account membership and stop protection. No EA source or binary changes are part of this update. Historical simulation rules are explicitly labeled as different from current live rules; no institutional execution parity is claimed.

The sections below describe earlier updates and are superseded where they conflict with current AGENTS.md or the research guide.

---

AutoGuard 4.79 - Chart and sidebar stability fix
26 October 2026

Run AutoGuard.exe. AutoGuard.zip contains the updated launcher AND updated EA.
This package supersedes the earlier 26 October sidebar-only ZIP. On the other
PC, close its old AutoGuard and associated MT5, replace the extracted files,
then open AutoGuard.exe so the matching EA is installed. Keep settings/history.

Chart rendering now retains pattern and SMC objects through history reloads,
and retires obsolete objects after the replacement is ready. Identical geometry,
text and styles do not enqueue redraw updates. Labels keep their final anchor,
borders and stacking order; native button captions no longer clear and refill.
The fallback detail panel also retains its objects. Chart-wide forced redraws
were removed from routine panel/structure refreshes; changed review prices and
native trade-line locking retain their explicit redraws.

The sidebar defaults to stationary decorative graphics, including upgrades
from the former animated default. The play button explicitly enables optional
background motion. Real broker quotes and graphs still update. Unchanged quote
snapshots do not rewrite graph paths, and unchanged canvas dimensions are not
reset. Docking avoids redundant sibling-order changes and background-erasing
whole-terminal redraws. An unconfirmed native theme command is sent only once.

Local logs confirmed repeated missing-chart/reattach events within one second.
The sidebar now retains its last layout during unavailable chart snapshots or
temporary workspace reads, with entry/confirmation disabled until fresh active
chart data returns. It still hides when its terminal closes, minimizes, or the
user switches to another registered terminal that is not ready.

Dock discovery tolerates small native border offsets. Market Watch is opened
only when its menu state is known, enabled and unchecked, with a single pending
request instead of a toggle every 250 ms. Dock refresh cannot reenter while a
native relayout is in progress. Browser loading leaves native controls visible
until the HTML page is ready, avoiding a blank panel on slower machines.

Verified: EA compilation with zero errors/warnings; launcher compilation;
retained-rendering and native menu/theme fixtures; WebView idle pixel stability,
unchanged graph paths, responsive layouts and terminal reparenting; dashboard
refresh/graph tests; entry, commission, acknowledgement, stop/TP protection,
copy, membership and tracker lifecycle regressions. Structure parity checks
include the 2,000-candle boundary and retirement. No detection algorithm or
history limit changed. See build-output/chart-stability-validation.json.
The other PC's Windows scaling, MT5 layout and installed WebView runtime have
not been tested directly. Keep native Market Watch docked on MT5's left edge;
a floating/right-docked pane is no longer repeatedly toggled.

This update changes presentation/docking only. Trading rules, tracker, saved
settings and trade data remain unchanged. No tracker restart is needed for
this update. Direct verification on the other PC remains outstanding.

Previous update: AutoGuard 4.79 - AI routing maintenance
26 October 2026

Run AutoGuard.exe; AutoGuard.zip contains the matching launcher and unchanged EA.
The paid Ling senior route is replaced by free Dots with free Nemotron fallback.
All roles require structured JSON and local validation, with zero-price ceilings.
Requests rotate across usable keys, including after restart. Quota probes run
concurrently and show per-key limits without adding potentially shared quotas.
Headline gateway fallbacks now charge both the shared budget and the selected key.
Malformed provider envelopes produce controlled errors; credential redaction remains.
The 50-attempt daily safety budget, pacing, reserves and temporary-throttle cooldown
remain. Optional AI research does not control manual entries or position protection.

Two small live probes succeeded across both keys at zero reported cost in 1.01s
and 1.53s. Full market reviews may take longer; provider outages and quotas remain
external limitations. Verification evidence is in build-output/ai-update-live.json
and build-output/ai-update-validation.json.

Installation preserves the running tracker. Open this updated AutoGuard.exe and
use its tray menu > Restart tracker, then reload the dashboard to activate the AI
changes. The running backend retains its old code until that deliberate restart.

Previous update: integration audit fixes
23 October 2026

Run AutoGuard.exe. AutoGuard.zip contains the matching launcher and EA.
Rules: 2026-10-23.1. Protocol: 2. Read RULEBOOK.md and OPERATIONAL_TOOLS.md.

Audit of the shared 4.78 release found and fixed two integration gaps:
- SELL lifecycles without a positive recorded target cannot qualify for the
  first-win risk cap, even after a large favorable move. EA and local replay agree.
- Export privacy preserves explicit empty trade-field lists and other section
  selections. All / selected / no trade fields are distinct choices. Saving waits
  for existing preferences to load; failures cannot silently broaden exports.

The release regression runner now rebuilds its staging launcher because delivery
intentionally removes that file. See build-output/integration-audit-validation.json
for current validation evidence, including the new regression cases.

Implemented the four planned stages: shared rule contract/regressions;
cost-aware sizing, version checks and protection health; fresh group preflight
with durable copy outcomes/recovery; local replay, export privacy, tick excursion
coverage, broker/symbol spread profiles and independent structure outcomes.

New entries reserve price loss + estimated round-turn fees + execution allowance.
Missing/stale fee history blocks new entries; set an explicit EA commission
input when appropriate (including explicit zero). Exact stops, manual
acknowledgement, daily accounting, mobile exclusions and accepted stop locks
remain authoritative. Filled positions are never rolled back because a follower
fails. Unknown sends reconcile without resubmission.

Validation: compiled EA (zero errors/warnings), launcher compilation,
deterministic broker/demo fixtures, Python unit tests and isolated dashboard logic
checks. No broker test orders, live mouse/keyboard interaction, remote Sheets
publication or claim of authenticated demo execution. See packaged evidence.

Activation: delivery preserves the running tracker. Use AutoGuard's tray menu >
Restart tracker when ready to activate changed Python features, then reload the
dashboard. Existing sessions need the matching EA; broker readiness must be
confirmed from live telemetry. Local alerts cannot work with the observer offline.

The local replay audits supplied UTC broker events and accepted-stop evidence;
it does not manufacture fills or resolve unknown OHLC intrabar order. MAE/MFE
coverage describes returned data, not proof of gap-free history. Sheets privacy
applies to subsequent exports; previously exported data is not automatically
removed. Paste/deploy the updated google_sheet/Code.gs receiver separately.
