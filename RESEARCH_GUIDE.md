# Strategy Maker

Open **AutoGuard.exe → Indicator Lab → Strategy Maker**. Enter the exact MT5 symbol, including its broker suffix. Choose the primary timeframe, indicator categories, news preference and report mode. **Generate report** takes one market snapshot and sends its report to the configured OpenRouter senior reviewer. **Regenerate AI** reinterprets the same snapshot. **Regenerate report** fetches fresh bars and news. Copy and Markdown export follow the selected mode. JSON export always preserves the complete evidence.

The tracker requests 2,000 closed candles plus 50 confirmation bars on M5, M15, H1, H4 and D1. M1, M30 or W1 as the primary adds a sixth frame. The live position-zero bar is identified separately and excluded. All frames use the same UTC cutoff. Gaps, rejected rows, missing frames, stale bars and actual counts appear in the report. The cache keys include the candle content, so newly loaded history and broker corrections take effect on regeneration. The current primary frame requires broker history. CSV and synthetic batch datasets remain available in the other Lab views.

## Readings

| Category | Implemented |
| --- | --- |
| Trend | SMA, EMA, WMA, HMA, DEMA, TEMA, KAMA, VWMA, ALMA, ZLEMA, MACD with signal and histogram, ADX with both DIs, Aroon, SAR, Supertrend, Ichimoku with present and projected cloud, linear regression with slope and R², Vortex, TRIX, Donchian and 50/200 crosses |
| Momentum | RSI, Stochastic %K/%D, Stochastic RSI, Williams %R, CCI, ROC, momentum, Ultimate, Awesome and Accelerator oscillators, TSI, KST, Connors RSI, PPO, DPO, Fisher, Coppock, Schaff, Elder Ray, Chande momentum and relative vigor |
| Volatility | ATR, normalized ATR, Bollinger bands with %B, bandwidth and Keltner squeeze, Keltner channel, Donchian width, standard deviation, historical, Chaikin, Parkinson, Garman–Klass and Rogers–Satchell volatility, Ulcer and Mass indices |
| Volume | OBV, UTC session and history-anchored VWAP with two-deviation bands, profile POC/VAH/VAL/HVN/LVN, accumulation/distribution, Chaikin money flow and oscillator, MFI, Force, Ease of Movement, volume oscillator, NVI/PVI, VPT and relative volume |
| Structure | Classic, Fibonacci, Camarilla, Woodie (prior-close variant) and DeMark pivots, confirmed swings/fractals, higher highs and lower lows, active merged AutoGuard zones with touch counts, order blocks, supply/demand, equal highs/lows, fair value gaps, breaks of structure, changes of character, sweeps, prior day/week/month HLC, round numbers, swing Fibonacci retracements/extensions, Gann eighths and Andrews pitchfork |
| Patterns | Doji, hammer and shooting-star shapes, engulfing, harami, morning/evening stars, three soldiers/crows, marubozu, piercing/dark cloud and tweezers. Confirmed swings identify double tops/bottoms and head-and-shoulders breakouts, three-touch trendlines, ranges, triangles, wedges, channels and flag setups. Paired price pivots identify regular and hidden RSI, MACD, Stochastic and OBV divergences. Pattern records carry locations and heuristic strengths. |
| Statistics and time | Log-return moments, Z-score, percentile rank, Hurst estimate, lag-one autocorrelation, zero-lag Dickey–Fuller statistic and half-life, benchmark beta and correlation, per-bar Sharpe/Sortino, close drawdown, historical VaR/CVaR, Kalman trend, ADX/volatility/Hurst regime, UTC session/weekday/hour statistics and calendar-month seasonality |

Volume uses broker tick counts. The 24-bin profile assigns each bar's tick volume to its typical price. It approximates traded volume at price. Volatility and return ratios use per-bar units and Sharpe/Sortino assume a zero cash rate. The Dickey–Fuller regression supplies a test statistic without an inferred p-value. UTC session buckets use fixed hours and can overlap. Calendar-month seasonality needs observations for every month in three different years. Benchmark analysis uses the first available visible DXY, USDX, SPX500, US500 or BTCUSD series other than the selected symbol. It needs 60 matching start/end return intervals and nonconstant returns. A correlation break denotes an absolute change of at least 0.5 between the recent 20 and preceding 40 intervals.

