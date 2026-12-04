13 October 2026 — Body-to-wick rejection bands from the supplied drawing

Interpretation: the screenshot shows upper reversal/supply bands (roughly
4210–4222 and 4195–4206), a newer rejection overlapping the lower resistance,
and a lower reversal/demand band (roughly 4149–4159). These are visual estimates,
not broker prices. The repeated idea is a compact candle base / wick rejection
followed by price leaving the area. The timeframe and original OHLC are unknown;
this implementation detects that style on the selected chart timeframe, rather
than promising an exact match to each manually positioned rectangle.

REJECTION rules (enabled by default with InpUseRejectionZones):
- A low/high is compared with two completed candles on each side. Older equal
  extremes disqualify a later pivot; newer ties are allowed for compact bases.
- Support extends from the pivot low to its lower body edge (min(open,close));
  resistance extends from the upper body edge (max(open,close)) to the pivot high.
  Either immediate neighbour within 0.25 pivot ATR of the extreme contributes its
  body edge, extending the band toward price. Geometry is actual candle prices.
- Band thickness must be 0.05–1.0 pivot ATR. Outside that range the candidate is
  rejected, not artificially widened or compressed. ATR is Wilder-smoothed using
  completed candles and InpATR_Period (14 by default).
- A completed close must depart at least 0.5 pivot ATR beyond the inner edge in
  one of the next three candles. The band is knowable only after both the departure
  and the two-bar pivot confirmation. The forming candle never confirms it.
- Every later completed close, including pre-confirmation bars, is checked. Any
  close below support's outer low or above resistance's outer high retires that
  source permanently while in the scan. Wick-only sweeps and subsequent retests
  do not retire it; no touch-count limit or automatic role flip is imposed.
- Candidate origins span the latest 2,000 completed candles, plus at least 50
  older candles (or ATR period + 2) for context. Actual shorter broker history is
  handled by the existing loaded-candle display and retry mechanism. Shared
  timeframe/symbol cache handling remains. No shorter independent data fetch.

These are explicit heuristic thresholds, not statistically calibrated claims of
prediction accuracy. Confirmation is delayed; a still-forming reversal is absent.

Integration: REJECTION provenance appears on the existing chart zones/tooltips.
Surviving sources merge into planZones; chart and recommendation use that same
union. Merged bands can be wider than an individual hand-drawn rectangle. A band
may remain through another source after REJECTION retires. Independent older
active support/resistance remains eligible with no new display/detection cutoff.
The optional BUY baseline uses nearest support lower edge minus 0.5 closed ATR;
SELL uses nearest resistance upper edge plus spread plus 0.5 closed ATR. Existing
outward tick rounding applies only to that recommendation. BUY/SELL seeds an
editable review; subsequent edits and confirmation never reseed the chosen SL.
All manual-entry checks, initial 2R, acknowledgement and 25%/50% locks remain.
Research/replay remains optional and cannot authorize or veto manual trading.

Validation: 40 deterministic/mirrored/random EA-vs-Python fixture cases, including
an intact origin exactly 2,000 candles back, retirement after a break, delayed
confirmation, compact bases, wick sweeps and unavailable/invalid data. The actual
EA merge and RecommendedStop functions verify BUY/SELL half-ATR selection from
this source. Independent manual entry/protection/draft/loss-control suites pass.
Broad Python-suite failures are unchanged with the detector disabled; details
are recorded in build-output (historical evidence removed; regenerate verification). No broker test orders.

Historical notes below are superseded where they describe the older draft flow.

13 October 2026 — Optional half-ATR recommendation and direct manual review (4.61)

Run project-root AutoGuard.exe. Enter your own BUY or SELL SL and click REVIEW:
AutoGuard applies the typed parameters, waits for EA recalculation, then opens
review. Apply Parameters remains available. COPY OPTIONAL SL is only a convenience;
a recommendation is never required. TP is automatic at 2R with no TP recommendation
or separate acceptance. Missing structure/ATR cannot block a valid user SL.
Recommended BUY SL = nearest support lower edge - 0.5 completed-candle ATR.
Recommended SELL SL = nearest resistance upper edge + spread + 0.5 completed-candle ATR.
Only explicit copying adopts a recommendation. Initial user SL stays exact.
Research/replay formulas remain separately configured. Existing 25%/50% protection,
risk cap, acknowledgement, quote/broker/account and two-entry safeguards remain.
Quote waiting now explains snapshot/connection/quote status. No broker test orders.
AutoGuard.zip contains the matching launcher and EA. Tracker remains running.
Older recommendation formulas below are historical and superseded.

# MarketMap reaction zones — AutoGuard 4.45, 9 October 2026

