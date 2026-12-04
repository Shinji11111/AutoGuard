AutoGuard dashboard theme — 24 November 2026

Run AutoGuard.exe and reload any open dashboard. The overview uses charcoal
panels and gold accents. Trade outcomes shows the win rate and the counts for
wins, losses and breakeven in the selected account and period.

Effects controls the animated header contours, pointer lighting and chart
entrance. Your choice is saved in the dashboard, and system reduced motion
takes priority.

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

Run AutoGuard.exe. Use its tray menu > Restart tracker, then reload Indicator
Lab to activate the corrected backend. AutoGuard.zip contains the same build.
Batch and replay now use identical EMA arithmetic, preventing opposite MACD
signals caused by floating-point evaluation order near a crossover. Replay
accepts the same integral numeric parameters and default combination members
as batch tests. Both validate signal candles independently of execution data.
Automatic searches honor each VWAP volume source, including confirmations,
and report when no viable candidate remains. Cached candles cannot pass the
current closed-candle cutoff; unchanged older archives remain preserved.
This audit does not change live trading rules or the EA. Historical OHLC and
static-cost limitations still apply; passing tests are not a flawless guarantee.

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

AutoGuard 4.80 — 29 October 2026 logic audit corrections
Run AutoGuard.exe. After updating, use its tray menu > Restart tracker, then reload the dashboard.
Associated MT5 sessions are closed gracefully for the EA update. Reopen MT5 and check protection health; saved trading permissions remain unchanged.
See PROJECT_REVIEW.md for current architecture, invariants and validation boundaries.

Simulation return and response update (28 October 2026): run AutoGuard.exe.
Stop and completed replay now close their AutoGuard simulation chart and return
to the previously selected live chart. Another live chart you selected stays
selected. Native Stop closes locally on the next EA timer tick, even if tracker
communication is blocked. A killed replay process is detected by a three-second
watchdog while MT5 and its EA remain running. Late frames cannot reopen that run.
Ready MT5 sessions start replay directly; unchanged frames and browser charts
are no longer rewritten/redrawn on acknowledgement polls. Buttons show feedback
immediately. Finished reports remain exportable. Live positions are untouched.
Use AutoGuard.exe > Restart tracker, then reload Indicator Lab to activate the
updated backend. Installation preserves the running tracker and saved settings.

Indicator Lab playback repair (28 October 2026):
Playback now runs independently of the browser. Use Play/Pause, Next,
Slower/Faster and Stop directly on the MT5 replay chart. Candles are filled
green/red, artificial volume columns are hidden, and new runs replace old
AutoGuard replay tabs. Reloading the dashboard retains the playback state.

Indicator Lab sequential MT5 replay (28 October 2026): run AutoGuard.exe.
Use the launcher tray menu > Restart tracker, then reload Indicator Lab.
Choose saved/downloaded candles and a fixed strategy, then Start live candle
replay. The default opens MT5 and a separate trading-disabled AGLAB_ chart.
Each candle opens first; simulated entry, SL and TP appear before its completed
range is processed. Play/pause, next phase, speed and stop are in the Lab.
Choose Live candle replay here for offline testing without MT5, or Batch
validation report for walk-forward studies and automatic comparisons.
OHLC replay cannot recover actual intrabar ticks. Stop-first ambiguous fills
are conservative estimates, not real-tick Strategy Tester results. Historical
research rules remain separate from live manual entries/protection. No broker
orders are sent. AutoGuard.zip matches the launcher and updated EA.
Earlier release notes below are superseded where they differ.

Indicator Lab offline fix (27 October 2026): run AutoGuard.exe.
Saved broker history now works without connected accounts, for individual tests
and cross-market comparisons. Set Offline test balance. Tests use saved M1
coverage when available, otherwise clearly labeled native-timeframe OHLC fills.
No account reconnect or implicit history download is required. Missing contract
specifications still need to be supplied; unavailable candles are never invented.
Use the updated launcher tray menu > Restart tracker, then reload Indicator Lab.
AutoGuard.zip is synchronized. Saved data and live trading rules are unchanged.

Strategy Research Lab update (27 October 2026): run AutoGuard.exe.
The Indicator Lab now has ten strategy families, up to 44 candidate setups,
full broker instrument search with asset classes, guided costs and CSV contract
inputs, and comparisons across up to six saved datasets. Results prioritize
walk-forward validation, cost stress, drawdown and trade diagnostics. Export
reports or use the local experiment notebook. See RESEARCH_GUIDE.md.