## Report schema 1.0

The machine-readable schema is `src/tracker/strategy_maker/report/schema.json`. The JSON and both Markdown modes share one report. Compact mode retains primary readings, summarizes the other frames and bounds lists. Full mode includes all enabled readings. The legend defines signals, strength, bias and confidence. Price changes use percentages. Price levels and ATR use quote-price units. Metadata dates use ISO UTC and numeric timestamps use Unix seconds.

| Field | Contents |
| --- | --- |
| `meta`, `market_snapshot` | Instrument, asset class, source, selected categories, generation time, per-frame quality, latest closed price, change, ATR, volatility percentile, session and regime |
| `trend`, `momentum`, `volume`, `volatility`, `statistics`, `cycle`, `structure`, `pattern_readings` | Each reading has a name, category, timeframe, numeric or structured value, signed signal, state, strength and notes. Insufficient history produces a null value and a reason. |
| `key_levels`, `patterns` | Primary-frame levels ordered by absolute distance then strength, with signed distances in percent and ATR. Pattern timestamps identify the originating candle or confirmed shape. |
| `multi_timeframe`, `confluence` | Scores for each frame and category, agreement, directional conflicts and strongest bullish/bearish category contributions |
| `news` | Instrument-matched public headlines over the preceding 24 hours, source, timestamp, directional sentiment, and relevant upcoming high-impact releases within seven days. When headlines are unavailable, the report gives the reason, price/volume proxy, volume and range anomalies, gap, ATR expansion, cross-frame momentum and available benchmark context. |
| `risk_context`, `limitations` | Illustrative ATR distances, level-based invalidation and reward/risk, relative sizing at a fixed research risk, data quality and unavailable readings |

## Weights and extensions

Edit `src/tracker/strategy_maker/confluence/weights.json`. Each category receives one weighted vote per timeframe. Adding correlated oscillators can change the category average but cannot increase its weight. Regime multipliers adjust the category weights. The primary timeframe has double weight by default. The sentiment allocation is 12%. With missing news, the price/volume proxy receives that allocation and confidence is multiplied by 0.75. Confidence measures directional agreement, frame coverage and available readings. A category containing only descriptive measures can carry zero directional weight. Edit the packaged source and rebuild AutoGuard.exe to distribute a tuning change.

To add an indicator, add a reading to its category module under `src/tracker/strategy_maker`. Yield a display name with units or periods, the minimum closed-bar count and a callable returning `(value, directional_score)`. Use the supplied chronological series. Raise `ValueError` with a data-specific reason when a value is undefined. Register new categories in the engine, weights, schema and UI. Add an independently calculated reference value, a short-history case and an appropriate flat-price or missing-volume case. Run `python -m unittest discover -s tests -p "test_strategy_*.py"` and `node tests/strategy_maker_ui.cjs`. Report schema tests use jsonschema and browser tests use the project's Playwright/Edge setup. The tracker adds no runtime package dependency.

The senior review uses AutoGuard's existing system prompt, protected keys, free model routes, rate limits and shared daily budget. Provider failures leave the report available. An invalid free-text structure appears as raw text with a warning. The report contains public market evidence only. Manual entry, sizing and stop protection have no dependency on Strategy Maker.

## AI rules and closed-candle backtest

The rules requirement is appended as a separate instruction; the senior-review system prompt is unchanged. The AI returns its existing free-text fields plus `rules`. The JSON Schema is `SCHEMA` in `src/tracker/strategy_maker/rules.py`; the request schema also permits `rules: null` for strategies the basic engine cannot represent. Local validation rejects unknown fields, unsupported indicators/operators/timeframes, empty entry conditions, non-finite numbers and invalid distances. Invalid or missing rules show a warning and disable backtesting while retaining valid free text. An unknown but syntactically valid timeframe for this particular report produces a clear backtest error.

For example:

```json
{
  "direction": "long",
  "entry": {
    "combine": "AND",
    "conditions": [
      {"indicator": "rsi_14", "timeframe": "H1", "operator": "crosses_above", "value": 30},
      {"indicator": "close_ema_50_pct", "timeframe": "H4", "operator": ">", "value": 0}
    ]
  },
  "exit": {
    "stop_loss": {"type": "atr", "value": 1, "timeframe": "H1"},
    "take_profit": {"type": "atr", "value": 2, "timeframe": "H1"},
    "invalidation": {"combine": "OR", "conditions": []}
  }
}
```

Each group has one `AND` or `OR` operator; nested groups are outside this basic engine. Thresholds are numeric. Supported indicators are OHLC prices, `volume` (tick volume), `sma_20`, `ema_20`, `ema_50`, `rsi_14`, `atr_14`, `close_sma_20_pct` and `close_ema_50_pct`. Relative-price indicators use `100*(close/average-1)`. Comparisons are `>`, `>=`, `<`, `<=`, `==`, `crosses_above` and `crosses_below`. Crosses compare the latest two closed candles of the condition's timeframe. Insufficient indicator history prevents the group from passing, including OR groups. Empty invalidation conditions disable that exit.

Stops/targets use positive ATR(14) multiples fixed at entry, or absolute prices with `type: "price"`. Their required `timeframe` is ignored for absolute prices. Invalid price brackets skip the entry without moving the levels. `direction` supports `long`, `short` and `both`. For `both`, shared conditions gate both sides: the previous execution candle's bullish body selects long, bearish body selects short, and a doji skips entry. Separate long/short condition sets are outside this version.

Select fees and slippage in basis points per side (1 bp = 0.01%), choose a training share from 50–90%, and press **Run rules backtest**. Defaults are 2 bps fees, 1 bp slippage and a 70/30 split; they are assumptions, not broker quotes. The server uses the report's saved broker candle snapshot (the existing 2,000-candle request plus confirmation context), excludes forming candles, and runs only server-held validated rules. Actual loaded candle count is displayed. No broker execution API, private account input, MT5 chart, paper wallet or automatic order is involved.

Signals use only candles whose close time is at or before the next execution candle's open, including higher-timeframe evidence. Orders fill at that next open with adverse slippage. Stops win candles touching both levels. Adverse stop gaps fill at the open; favorable target gaps fill conservatively at the target. Invalidation at a closed candle exits an existing position at the next open and suppresses new entries there. Remaining positions close at the window end. Fees and slippage apply on entry and exit, including end-of-window exits.

Metrics include trade count, win rate, net profit, profit factor and maximum drawdown from closed-bar equity including estimated liquidation costs. Zero trades produce an unavailable win rate and profit factor; gains without losses produce an unbounded profit factor label, exported as `null` plus an explicit status. Each run begins at 10,000 hypothetical units, with one position at 1× current equity notional and no leverage. Values are generic research units, not broker-account P&L; swap, contract currency conversion, intrabar equity extremes and liquidity are not modeled.

The walk-forward view is a single chronological training/holdout split with fixed rules, not parameter optimization. Both partitions begin flat at 10,000 units; positions do not cross the boundary. Earlier candles supply holdout indicator warmup only, and a holdout candle must close before its first entry. The AI saw the report's history before choosing rules, so this holdout is **not unseen validation**. Every result warns about overfitting; short holdout samples and performance deterioration add warnings. Freeze rules and use genuinely future or separately withheld data before drawing conclusions. JSON export includes the AI reply, validated rules, effective settings, full trades, equity curve and split metrics. Markdown remains the original evidence report. Reports and rules expire from the bounded in-memory report cache; export JSON to retain them.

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

# Strategy Research Lab — 27 October 2026

Open the project-root **AutoGuard.exe**, then **Indicator Lab**. `AutoGuard.zip` contains the same launcher and EA. After replacing an already-running backend, use the launcher's **Restart tracker** action and reload the dashboard. Delivery preserves the running tracker, its data and settings.

The in-app [research guide](src/tracker/dashboard/research-guide.html) documents the current workflow, indicator definitions, CSV schema, validation metrics, configuration and execution limitations. Older descriptions of a 70/30 split, five indicators, 34 setups, fixed-notional sizing, and live-EA parity are superseded by this guide.