The supplied SRLP MarketMap 1.11 contributes reaction-confirmed demand/support
and supply/resistance to the existing merged chart and manual stop planner.
REACTION labels identify this source. All active price zones remain eligible,
including lower support and older levels; there is no six-zone/ranking cutoff.
The standalone MarketMap EA/indicator is preserved as reference, not attached.

Rules: a pivot needs 3 completed neighbours by default (InpPivotBars), followed
by an 8-completed-candle reaction window with at least 1.25 pivot ATR movement
away. A new extreme during that window rejects the original candidate. Zones
extend from the wick extreme toward the body, bounded to 0.12–0.90 pivot ATR.
Historical ATR is Wilder-smoothed with the selected ATR period (default 14).
Two consecutive closes beyond the outer edge plus 0.07 ATR, or one close at
least 0.80 ATR beyond it, retire the zone. More than five separate post-confirmation
visits exhaust it; contiguous touches count once. All newer completed candles,
including confirmation candles, participate in invalidation. MT5 starts drawing
at the first bar opening after confirmation. No forming OHLC confirms signals.

Scan: 2,000 completed candles plus shared older context, 50 by default. Reaction
warmup registers max(ATR period, pivot depth)+2 in confirmationBars. Python uses
matching context. Partial broker history remains usable and actual loaded history
is shown; history changes retry the scan. Existing symbol/timeframe cache reset
and the shared merged planZones remain. Only surviving source components merge;
AutoGuard deliberately keeps its existing interval union rather than MarketMap's
optional distance merging. Wider unions can widen SL and lower the allowed lots.
Existing EQ/swing liquidity remains; adding duplicate inferred liquidity bands
does not improve certainty and was omitted. These are OHLC zones, not measured orders.

Choose the horizon before reviewing an entry. M1/M5 are possible short-horizon
planning choices; H1/H4/D1 are possible longer-hold choices. These examples are
not tested profitability presets. Match the MT5 chart to the dashboard timeframe.
Higher-timeframe structure/ATR can widen SL and reduce volume. Spread and costs
matter particularly for short trades; financing and gap exposure matter for
longer holds. Do not widen an existing position's stop by changing timeframe.

The standing manual contract is unchanged: BUY SL = nearest valid support lower
edge - 1 completed-candle ATR; SELL SL = nearest resistance upper edge + spread
+ 1 completed-candle ATR. Size rounds down to at most 1% balance planned price
loss; TP is 2R rounded outward. Fresh acknowledgement keeps reviewed SL and only
reduces volume if needed. Opposition is informational. AI/news is optional research
and cannot authorize, veto or modify manual entries. Existing protection is preserved.