AutoGuard.zip contains this same launcher and the unchanged EA. If the tracker
was already running, open the updated launcher, use its tray menu > Restart
tracker, and reload the dashboard. Delivery preserves the running tracker,
settings and trade data. The research engine does not place or manage trades.
Its historical rules and OHLC limitations are separate from live protections.

Earlier release notes (the activation instructions above take precedence):

AutoGuard 4.79 chart/sidebar stability fix (26 October 2026): run AutoGuard.exe.
This ZIP supersedes the earlier sidebar-only ZIP and includes an updated EA.
Chart overlays, labels and graph paths now retain unchanged rendering state.
Decorative animation is off by default; the play button is an explicit opt-in.
Use the updated AutoGuard.zip on the other PC. Temporary chart-data gaps now
keep the panel visible with entry disabled, and docking no longer repeatedly
toggles Market Watch. Native controls remain visible while WebView loads.
Keep MT5 Market Watch docked on the left. See CURRENT_UPDATE.md for checks and
the remaining other-PC verification scope. No tracker restart is needed for
this presentation fix. Close the old launcher and associated MT5 on the other
PC before replacing the package, then run AutoGuard.exe to install its EA.

Previous update - AI routing maintenance (26 October 2026): run AutoGuard.exe.
Free-only senior routing, key rotation and concurrent quota checks are updated.
Open the updated launcher and use its tray menu > Restart tracker, then reload
the dashboard to activate. Current live rules are in RULEBOOK.md.
Cost-aware total sizing, matching EA protocol and activation instructions are in
OPERATIONAL_TOOLS.md. These current rules supersede older cost wording below.
Run AutoGuard.exe. Preserve the tracker during installation; restart it deliberately
to activate the new Python backend. See CURRENT_UPDATE.md for verification scope.

AUTOGUARD — UI REFRESH STABILITY UPDATE (EA 4.77)

Run AutoGuard.exe. Reload an already-open dashboard once after this update.
Refreshes retain rows, charts, focused edits, disclosures and scroll positions.
See CURRENT_UPDATE.md for scope and verification.

CURRENT OPERATING GUIDE

Run AutoGuard.exe from this folder. AutoGuard.zip is the transfer package.
Read AGENTS.md before changing code: its latest explicit corrections govern
trading behavior. Historical audit documents are evidence, not instructions.

SETUP
Install MetaTrader 5, a supported 64-bit Python on PATH, and Microsoft Edge
Evergreen WebView2 Runtime. Fonts and WebView2 SDK dependencies are embedded.
Choose the correct terminal in AutoGuard Settings. Sign in inside MT5, review
the EA demo/account/coverage inputs, and enable Algo Trading when appropriate.
An active connection requires the correct current EA heartbeat and broker login.
See OTHER_PC_SETUP.txt and MULTI_ACCOUNT_SETUP.md for account setup.

MANUAL ENTRY AND REVIEW
BUY/SELL opens an editable chart review; it sends no order. The optional baseline
uses nearest support minus 0.5 completed-candle ATR for BUY, or nearest resistance
plus spread plus 0.5 ATR for SELL. An unavailable baseline leaves SL empty.
Choose the exact SL and risk greater than zero, up to 1% of balance. Typed off-tick
SL is rejected unchanged; a deliberate draft chart drag selects the nearest tick.
A valid user SL does not require structure or ATR. Opposition is informational.
Lots round down to broker increments; initial TP is fixed 2R, rounded outward.
Fresh quotes refresh entry, lots and TP without moving chosen SL. Every trade
requires risk acknowledgement. Quote-only refresh retains acknowledgement for
the same draft, SL, risk and warnings. Submission cannot exceed acknowledged or
latest reviewed lots; final quote checks may reduce volume. SL/risk edits,
changed warnings, expiry, cancel or a new draft require acknowledgement again.
Quote freshness, spread, margin, broker, account/demo, occupancy, daily-entry,
copy-readiness and duplicate-submission checks still apply.