## What changed

- Ten strategy families: EMA, SMA, RSI, MACD, Bollinger, Donchian breakout, rate-of-change momentum, stochastic reversal, Z-score reversion and UTC-session VWAP reversion. Up to 44 automatic candidates; VWAP candidates are skipped without tick volume. Signals and overlays use only completed history through their own timestamps.
- Separate Market data and Strategy setup tabs, optional confirmation controls, explicit commission, slippage, exit mode, long/short direction, session, validation windows, trial count and seed. Fixed research SL/TP is the initial UI exit study. No raw JSON is needed for ordinary broker tests or CSV contract specification.
- Full broker catalogue searchable by symbol, description and broker path, including instruments outside Market Watch. Asset-class filters cover whatever the broker actually offers: forex, commodities, indices, equities, futures and crypto. No unavailable market is invented. CSV supports additional instruments when you provide their actual contract and candle history with its correct timeframe.
- CSV contract inputs are saved with the imported dataset. Identical candles with different contract assumptions remain separate across restarts. Saved broker and CSV datasets run without an account connection. Matching saved M1 history is used only when it covers the selected signal period; otherwise the actual saved timeframe supplies OHLC execution. Tests never trigger a broker download. H1/H4/etc. fills are clearly labeled coarse estimates; no synthetic minutes are created.
- First-half initial training, expanding chronological walk-forward validation, seeded random baselines and per-window cost stress. Training ranks configurations; validation never determines the selected setup for its own window.
- Separate Validation, Performance, Trades and Assumptions views. Drawdown, monthly marked-to-market returns, long/short attribution, exit reasons, original-risk expectancy and MAE/MFE, holding time, win-frequency intervals and blocked-entry reasons.
- Compare the selected hypothesis across up to six saved datasets, each with its own contract. Tests are independent and do not represent a shared-capital portfolio. Date ranges, currencies and starting balances are visible. Stop requests take effect after the current test; failures remain visible beside successful rows.
- A browser-local notebook retains the latest 20 compact experiments. Full JSON reports include effective configuration and SHA-256 hashes of signal and execution candles. Export the notebook and complete simulated-trade CSV separately.
- The artificial DEMO now supplies aligned M1 candles, artificial spreads/volume and a compatible demonstration contract. It runs offline and remains prominently labeled artificial. Zero commission is explicitly set only for the demo.

## Sequential candle replay (28 October 2026)

The default **Test view** is **Live candle replay in MT5**. Load saved or downloaded data, choose your fixed strategy and costs, then **Start live candle replay**. AutoGuard opens its selected MT5 session and waits for the updated EA. A separate trading-disabled `AGLAB_` symbol receives only already-observed candles, with entry, SL and TP bars. The broker's original symbol history is never changed. An attached AutoGuard chart is required; a missing EA, closed replay chart or failed acknowledgement prevents further advancement and shows the reason. Playback runs in the tracker, independently of dashboard visibility. Use Play, Pause, Next, Slower, Faster and Stop on the MT5 chart or the dashboard controls. Native candles are filled green/red with volume columns hidden. Starting a new run replaces older trading-disabled AutoGuard replay tabs; broker charts remain in place. No mouse or keyboard automation is used.

Each **Next phase** alternates opening quote/entry and completed candle/range. High, low, close and completed volume are withheld at open. SL/TP on an open simulated position are shown as current horizontal guides; historical stop segments retain when each lock became effective. At the last close, one final phase liquidates any remaining simulated position using the same window-end rule as batch execution. Stop settles remaining paper lots at the last observed quote with configured costs. Export becomes available on completion, and the wallet report also records stopped runs. Reloading reconnects to the current playback state. Paused positions persist without an inactivity expiry. Tracker restarts reconstruct the frozen deployment paused, without reopening MT5. If reconstruction differs from a saved checkpoint after an engine update, recovery fails closed and retains the saved wallet rather than accepting different trades or balances.