General rationale: [CME on position size and logical stop placement](https://www.cmegroup.com/education/courses/trade-and-risk-management/proper-position-size)
and [Fidelity on ATR as volatility](https://www.fidelity.com/learning-center/trading-investing/technical-analysis/technical-indicator-guide/atr).
These sources do not validate MarketMap or establish a universal best timeframe.

Current manual entry/risk behavior is documented in README.txt and AGENTS.md.
Structure is recommendation-only; it cannot veto a valid user stop.

# AutoGuard 4.41 support and resistance

Version 4.41 adds confirmed role reversal for classical pivot zones, enabled by
`InpUseRoleReversal`. Once the pivot's confirmation neighbours are complete, a
close strictly beyond its padded far edge establishes a candidate. A later
completed candle must overlap the zone and close strictly outside it in the new
direction, with a bullish body for new support or bearish body for new resistance.
The break candle cannot confirm its own retest. Wick breaks, price crossing alone,
and doji/rejection candles closing inside the zone do not establish the new role.

A close back through the opposite far edge discards the candidate or retires the
confirmed flip. It is not repeatedly resurrected; a fresh pivot can create a new
candidate. A wick through the edge alone does not retire a pivot or its flipped
role. RETEST badges and sidebar source text identify confirmed flips, with their
retest confirmation time. They merge into the same `planZones` used by chart
overlays and the manual planner, and can therefore change structure-based SL/TP.
Pending candidates do not supply stops or targets.

This applies to classical pivots only. OB, FVG, EQ, liquidity and H&S contributions
retain their existing mitigation rules; their overlapping surviving contributions
remain independently eligible. The current closed-chart ATR still determines pivot
zone padding on each rebuild, including role-reversal checks. This is a deterministic
scan of current history, not a persistent record of historical ATR-width zones.
The shared 2,000 completed candles plus confirmation context is retained. Reversal
uses the same pivot confirmation requirement and needs no additional older candles.
Python dashboard/research defaults match; research may set `execution.role_reversal`
to false. Custom EA settings still require explicit matching research settings.

Manual-only entry, fresh acknowledgement, the minimum 2R floor, risk regime,
spread, margin, broker/account and loss-streak safeguards remain unchanged. No
profitability improvement is established by implementing this classification rule.

See [the current sourced review](README.txt) for strategy comparison,
timeframe handling, SELL Bid-to-Ask translation and the broker-recorded demo-trade audit.
Dashboard and research now share default pivots, SMC, liquidity and H&S shoulders.
Research defaults to 2,000 completed candles plus confirmation context, using the
chosen structure timeframe's closed ATR. Earlier statements below about missing
Python H&S or unchanged research describe older releases and are superseded.
The live planner still uses selected-chart structure; cross-timeframe context remains
a manual review. This is a correctness update without a profitability claim.

## Historical implementation notes (4.22 onward)

Run `AutoGuard.exe` at the project root. `AutoGuard.zip` contains the matching launcher,
compiled EA and source. Reattach the EA on the MT5 chart and verify version 4.22.
Latest active support/resistance on each side use vibrant green/rose shading and
thick solid edges. Other zones confirmed within 80 completed candles use medium
color and thin solid edges. Older zones are muted with dashed edges. Badges show
LATEST / RECENT / PAST; NEAR and S/R ranks refer to price distance. Hover for the
confirmation time and candle age. Merged zones use the newest contributing
confirmation, while retaining the full union of their price boundaries.
The MT5 chart draws all eligible active zones across the scanned history.
`InpZonesPerSide` limits price badges only. The left structure panel shows the
actual loaded closed candles and nearest support/resistance prices, including
levels outside the chart's visible price range. Zoom/scroll to inspect the history.
Zone shading spans the scan; it does not indicate the time a zone was formed.
Intact H&S candidates are now considered throughout the shared history rather than
only the latest 80 candles; their shoulder zones can change stops and targets.
No tracker restart is required for this display update.

The Smart Money upgrade is enabled by default alongside existing pivot and H&S zones.
It builds from up to 2,000 **completed candles of the selected chart timeframe**, plus older
pivot-confirmation context (50 extra candles with default SMC settings).
Switching timeframe resets the cache. BOS/CHoCH describes a close crossing a confirmed
internal or swing pivot. Only the latest break per scale within 80 closed bars is drawn.
The first break is BOS; a subsequent break against that scale's prior bias is CHoCH.

Zone badges identify contributing sources:

| Badge | Support/resistance source | Retirement rule |
| --- | --- | --- |
| OB | Low-extreme candle before a bullish structure break; high-extreme candle before a bearish break | Wick beyond the far edge by default; optional close beyond it |
| EQ | Two consecutive internal pivot lows/highs within 0.1 ATR | Wick beyond the padded far edge |
| FVG | Three-candle gap with a directional middle candle closing beyond the first candle's extreme; gap greater than 0.1 ATR | Full wick fill, including equality at the far edge |

Order-block selection excludes candles with a range at least twice the current chart ATR.
Already invalidated candidates are rejected. A partial FVG fill retains the original
interval. EQ zones receive the existing ATR width padding; OB and FVG use their raw
boundaries. Overlapping zones on the same side merge transitively and retain source
badges. Such unions can widen stops. The planner uses the nearest eligible supporting
zone's far edge plus the existing buffer, and caps targets before opposing structure.
Entries remain manual and all readiness, commission and risk checks still apply.

EA Inputs provide these controls:

- `InpUseSmartMoney`: disable all SMC additions and structure labels.
- `InpSMCOrderBlocks`, `InpSMCEqualLevels`, `InpSMCFairValueGaps`: individual sources.
- `InpSMCCloseMitigation`: use closed prices rather than wicks to retire order blocks.
- `InpSMCInternalBars` (5), `InpSMCSwingBars` (50): strict pivot bars on **each side**.
- `InpSMCEqualATR` (0.1), `InpSMCGapATR` (0.1): ATR-relative equality/gap thresholds.
- `InpShowZones`: hide overlays while retaining planner calculations.

MT5 must supply the history; a shorter available history is used while more data loads.
Existing saved EA Inputs must use `InpZoneLookback=2000` to enable the expanded scan.
The scan is bounded, not the entire market history. An intact old zone remains eligible;
there is no maximum distance or age filter within the available scan.

Pivots are available only after their confirmation bars close. The 50-bar swing scale
needs at least 101 candles. Detection replays the bounded lookback with the latest closed
chart ATR; changing ATR or moving the history window can alter retrospective labels.
This is an adapted descriptive heuristic, not a guarantee of trading performance.

Dashboard sizing includes the same SMC algorithm with default settings and the chosen
structure timeframe. It does not read custom EA Inputs and still lacks the EA's H&S
additions. Dashboard ATR uses its existing simple closed-range calculation; the EA uses
MT5 iATR, so results can differ. Sizing remains a read-only guide. Existing research/replay
strategies are unchanged; this upgrade has not established backtested profitability.

The supplied LuxAlgo Pine source is retained under `third_party/luxalgo/`.
The MQL and Python modules adapt its structure, order-block, equal-level and gap concepts
under the supplied CC BY-NC-SA 4.0 attribution, noncommercial and share-alike terms.
See `THIRD_PARTY_NOTICES.md`. This is not a complete TradingView port: candle coloring,
MTF highs/lows, premium/discount boxes and TradingView alerts are not included.

Validation: 132 Python regression tests, 72 MQL/Python parity cases, 13 existing H&S
geometry checks; EA compiled with zero errors/warnings. Live MT5 chart rendering and
broker execution are not verified by these tests.

Trade permission and target details (4.19):
- BUY requires a support zone entirely below entry; SELL requires resistance entirely above.
- SL is the selected far edge minus/plus 1 ATR. Risk distance includes the full distance
  from entry to that edge, not just the ATR buffer. Entry 100, support bottom 96 and ATR 2
  gives SL 94, risk distance 6, and a minimum 2R target of 112.
- No opposing zone is required: without one, TP uses the configured RR distance.
- When an opposing zone exists, TP uses its near edge, rounded toward entry, provided
  the final target meets the minimum RR. A farther zone can produce more than 2R.
- Entry inside an opposing zone, or an opposing edge too close, blocks with
  INSUFFICIENT_REWARD_SPACE. Missing same-side structure blocks with MISSING_SUPPORT
  or MISSING_RESISTANCE. A distant supporting zone produces wider stops and smaller lots;
  minimum volume can block with POSITION_TOO_SMALL.
- Any invalid zone in the EA planZones array blocks with INVALID_STRUCTURE, including
  zones irrelevant to the requested direction. This existing fail-closed rule is preserved.

## SMC liquidity display (4.26)

Active merged zones with an EQ contribution use violet for buy-side pools and
amber for sell-side pools across shading, edges and labels. Liquidity edges are dotted:
EQH is inferred buy-side liquidity; EQL is inferred sell-side liquidity.
Bold light text identifies each pool as BUY LIQUIDITY (EQH) or SELL LIQUIDITY (EQL).
These identity labels remain visible when InpShowZoneLabels=false.
The labels describe equal-pivot structure, not actual broker order-book volume.
They use the same merged planZones as the manual planner: support can establish
the buy stop basis, resistance the sell stop basis, and opposing structure
constrains the target through the existing reward-space checks.

A wick beyond the original EQ band's far edge consumes that contribution. A
close back beyond the entire band on the original side marks sweep + reclaim.
The newest completed event on each side within 80 bars is displayed for context.
This event is advisory only; it grants no entry permission or standalone signal.
Detection spans the shared 2,000 closed candles plus confirmation context.
The merged zone can remain if another intact structure source overlaps it.



## Liquidity Swings (4.27)

AutoGuard 4.27 - Liquidity Swings [LuxAlgo] - 7 October 2026

Run AutoGuard.exe. AutoGuard.zip contains the matching launcher and EA.
Individual confirmed swing-high/low liquidity pools now join the existing EQH/EQL
pools in the same merged planZones used by MT5 overlays and manual stops/targets.
Default: 14 bars on each side, Wick Extremity, Count filter > 0; both sides on.
InpUseLiquiditySwings is independent of InpUseSmartMoney. Inputs also offer Full
Range, Volume filtering (broker tick volume), threshold and per-side visibility.
Swing pools use the existing violet buy-side / amber sell-side liquidity palette,
SWING identity text, and hover details with delayed touch counts and tick volume.
Merged hover totals sum contributing pools; overlapping volume is not deduplicated.

All signals use completed candles: 2,000 selected-timeframe bars plus older
confirmation context (50 by default; at least twice the liquidity pivot length).
Touches/volume accumulate with the source indicator's pivot-length delay and
strict overlap. A completed CLOSE above a high or below a low retires that swing
contribution; wick sweeps alone do not. Retired contributions are removed before
merging; other intact sources may keep the merged interval active.

Deliberate adaptations: retain ALL older intact pools instead of replacing the
latest side on each new pivot; no lower-timeframe intrabar precision; broker tick
volume rather than TradingView feed volume; no historical dashed broken levels.
Area endpoints and identity lines use merged planner intervals. Zero-height wick
areas are skipped. Detection uses all loaded history; badge limits are visual only.
Manual-only trade entry and existing risk/protection safeguards are preserved.
Dashboard Python planner includes the same default swing pools in the new package.
An already-running tracker is preserved; its planner receives the new code on its
next normal restart. MT5 receives the new EA immediately after installation.