ACCOUNT LIMITS
Only one open position per account across all symbols/origins; any pending order
also reserves the account. There is no daily limit on the number of trades per
UTC day (daily accounting resets at 00:00 UTC / 08:00 PH). Count all origins,
including mobile. History reconstructs daily state on restart.
Every new entry waits for complete closure of any prior position. Whenever the
immediately preceding completed trade opened today closes as a qualifying net
win, aim for half of that previous trade's lifecycle net profit on the next
entry. If the broker minimum exceeds half, allow ONLY that minimum within the
FULL previous trade net win, chosen risk and 1% balance hard ceilings. Never use
a larger lot just because it fits the full-win ceiling. Include commission, swap
and fees. Positive SL exits, zero/net losses, exits within the entry-to-5%-of-TP
buffer and missing target evidence do not qualify (returning risk to normal
chosen risk up to 1%). Minimum volume above any hard ceiling blocks entry; never
move stops to fit it.

LIVE PROTECTION
Mobile-origin trades remain untouched: no adoption, SL/TP changes, forced closure
or copy synchronization. Opening-origin broker metadata governs; unknown origin
waits without trading. Occupancy and daily counts still include these trades.
For eligible AutoGuard positions, the committed initial SL stays exact.
At 25% of filled-entry-to-current-TP distance, reduce remaining original price
risk to 25%. At 50%, lock 5% of that full TP distance beyond entry toward profit.
BUY progress uses Bid; SELL uses Ask. Authorized promotions round toward profit,
never loosen tighter stops and never trail. Preserve old locks until upgrades
are accepted. Recover broker-accepted pending stops before integrity/TP edits.
Restore external edits/deletion to the authoritative accepted lock. If no valid
lock can be recovered, or exact restoration fails, close eligible positions and
report/retry failed or partial closures. Retain original SL for risk/journaling.
Only TP may be edited mid-trade through checked AutoGuard controls, with at least
1R measured from original filled entry/user SL. TP edits preserve accepted locks.
Protection requires connected MT5, enabled EA and broker trading permission.
Costs, gaps and slippage can exceed planned price risk; buffers do not guarantee
net profit. Client enforcement cannot prevent edits while offline or disabled.

ACCOUNTS AND COPYING
Opening a registered session opens all saved sessions, including copy OFF.
Preserve credentials, selected terminal, EA inputs and each saved ON/OFF choice.
Copy OFF never closes a position. OFF/OFFLINE/WAITING/READY describes actual
readiness; saved ON alone is not a connection. Reconnect opens the stopped
independent session without changing the primary selection or copy preference.
Every selected account must prepare its own valid plan before group confirmation.
Linked fills are sequential; verify actual results in each account.

RESEARCH AND HISTORY
AI/news/calendar/sentiment are optional research. They never authorize, veto,
delay or alter a manual trade, SL/TP, size or risk. No private positions/trades
are sent to AI. See NEWS_GUIDE.md, AI_HIERARCHY.md and RESEARCH_GUIDE.md.
Structure defaults to 2,000 completed candles plus boundary confirmation context.
Never confirm a signal from the forming candle or truncate active older zones.
See SUPPORT_RESISTANCE_GUIDE.md for detector details.

DEVELOPMENT AND DELIVERY
src contains production code; tests contains regression tests. third_party and
google_sheet contain dependencies/licenses and the Sheets integration.
Compile src/ea/AutoGuard.mq5 in MetaEditor before build.ps1. deliver.ps1 requires
a passing source-hashed validation report and packages its declared evidence.
Keep only root AutoGuard.exe as the launcher. Preserve settings and trade data.
The current release checks and source hashes are under build-output in
daily-entry-validation.json. The EA compiled without errors or warnings;
all 16 recorded regression suites passed. No live test orders were sent.
Current build: AutoGuard 4.77 (21 October 2026). Verify "AutoGuard 4.77 loaded"
in MT5 Experts on every PC after installing. The launcher/ZIP on another PC
cannot update an EA that is already running here. See CURRENT_UPDATE.md for
the 20 October broker review and $15.70 win / $12.76 minimum-lot regression.


21 October 2026 - First-loss cooldown: If today's first trade fully closes at a
net loss including fees, AutoGuard waits one hour from its final exit before
allowing the second entry. Broker history restores the timer across restarts.
The sidebar shows minutes remaining. UTC reset at 08:00 PH clears the timer.
All symbols/origins count; mobile trades remain untouched. Run AutoGuard.exe.