Choose **Live candle replay here** for the same state machine without opening MT5, including offline saved data from other accounts. Choose **Batch validation report** for the existing reports, automatic comparisons and notebook. Replay selects a fixed configuration before the first candle; it does not select a winning strategy using future results and is not an OOS claim. Signals are computed one completed candle at a time. Structure still defaults to 2,000 completed candles plus confirmation context; indicator periods are separate research parameters. Matching saved M1 execution coverage remains preferred; otherwise the selected dataset's native OHLC timeframe is used.

This is **candle-level OHLC replay**, not real-tick MT5 Strategy Tester execution. It deliberately reveals no invented high/low tick sequence. If SL and TP are both touched, existing SL is processed first; gaps use the available liquidation-side open, and close-based stop management becomes effective next candle. Saved spread is held constant within each candle. Commission and assumed slippage are included; swap, changing intrabar spreads, historical currency conversion and live liquidity are not reproduced. Research stop/exit/discipline rules remain distinct from live AutoGuard. The display bridge contains no broker order actions. MetaQuotes documents the distinction between [bar histories and tick histories](https://www.mql5.com/en/book/advanced/custom_symbols/custom_symbols_rates).

## First run

1. Under Market data, load broker history, choose a saved dataset, or try the artificial demo. Broker downloads require the matching connected account and at least one year of covered history, with a 600,000-candle limit. Download each additional instrument independently. CSV allows 100–600,000 candles and up to 80 MB; complete its contract fields before import.
2. Set the independent batch starting balance in the dataset contract currency. Candle replay uses the persistent USD paper wallet; neither UI mode uses broker funds. Saved history shorter than a year can run with a coverage warning (at least 100 candles and enough validation history are still required). Strategy setup opens after loading. Choose a strategy, set costs explicitly (including zero when appropriate), and run the test. Missing commission is rejected. News and trend filters default off in the UI; optional historical news settings apply only to research.
3. Start with every validation window and its stressed return. Full-history results are exploratory. No-trade and small-sample results are shown honestly.
4. Compare saved instruments and export your report/notebook. Reusing validation to tune a strategy reduces its independence.

## Meaning of the results

Mean OOS return is the arithmetic mean of independent window returns, not compounded return. Worst OOS drawdown is the worst individual-window drawdown. Expectancy is weighted by each window's closed trades. Random percentile is descriptive, not a p-value. Cost stress reruns the identical selected configuration at twice commission and twice slippage plus one point per side; spread shocks, swap and liquidity are not modeled.

The default historical model uses ATR/structure stops, opposition-capped targets, and older daily-loss/cooldown/streak filters. Optional historical exit modes differ from today's live manual-stop, two-entry, first-win and 25%/50% protection policies. The UI and reports state these differences; this is not advertised as a live-EA parity test. Research settings never authorize, block, resize, close or modify live manual or mobile positions.

Prices are OHLC, not an order book or a tick queue. Tick volume is an activity proxy for VWAP, not centralized traded volume. Tick value/margin are static snapshots; historical FX conversion, corporate actions, contract rolls, swap and market impact are not reconstructed. Missing elapsed minutes include market closures and are never interpolated. Research results do not establish institutional execution fidelity or future profitability.

Structure scans retain the default 2,000 completed candles plus older confirmation context. New signal lookbacks are explicit research parameters and process the entire supplied series; they do not change or truncate live chart/structure detection.

## Methodology references

[QuantConnect's research guide](https://www.quantconnect.com/docs/v2/writing-algorithms/key-concepts/research-guide) discusses hypotheses, walk-forward evaluation and overfitting. [MetaTrader 5 strategy testing documentation](https://www.metatrader5.com/en/terminal/help/algotrading/testing) describes forward tests and execution assumptions. These informed the research workflow, not a claim of institutional certification or product equivalence.

## Updating a configured external tracker folder

If AutoGuard is configured to use an external tracker source folder, that setting takes precedence over embedded code. Copy the current tracker source modules and dashboard assets from `src/tracker` to the configured folder, preserving `config.json`, `data/`, and logs. The new modules are `research_indicators.py` and `lab_analytics.py`; the new dashboard files are `lab-workbench.js`, `lab-workbench.css` and `research-guide.html`. Restart that tracker to load the Python changes.
