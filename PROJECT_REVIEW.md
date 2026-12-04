# AutoGuard Comprehensive Project Review

Last updated: 2026-12-04  
Current stamps: Build `4.82` (`src/Core.cs`, `src/ea/RuleStamp.mqh`), Rules `2026-12-04.1`, Protocol `3`

> **Mandatory Graphify-First Workflow (Save Tokens):**
> 1. **Before editing:** Query Graphify first (`graphify-out/graph.json` via MCP `graphify` tools `query_graph` / `get_node` / `get_neighbors` / `shortest_path` or `graphify query "<topic>"`) instead of reading full docs or grepping broadly. Open only the specific files/lines needed.
> 2. **After finishing any edit (before ending your turn):** Update this file only if architecture, files, endpoints, rules, tests, or open issues changed, **and** refresh Graphify (`graphify-out/graph.json`, `GRAPH_REPORT.md`, `graph.html`, `manifest.json`) via `/graphify . --update` (or `/graphify . --force` if files were deleted) so the next agent sees the update immediately. See [Mandatory Post-Edit Update Protocol](#9-mandatory-post-edit-update-protocol).

---

## 1. What AutoGuard Is

AutoGuard is a local Windows trading-safety, multi-account management, analytics, and research platform for MetaTrader 5 (MT5). All live order placement, sizing, stop-loss protection, target editing, and copy execution happen inside the MT5 Expert Advisor (`AutoGuard.ex5`). The C# launcher (`AutoGuard.exe`) handles MT5 docking, multi-account portable sessions, continuous native account-membership tracking, and the local control API. The Python tracker (`src/tracker/tracker.py`) serves the web dashboard, historical trade analytics, Indicator Lab offline/native replay, Strategy Maker rule backtesting, and isolated optional News/AI research.

```
┌────────────────────────────────────────────────────────────────────────────┐
│ 1. C# Launcher & Docked Sidebar  (AutoGuard.exe, .NET 4, 10 .cs files)     │
│    • TrayApp, --watch-mt5 daemon, portable multi-account session manager   │
│    • Docked MT5 sidebar (WebView2 primary + WinForms GDI+ fallback)        │
│    • Loopback Control API: http://127.0.0.1:8766 (/ag/*)                   │
└──────────────┬──────────────────────────────────┬──────────────────────────┘
               │ File IPC (MT5 FILE_COMMON &      │ Loopback HTTP (:8765/:8766)
               │ terminal MQL5\Files + Win32/UIA) │ + spawns pythonw tracker.py
               ▼                                  ▼
┌──────────────────────────────┐   ┌─────────────────────────────────────────┐
│ 2. MQL5 EA (AutoGuard.ex5)   │   │ 3. Python Tracker (tracker.py, :8765)   │
│    • AutoGuard.mq5 + 27 .mqh │   │    • MetaTrader5 Python API poller      │
│    • Embedded AutoGuardPanel │   │    • Analytics, Journal, Sizing, Live   │
│    • Sole live execution,    │   │      Rule Replay, Indicator Lab Replay, │
│      protection & copy brain │   │      Paper Wallet, Strategy Maker,      │
└──────────────┬───────────────┘   │      Optional News/AI Research          │
               │ Broker API        └──────────┬─────────────────┬────────────┘
               ▼                              │ Static + JSON   │ HTTPS POST
        [ MT5 Broker ]                        ▼                 ▼
                                 ┌───────────────────┐ ┌─────────────────────┐
                                 │ 4. Web Dashboard  │ │ 5. Google Sheets    │
                                 │ (index.html + 14  │ │ (google_sheet/      │
                                 │  JS + 4 CSS)      │ │  Code.gs)           │
                                 └───────────────────┘ └─────────────────────┘
```

---

## 2. Architecture & File Map

### 2.1 C# Launcher & Docked Sidebar (`src/*.cs` + embedded resources)
Compiled by `build.ps1` with .NET 4 `csc.exe` into `AutoGuard.exe` (embedding `AutoGuard.ex5`, `AutoGuardMajorSR.ex5`, `tracker.zip`, WebView2 DLLs, Inter fonts, and sidebar web assets):

| File | Responsibility |
| --- | --- |
| `src/Program.cs` | Entry point (`TrayApp`), `--watch-mt5` background watcher, `--install-link` HKCU Run registration, MT5 & tracker lifecycle orchestration, `FocusChart` dispatch to the docked sidebar. |
| `src/Core.cs` | Core stores and constants (`Paths`, `Protection` installing `AutoGuard.ex5` and `AutoGuardMajorSR.ex5`, `RemovalStore`, `StopAuthorityMigration`, `Mt5`, `Mt5AccountInventory`, `NativeTree`, `Accounts`, `Mirror`, `Tracker`, `Uptime`). Passive Win32/UIA Navigator tree inspection for continuous account membership. |
| `src/Updater.cs` | GitHub Releases auto-updater (`CheckAsync`, `ParseReleaseJson`, `VerifyBinary`, `StartInstall`). Checks `releases/latest`, verifies `AutoGuard.exe.sha256` + PE header, stages to `%APPDATA%\AutoGuard\updates\`, and restarts `AutoGuard.exe` on user confirmation without closing MT5. |
| `src/MultiAccount.cs` | Independent portable MT5 sessions under `%APPDATA%\AutoGuard\terminals\<id>\`, `copy-accounts.ini`, `pending-account.ini`, `verified-native-membership.ini`, `members.csv`, `Toggle`, `Reconnect`, `RestoreAccountSessions`, `RefreshNativeMembership`, `ManageDialog`, `AddDialog`. |
| `src/Api.cs` | Loopback HTTP/1.1 server on `127.0.0.1:8766` (Host + Origin `127.0.0.1:8765` + `X-AutoGuard: 1` CSRF guard). Endpoints: `GET /ag/status`, `GET /ag/diag`, `POST /ag/closed`, `POST /ag/do?a=...` (including `focus-chart`, `update-check`, `update-install`). |
| `src/Sidebar.cs` | `SidebarForm` docked as a `WS_CHILD` (`SetParent`) on the left of the active MT5 window. Polls `AutoGuardSidebar\chart-<id>.ini`, writes atomic `cmd-<id>-<guid>.txt` files (`switch_symbol`, `switch_chart`, review/confirm commands), handles `FocusChart` (restores/raises MT5, switches chart symbol+timeframe, re-docks sidebar), hosts WebView2 (`WebSidebar`) with WinForms fallback controls, manages width persistence and Toolbox offset. |
| `src/WebSidebar.cs` | WebView2 host (`about:blank` + CSP + `PostWebMessageAsJson` / `WebMessageReceived`), injecting `sidebar-reference.html`, `sidebar-live.js`, `sidebar-effects.js`, `sidebar-effects.css`, and `ui-refresh.js`. |
| `src/sidebar-reference.html`, `src/sidebar-live.js`, `src/sidebar-effects.js`, `src/sidebar-effects.css`, `src/ui-refresh.js` | Embedded console UI, review modal, quote cards, decorative canvas/globe effects, and shared DOM-stability helper (`AutoGuardUI`, also copied into `src/tracker/dashboard/ui-refresh.js` by `build.ps1`). |
| `src/NativeToolboxStyle.cs`, `src/ToolboxBackdrop.cs`, `src/toolbox-geography.json` | Dark-themes MT5's native Toolbox pane and renders its world-map backdrop. |
| `src/AutoAlgo.cs` | Passively tracks/maintains MT5's AutoTrading toolbar state. |
| `src/UI.cs` | Classic WinForms fallback launcher window (`MainForm`) when the web dashboard/tracker is unavailable. |
| `src/AutoGuard.manifest` | Per-monitor DPI awareness and Windows 10/11 compatibility manifest. |

### 2.2 MQL5 Expert Advisor & Major S/R Indicator (`src/ea/`)
Compiled via `tests/CompileEA.ps1` (using `MetaEditor64.exe` and `build-output/compiler/MQL5/`) into `src/ea/AutoGuard.ex5` and `src/ea/AutoGuardMajorSR.ex5`. Embeds `src/ea/AutoGuardPanel.ex5` (`src/ea/AutoGuardPanel.mq5`) for non-docked fallback mode (`!InpDockSidebar`).

| Group | Files |
| --- | --- |
| Core entry & stamps | `AutoGuard.mq5`, `RuleStamp.mqh` (generated from `live_rules.json`), `QuoteClock.mqh`, `Rendering.mqh`, `QuoteTypography.mqh`, `ChartNavigation.mqh`. |
| Shared 2,000-candle structure | `Patterns.mqh`, `SmartMoney.mqh`, `LiquiditySwings.mqh`, `RoleReversal.mqh`, `ReactionZones.mqh`, `RejectionZones.mqh`, `Sessions.mqh`. |
| Deep Major S/R indicator | `AutoGuardMajorSR.mq5` / `AutoGuardMajorSR.ex5` (standalone visual indicator scanning up to 3,000 completed candles on H1/H4/D1 with wick-to-body anchoring and role-reversal tracking; optional auto-attach via `InpShowMajorSR`, never modifies `planZones` or orders). |
| Planning, costs & review | `Commission.mqh`, `CostModel.mqh`, `SpreadProfile.mqh`, `RiskModel.mqh`, `Readiness.mqh`, `ManualConfirm.mqh`. |
| Discipline, safety & locks | `EntryDiscipline.mqh`, `EntrySafety.mqh`, `StopLock.mqh`, `TargetControl.mqh`, `Journal.mqh`. |
| Multi-account copy trading | `AccountCopy.mqh`, `CopyProtocol.mqh`, `CopyRecovery.mqh`. |
| IPC bridges | `Sidebar.mqh` (`AutoGuardSidebar\`), `LabReplay.mqh` (`AutoGuardLab\`). |

After a symbol or timeframe change, the EA rebuilds structure overlays from that chart's completed candles. Timer retries use cached MT5 history during a connection interruption. Broker synchronization triggers a fresh scan before the optional stop recommendation can use it. `SidebarStartupTests.ps1` covers the reload guards and `RenderingTests.ps1` checks that an incomplete refresh retains existing overlays.

### 2.3 Python Tracker Backend (`src/tracker/`)
Single-instance loopback HTTP server (`runtime_guard.py` file lock) listening on `127.0.0.1:8765`:

| Area | Modules |
| --- | --- |
| Core server & MT5 sync | `tracker.py`, `account_identity.py`, `analytics.py`, `journal.py`, `sizing.py`, `costs.py`, `live_policy.py`, `sheets_sync.py`, `runtime_guard.py`. |
| Rule parity & structure | `live_rules.json`, `live_rules.py`, `live_replay.py`, `tradeplan.py`, `structure.py`, `structure_metrics.py`, `smart_money.py`, `liquidity_swings.py`, `reaction_zones.py`, `rejection_zones.py`, `major_sr.py`, `sr_scanner.py`. |
| Indicator Lab & replay | `research.py`, `research_indicators.py`, `execution.py`, `discipline.py`, `lab_analytics.py`, `lab_signals.py`, `lab_replay.py`, `paper_wallet.py`. |
| Strategy Maker (`src/tracker/strategy_maker/`) | `service.py`, `market_data.py`, `engine.py`, `rules.py`, `backtest.py`, `indicators/*`, `patterns/*`, `structure/levels.py`, `stats/*`, `confluence/*`, `news/feed.py`, `ai/interpret.py`, `report/render.py`, `report/schema.json`. |
| Optional News & AI Research | `news_intelligence.py`, `news_events.py`, `news_dedup.py`, `news_context.py`, `news_advisor.py`, `news_hierarchy.py`, `news_ai.py`, `news_calibration.py`, `news_transport.py`, `social_news.py`, `tradingview_calendar.py`, `openrouter_key.py`, `news-ca.pem`. |

**Tracker HTTP API (`127.0.0.1:8765`; all POST endpoints enforce same-origin + `X-AutoGuard: 1`):**
- **GET:** `/api/state`, `/api/account/<id>`, `/api/sizing`, `/api/live-rules`, `/api/sr-suggestions`, `/api/sheets-privacy`, `/api/research/symbols`, `/api/research/datasets`, `/api/research/review`, `/api/research/export`, `/api/news`, `/api/news/assessment`, `/api/news/calibration`, `/api/news/ai`, `/api/open`, `/api/closewin`, `/api/focus`, plus static dashboard assets.
- **POST:** `/api/terminal`, `/api/journal`, `/api/live-replay`, `/api/structure-outcomes`, `/api/sr-suggestions/refresh`, `/api/sheets-preview`, `/api/sheets-privacy`, `/api/news/analyze`, `/api/research/load`, `/api/research/run`, `/api/research/strategy/<generate|status|interpret|backtest>`, `/api/research/replay/<wallet|wallet-report|current|start|stop|play|pause|step|speed|report>`.

### 2.4 Web Dashboard (`src/tracker/dashboard/`) & Google Sheets (`google_sheet/`)
- **`index.html`** loads `ui-refresh.js`, `chart.umd.min.js`, `chart-style.js`, `sessions.js`, `trade-chart.js`, `workspace.js`, `lab-workbench.js`, `strategy-maker.js`, `lab-replay.js`, `news.js`, `sizing.js`, `operations.js`, `journal.js`, `sr-suggestions.js`, `studio.js` and stylesheets `workspace.css`, `lab-workbench.css`, `strategy-maker.css`, `sr-suggestions.css`, `studio.css`. Single-tab coordination uses `BroadcastChannel('autoguard-dash')`. `research-guide.html` is linked from `workspace.js`.
- **`google_sheet/Code.gs`** is the Apps Script Web App (`doPost`, `LockService`, 16+-char token, exact `account_key` matching in column 16, formula-injection escaping, `Accounts` summary + `A_<key>` dashboard + `T_<key>` trade log).

---

## 3. Runtime Storage & IPC Paths

- **`%APPDATA%\AutoGuard\`**: `settings.ini`, `labels.ini`, `known_accounts.txt`, `startup.ini`, `autoguard.log`, `copy-accounts.ini`, `pending-account.ini`, `removed-accounts.ini`, `verified-native-membership.ini`, `openrouter-key.dpapi` (DPAPI-encrypted OpenRouter key), `updates\` (staged verified GitHub Releases binaries & `apply-update.ps1`), `terminals\<id>\` (portable MT5 sessions), `tracker\` (extracted embedded Python tracker).
- **`%LOCALAPPDATA%\AutoGuard\sidebar-webview\`**: Extracted WebView2 native loader and browser profile.
- **`%APPDATA%\MetaQuotes\Terminal\Common\Files\`** (`FILE_COMMON`):
  - `AutoGuardProtection\<account_hash>\`: `owner.bin`, `migration.complete`, `<pid>_lockedSL.csv`, `<pid>_quarterPending.csv`, `<pid>_quarterSL.csv`, `<pid>_profitPending*.csv`, `<pid>_profitSL*.csv`, `<pid>_acceptedTP.csv`, `<pid>_plan.csv`, `<pid>_excursion.csv`, entry `.lock` / `.pending`.
  - `AutoGuardSidebar\`: `chart-<ChartID>.ini` snapshots and `cmd-<ChartID>-<guid>.txt` commands.
  - `AutoGuardCopy\`: `members.csv`, `<id>.status`, `prepare-*.csv`, `*-<id>.review`, `<group>.commit`, `<group>.halt`, `<group>-<id>.outcome`, `<id>-<group>.link`, `<id>-<group>.entry`.
  - `AutoGuardLab\`: `LabReplay.mqh` <-> `lab_replay.py` frame/control/ack bridge files.
- **Per-terminal MT5 data dir**: `MQL5\Experts\AutoGuard.ex5`, `MQL5\Files\AutoGuard-status.ini`, `MQL5\Files\AutoGuard-copy-id.txt`, `MQL5\Presets\AutoGuard-copy-defaults.set`.
- **Tracker local data (`<tracker_dir>\data\`)**: `<account_id>.json`, `journal_<account_id>.json`, `research\*.json`, `research\dataset-aliases.json`, `research\paper-wallet.sqlite3`, `research\news\ai-analysis.json`. (Excluded from `tracker.zip`, `AutoGuard.zip`, quality scans, and Graphify.)

---

## 4. Non-Negotiable Trading & Safety Invariants

All authoritative rules live in `AGENTS.md` and `src/tracker/live_rules.json` (rendered to `RULEBOOK.md` and `src/ea/RuleStamp.mqh` via `python tests/generate_rulebook.py`). Core invariants:

1. **Manual-only authority & AI/News isolation**: Live entries require explicit user review and fresh high-risk acknowledgement. AI, news, calendar, sentiment, and Strategy Maker outputs are strictly optional research and never approve, veto, delay, size, or alter live orders; private account/position data is never sent to AI.
2. **Exact user SL, optional 0.5-ATR recommendation & fixed 2R TP**: BUY/SELL opens an editable review draft seeded with the optional structure + 0.5 completed-candle ATR baseline (`ManualConfirm.mqh`, `RiskModel.mqh`). Typed off-tick SL is preserved and rejected without snapping; deliberate pre-submission chart SL drag snaps to the nearest broker tick. Volume rounds down to broker increments within chosen risk (`> 0%`, `<= 1%` balance) including commission/execution allowance and free margin. TP is fixed at `2R` rounded outward to the broker tick.
3. **Stable quote acknowledgement**: Quote-only refreshes preserve acknowledgement for the same draft/SL/risk/warnings; submission cannot exceed `min(acknowledged_lots, latest_reviewed_lots)`. Explicit SL/risk edits, warning changes, new draft/session, cancel, or expiry clear acknowledgement.
4. **One open position / pending order per account**: Across all symbols, magic numbers, and origins (`EntryDiscipline.mqh`).
5. **Unlimited daily trades (UTC day / 08:00 PH reset)**: No daily trade count cap; broker history reconstructs daily lifecycles across restarts (`EntryDiscipline.mqh`, `live_rules.py`).
6. **First-loss 1-hour cooldown**: If the first lifecycle opened today fully closes at a net loss (including commission/swap/fees), entries are blocked for `3600s` from its final exit.
7. **Previous-win 50% risk cap & minimum-lot exception**: Whenever the immediately preceding completed lifecycle opened today fully closes as a qualifying net win (net > 0, positive known TP, exit progress > 5% of TP distance, not `DEAL_REASON_SL`), next-trade risk targets 50% of that previous net win (bounded by chosen risk and 1% balance). If broker minimum lot at the exact chosen SL exceeds 50%, ONLY that minimum lot is allowed, provided its planned price risk is `<= min(100% previous net win, chosen risk, 1% balance)`. Losses, break-evens, open trades, non-qualifying exits, and UTC midnight reset risk to normal chosen risk.
8. **Locked live SL, 25%/50% (5% buffer) stop protection & TP-only editing**:
   - Manual SL movement after submission is prohibited (no trailing).
   - At **25%** of filled-entry-to-TP progress (BUY Bid / SELL Ask), SL tightens once to leave 25% of original filled-entry-to-user-SL distance (rounded toward profit).
   - At **50%** progress, SL locks once at entry ± **5%** of full entry-to-TP distance toward profit (rounded toward profit). Pending intents persist before sending and recover before integrity repair or TP edits; external SL tampering is restored or force-closed on failure.
   - Mid-trade edits apply to TP only via AutoGuard's TP line, enforcing a `>= 1:1` floor against original filled risk (`TargetControl.mqh`).
9. **Mobile-origin trade exclusion**: Positions opened from mobile (`POSITION_REASON_MOBILE` / `DEAL_REASON_MOBILE`) or unknown origin are never adopted, stop/TP modified, force-closed, or copied, while still counting toward occupancy and daily entry slots (`StopLock.mqh`, `EntryDiscipline.mqh`).
10. **Multi-account copy readiness & continuous MT5 membership**: Saved copy ON/OFF persists across failures; UI distinguishes `OFF`, `OFFLINE`, `WAITING`, and `READY` from live process + matching heartbeat. Passive native Navigator tree inspection removes deleted MT5 accounts from all selectors/comparison/account-manager views without focus/input synthesis, deleting history, or touching positions.
11. **Shared 2,000-candle history**: All chart/structure algorithms scan 2,000 completed candles plus confirmation context on closed bars only, using merged `planZones` across EA overlays and Python parity modules.

---

## 5. Build, Verification & Quality Commands

- **Compile MQL5 EA** (`src/ea/AutoGuard.mq5` -> `src/ea/AutoGuard.ex5`):
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File tests\CompileEA.ps1
  ```
- **Build staging C# launcher** (embeds EA + `tracker.zip` + sidebar assets into `build-output\AutoGuard-staging.exe`):
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File build.ps1
  ```
  Remove `build-output\AutoGuard-staging.exe` when finished if not running `deliver.ps1`.
- **Rulebook contract check** (`live_rules.json` <-> `RULEBOOK.md` & `src/ea/RuleStamp.mqh`):
  ```powershell
  python tests\generate_rulebook.py --check
  ```
- **Python unit & integration suite** (49 modules, 483 tests):
  ```powershell
  python -m unittest discover -s tests -p "test_*.py"
  ```
- **Node/JS offline tests**:
  Run `node tests\<file>` for `account-membership.cjs`, `ai_capacity_dashboard_test.js`, `LogicAuditDashboardTests.js`, `operations_privacy.cjs`, `review_rendering_test.cjs`, `sheets_privacy_receiver.cjs`, `test_chart_style.cjs`, `test_sizing_refresh.cjs`, `ui_refresh_test.cjs`.
- **Playwright UI tests** (headless Edge via Codex runtime Playwright, spawning `tests/lab_preview_server.py`):
  `node tests\lab_replay_ui.cjs`, `node tests\lab_workbench_ui.cjs`, `node tests\strategy_maker_ui.cjs`.
- **C# & MQL5 PowerShell suites**:
  - Core release batch: `powershell -NoProfile -ExecutionPolicy Bypass -File tests\RunReleaseRegression.ps1`
  - Protection / AutoAlgo / Backdrop / Sidebar / Parity runners: `RunProtectionRegression.ps1`, `run-auto-algo-tests.ps1`, `run-copy-toggle-tests.ps1`, `ToolboxBackdropTests.ps1`, `SidebarLayoutTests.ps1`, `SidebarFocusTests.ps1`, `SidebarStabilityTests.ps1`, `SidebarScrollTests.ps1`, `ExactSidebarTests.ps1`, `AccountRemovalTests.ps1`, `LogicAuditNativeTests.ps1`, and the `*ParityTests.ps1` suites.
- **Local quality analyzers** (Python & JS; C# via aislop; MQL5/PS1/HTML/CSS/Apps Script require manual + native compiler checks):
  ```powershell
  python tools\quality_check.py <project-relative file or folder>
  ```

---

## 6. Known Open Issues & Technical Debt to Watch

Track and resolve these deliberately when working in their areas:

1. **EA 100 ms live review fast-path (`AutoGuard.mq5` vs `ManualConfirm.mqh`):** *(Resolved in `4.82`)*
   - `RefreshLiveReview()` (100 ms coalesced fast-path in `OnTick()` / `OnTimer()` calling `RefreshOpenReview()` and suppressing redundant `PublishSidebar()` writes when quote/review state is unchanged) has been restored in `src/ea/AutoGuard.mq5`, and `tests/LiveReviewTests.ps1` passes.
2. **Unknown-commission fallback mismatch (`src/ea/Commission.mqh` vs `live_rules.json` / `RULEBOOK.md` / `costs.py`):** *(Resolved in `4.82`)*
   - `src/ea/Commission.mqh` lines 110 & 121 now fail closed with `-1` when commission history is loading or missing/stale within 30 days, matching `src/tracker/live_rules.json`, `RULEBOOK.md`, `OPERATIONAL_TOOLS.md`, `src/tracker/costs.py`, and `tests/CommissionTests.ps1`.
3. **Minor EA readiness boilerplate:** *(L1077 log string resolved in `4.82`)*
   - `src/ea/AutoGuard.mq5` startup `Print(...)` now uses `AUTOGUARD_BUILD_ID` (`"4.82"`) and reflects unlimited daily entries.
   - `src/ea/Readiness.mqh:3-18` retains 5 legacy boilerplate slots (`1, 5, 6, 7, 8`) with identical `"Manual entry: user stop price / automatic balance-risk sizing"` strings.
4. **Uncalled production HTTP/helper endpoints (kept intentionally or for tests):**
   - `GET /api/news/ai` (`src/tracker/tracker.py:649` -> `Research.news_ai_audit`) has no dashboard caller (manual inspection endpoint).
   - `MultiAccount.CompleteBrokerSetup` (`src/MultiAccount.cs`), `POST /api/sheets-preview`, `live_rules.protection_stop`, `WebSidebar.CaptureImage`, and `strategy_maker/report/schema.json` are exercised by test suites.
   - `sizing.estimate(..., regime='NORMAL', reward_r=2.)` retains `regime` and `reward_r` parameters intentionally for backward-compatible API validation while enforcing `NORMAL` / `2.0`.
   - `news_calibration.py:272` `weights()` intentionally returns `{}` (`adaptive_weights=False`).
5. **Non-regenerated test fixture in `build-output/`:**
   - `build-output/structure-audit-shoulder-fixtures.json` is required by `tests/ShoulderParityTests.ps1` and has no generator script; do not delete it.
   - `build-output/lab-test-temp/` must exist as an empty directory for `test_lab_replay.py` and `lab_preview_server.py`.
   - `build-output/MetaEditor64.exe` and `build-output/compiler/` are required by `tests/CompileEA.ps1`.
6. **Stale setup version string:** `OTHER_PC_SETUP.txt` still mentions older `4.79`/`4.80` release names; `deliver.ps1` and `publish-release.ps1` target `4.82`.

---

## 7. Graphify Knowledge Graph Integration

This project maintains a persistent Graphify knowledge graph in `graphify-out/` (excluded from `AutoGuard.zip`, `quality_check.py`, and `.ignore`):

- **`graphify-out/graph.json`** — Queryable GraphRAG knowledge graph of code AST + documentation semantics.
- **`graphify-out/GRAPH_REPORT.md`** — Structural audit showing god nodes, community cohesion, surprising cross-boundary bridges, and suggested architecture questions.
- **`graphify-out/graph.html`** — Interactive browser visualization.
- **`graphify-out/manifest.json`** — Content hashes used for incremental `--update` runs.
- **`.graphifyignore`** — Excludes `build-output/`, `third_party/`, runtime `src/tracker/data/`, vendored `chart.umd.min.js`, CA bundles, compiled binaries, and caches so the graph stays focused on AutoGuard source and active docs.

### Querying the Graph (Before Editing)
- Use the MCP `graphify` tools (`query_graph`, `get_node`, `get_neighbors`, `get_community`, `god_nodes`, `shortest_path`, `graph_stats`) or CLI:
  ```powershell
  graphify query "<architecture or call-flow question>"
  graphify path "<NodeA>" "<NodeB>"
  graphify explain "<NodeName>"
  ```

---

## 8. Cleanup Baseline Recorded (2026-11-24)

Removed during the 2026-11-24 cleanup pass:
- **7 obsolete dated/superseded root docs:** `COPY_READINESS_2026-10-21.md`, `UI_LOGIC_REVIEW_2026-11-02.md`, `ENTRY_GUARD_UPDATE.md`, `MOBILE_TRADE_UPDATE.md`, `COPY_TRADE_AUDIT_2026-10-19.md`, `AUTOGUARD_LOGIC_AUDIT_2026-10-28.md`, `AUTOGUARD_LOGIC_FIXES_2026-10-29.md` (and updated `deliver.ps1`, `README.txt`, `CURRENT_UPDATE.md`, `THIRD_PARTY_NOTICES.md`).
- **Empty leftover directory:** `.taste-skill/`.
- **2 dead source files + dead C# code:** Removed `src/tracker/dashboard/risk-model.html` (obsolete Oct 9 opposing-zone-veto page), `src/sidebar-logo.png` (embedded but never drawn), dead GDI+ helpers/controls/unreachable branch in `src/Sidebar.cs`, and outdated placeholder text in `src/Sidebar.cs` and `src/sidebar-reference.html`.
- **24 historical evidence recorders & broken/hardcoded-live test scripts:** All 10 `Record*Validation.ps1`, `Finalize*Evidence.ps1`, `InspectReplayCharts.ps1`, 6 one-off `Verify*` release scripts, `account-membership-live.cjs`, `verify_journal.cjs`, `verify_news.cjs`, `verify_structure_sessions.cjs`, and `tp-layout.cjs`. Updated `tests/sheets_privacy_receiver.cjs` to match `google_sheet/Code.gs`'s `account_key` contract.
- **535 trash files and 29 stale temp directories in `build-output/`** (~125 MB reclaimed), preserving only `MetaEditor64.exe`, `compiler/`, `tracker.zip`, parity fixtures, compiled `*Tests.exe` runners, and empty `lab-test-temp/`.
- **Consolidated `AGENTS.md`** into single-source-of-truth sections eliminating superseded 1%/2.5% buffer, 1-ATR, and loss-streak contradictions.

---

## 9. Mandatory Post-Edit Update Protocol

**Every time you finish an edit to AutoGuard, execute these two steps before handing off to the user:**

1. **Update `PROJECT_REVIEW.md`:**
   - Update `Last updated` and build/rule stamps if changed.
   - Keep Sections 2–6 accurate whenever files, endpoints, IPC paths, tests, invariants, or known issues are added, changed, or resolved.
2. **Update the Graphify knowledge graph:**
   - For normal code/doc edits (added or modified files): run the incremental Graphify update via the `/graphify . --update` workflow (or `graphify update` using the saved interpreter in `graphify-out/.graphify_python`, plus re-exporting `graphify export html`).
   - Whenever files are **deleted** or renamed (causing graph node count to shrink): run a full rebuild with `--force` (`/graphify . --force`) so deleted nodes are purged cleanly past the shrink guard.
   - Verify `graphify-out/graph.json`, `graphify-out/GRAPH_REPORT.md`, and `graphify-out/graph.html` are refreshed with zero dangling/corrupt edges, and report the graph update in your final handoff summary.
