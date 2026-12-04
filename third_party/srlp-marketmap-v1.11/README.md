# SRLP Market Map 1.11 (MT5) — logic-corrected

**Files**
- `SRLP_MarketMap_Indicator.mq5`: on-chart supply/demand and possible liquidity bands; **best for running alongside AutoGuard**.
- `SRLP_MarketMap_EA.mq5`: the same visualization as a non-trading EA; cannot be used concurrently with another EA on the *same* MT5 chart.
- `test_reference_v111.py`: offline **reference and source-consistency** checks, not a MetaEditor compiler or MT5 backtest.

### Install
1. MT5 -> **File > Open Data Folder**.
2. Copy the indicator `.mq5` to `MQL5/Indicators` (recommended with AutoGuard), or the EA to `MQL5/Experts`.
3. Open MetaEditor (F4), open the source, and **compile with F7**. Only use it after reporting **0 compilation errors**. Source has **not been compiled in MetaEditor** in this environment.
4. Refresh MT5 Navigator and attach to chart. Keep your other EA running if you use the indicator.
5. Allow history to load, and choose the analysis timeframe and lookback length.

### Changes in 1.11
- Live and historical liquidity sweeps now use the **same prior-closed-candle ATR basis**, not the completed sweep candle's ATR. This eliminates a known remove-then-reappear discrepancy after a large wick. Fresh newly confirmed pools can still legitimately appear at similar prices.
- Optional merging now tests subsequent eligible zones if the nearest proposed union is invalid. Merging remains off by default.
- Offline regression tests include high/low sweep examples that previously disagreed after ATR expansion. **These tests cannot run MQL5 code or verify MetaEditor compilation.**

### Exact rules
- All confirmed pivots require `InpSwingDepth` CLOSED candles to their right. The forming candle (index 0) is **never** used to confirm pivots or supply/demand zones.
- **Supply/demand:** pivots with a move away of `InpMinReactionATR` within `InpReactionBars` *closed* candles; any higher high (supply) or lower low (demand) **during that reaction window** disqualifies the earlier pivot.
- With `InpDrawFromConfirmation=true` (**default**), a zone rectangle begins at the OPEN of the bar **after** the last required confirmation candle closes. That is the first time the signal could have existed. `false` deliberately draws from the original pivot (visually useful, **not backtest-safe**).
- Two consecutive candles beyond the outer zone edge plus `InpBreakBufferATR * ATR` invalidate it (default). Additionally, a **single closed candle** beyond the outer edge by at least `InpInstantBreakATR * ATR` invalidates it (`0` disables this rule). Wicks through supply/demand do **not** automatically invalidate zones.
- `InpMergeDistanceATR=0` **disables zone merging by default**. Turning on merging tries each eligible candidate until it finds a valid composite; its price boundaries, freshness and retest counts are recomputed across the union and its rectangle starts only after the last component has been confirmed. Nevertheless, composite zones are a heuristic, not an actual historic limit-order block.
- **BSL/SSL** are approximate bands formed by at least `InpLiquidityMinTouches` confirmed swing highs/lows within `InpEqualLevelATR * ATR`, with bars between matching pivots screened for earlier sweeps. Pools **do not** wait for `InpReactionBars`.
- Pools start at the bar AFTER the Nth matching pivot has been confirmed. A historical sweep (wick beyond the band extreme by `InpSweepBufferATR * ATR`) removes the pool. **The ATR is always taken from the preceding closed bar**, including pivots and the bars between them, to match the threshold available when that wick occurred. With `InpIntrabarPoolSweeps=true`, **currently displayed** pool objects are also removed *during* the forming candle when the price wicks beyond the threshold. The live check uses ATR from the latest CLOSED candle; it does not add unconfirmed pools intrabar. Next new bar recalculates the entire map under the same historical sweep rule, preventing a previously swept pool from returning merely because its sweep candle inflated ATR.
- Retests count separate visits to a confirmed zone (one contiguous series of touching candles is one visit) after it became known. `InpMaxRetests=0` disables exhaustion filtering.

### Main inputs
| Input | Default | Meaning |
|---|---:|---|
| `InpHistoryBars` | 1200 | Scan horizon; older levels outside it cannot be recovered from this snapshot |
| `InpSwingDepth` | 3 | More = later but stronger confirmed pivots |
| `InpReactionBars` | 8 | Supply/demand waiting window **only**, not liquidity |
| `InpMinReactionATR` | 1.25 | Minimum move away from pivot |
| `InpMergeDistanceATR` | **0** | No merge by default; >0 permits controlled merging |
| `InpBreakCloseCount` | 2 | Consecutive closes required for ordinary zone break |
| `InpInstantBreakATR` | **0.80** | Single decisive close threshold beyond far edge; 0 = disabled |
| `InpBreakBufferATR` | 0.07 | Additional close buffer for ordinary break |
| `InpMaxRetests` | 5 | Exclude more exhausted zones; 0 = disabled |
| `InpEqualLevelATR` | 0.16 | Equal pivot tolerance |
| `InpLiquidityMinTouches` | 2 | Number of matching confirmed pivots before pool exists |
| `InpMaxPoolSpacing` | 140 | Maximum bars separating successive matching swing pivots |
| `InpSweepBufferATR` | 0.10 | Wick-distance to count a liquidity sweep |
| `InpIntrabarPoolSweeps` | **true** | Remove already drawn pools immediately when forming wick crosses threshold |
| `InpDrawFromConfirmation` | **true** | Start at actual signal availability, not original pivot |
| `InpZonesPerSide` | 6 | Max displayed supply and demand zones separately |
| `InpPoolsPerSide` | 5 | Max displayed BSL and SSL pools separately |

### Limitations / honest caveats
- This is **visual only**, with no order submission and no claim of predictive or profitable trading strategy.
- An OHLC pattern suggests potential stop clusters, **not verified resting orders**. Accurate resting liquidity requires market-by-order / exchange depth where available.
- Screen captures do not supply the original instrument, timeframe, prices and full bars, so visual 1:1 duplication of manually drawn rectangles cannot be guaranteed.
- The current overlay is a **current snapshot** of still-valid candidates; a historical chart alone is NOT an auditable backtest of prior signals. Rebuilding from a moving `InpHistoryBars` window and adding later equal touches can alter previously visible historical zones. For backtesting trade decisions, log timestamped per-bar zone/pool *events* and trade exclusively on events known at that time.
- A live wick sweep removes a rendered pool without rebuilding every tick. **Replacement candidates** are not drawn until the next scheduled full rebuild (new bar). This is a deliberately cheaper execution path.
- No MT5 build, Strategy Tester run, screenshot-level accuracy assessment, or profitability validation has occurred in the generation environment. Test in demo first and report F7 errors if any.
