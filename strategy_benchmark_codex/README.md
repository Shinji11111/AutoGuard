# EURUSD H1 strategy benchmark

**The benchmark failed to establish an edge.** The frozen strategy earned 0.62% over 63 holdout trades. Roughly 23% of matched random-entry runs equaled or exceeded its Sharpe, profit factor or expectancy on the respective test. Validation lost money and the result changed sign under parameter perturbation. The 257-trade sample and the historical drawdown limits passed.

## Performance after costs

| Metric | Training 60% | Validation 20% | Locked OOS 20% | Combined |
|---|---:|---:|---:|---:|
| Closed hourly bars | 11,223 | 3,741 | 3,742 | 18,706 |
| Opening equity, USD | 5,000.00 | 5,058.04 | 5,030.39 | 5,000.00 |
| Closing equity, USD | 5,058.04 | 5,030.39 | 5,061.74 | 5,061.74 |
| Net return | +1.16% | −0.55% | +0.62% | +1.23% |
| Profit factor | 1.077 | 0.881 | 1.114 | 1.049 |
| Win rate | 47.65% | 42.22% | 49.21% | 47.08% |
| Realized average win / average loss | 1.168 | 1.205 | 1.150 | 1.171 |
| Maximum equity drawdown | 3.16% | 2.03% | 2.27% | 3.16% |
| Maximum daily loss | 0.49% | 0.25% | 0.25% | 0.49% |
| Expectancy, net R/trade | +0.0495 | −0.0671 | +0.0418 | +0.0272 |
| Annualized daily Sharpe | 0.288 | −0.465 | 0.463 | 0.194 |
| Closed trades | 149 | 45 | 63 | 257 |

Training covers 2023-11-24 05:00 through 2025-09-16 09:00. Validation covers 2025-09-16 10:00 through 2026-04-24 04:00. The holdout covers 2026-04-24 05:00 through 2026-11-30 02:00. These are bar opening times on the stored timestamp axis. The supplied JSON contained 18,708 bars. Two trailing rows failed the conservative requirement that opening timestamp plus 3,600 seconds be at or before the export save timestamp. The export does not establish how its clock maps to London, New York or a prop firm's reset clock.

## Trading thesis and frozen rule

The hypothesis was that a sufficiently large four-hour directional move around midday on this feed would continue for several hours. Training selected the opening hour and momentum direction. Validation selected the bracket and holding period. The earlier, rejected family and both search procedures are documented in [the frozen protocol](PROTOCOL.md).

1. Express bid OHLC in integer points of 0.00001 USD per EUR. For each closed bar j, define true range TR(j) = max(H(j) − L(j), |H(j) − C(j−1)|, |L(j) − C(j−1)|).
2. At the close of bar t compute A(t) = [TR(t) + … + TR(t−15)] / 16 and I(t) = [C(t) − C(t−4)] / A(t). Require A(t) > 0. Each partition starts cold and needs 17 completed historical bars.
3. Enter at the next available open only if that open is exactly one hour after bar t's open, its encoded hour is 12, and |I(t)| ≥ 1.5. Go long for positive I(t) and short for negative I(t). Keep at most one position with one possible entry per date. There is no averaging, pyramiding, trailing or re-entry.
4. Let s = +1 for a buy and −1 for a sell, and let E be the cost-adjusted entry fill in points. Set D = ceil(2A(t)), SL = E − sD, and TP = E + s × ceil(1.75D). Reject a bracket if D is at most the executable spread plus entry slippage. Close at the first observed open at or after six elapsed hours if neither barrier has closed the position.
5. Let B be flat account equity before entry. A stopped lot is budgeted at K = (D + 2) × $1 + $7. With $1,091.61 margin per lot, volume is floor[100 × min(0.0025B/K, B/(1,091.61 + K), 20)] / 100 lots. Skip volumes below 0.01. Planned R in dollars equals volume × K. The planned cap is 0.25% of equity. The largest observed planned risk was 0.2497%. A gap through a stop produced the largest realized trade loss, 0.4475% of equity.

## Fill and risk accounting

The simulation treats the supplied OHLC as bid prices. For bar i it models ask OHLC by adding max(6, recorded spread on bar i−1) points. Lagging the spread avoids using a completed bar's spread at its own opening. Six points (0.6 pip) is the assumed minimum. Entries and exits each incur two points (0.2 pip) of adverse slippage. Commission is $7 round turn per standard lot. Commission and slippage are modeling assumptions. The supplied broker snapshot provides the tick value, volume constraints and margin. Historical spreads within each hour, historical margin changes, financing and actual fills are unavailable. One trade crossed an encoded date during a data gap, so any applicable overnight financing would affect its P&L.

Longs enter at ask and exit at bid. Shorts enter at bid and exit at ask. Stops gapped at the open fill at the adverse opening quote. Favorable target gaps receive the target price. Both then incur exit slippage. Opening breaches take precedence over time exits. If the open is inside the bracket and both barriers are reachable during the bar, the stop wins. Each partition ends flat at its last open. Missing hours have no interpolated prices.

Profit factor is gross winning dollars divided by absolute gross losing dollars after all modeled costs. Win rate counts strictly positive trades. Realized R:R divides mean winning dollars by mean absolute losing dollars. Expectancy averages net trade P&L / planned R. Sharpe uses zero cash rate and √252 times the mean divided by the sample standard deviation of close-to-close equity returns on observed feed dates, including flat dates.

Drawdown uses marked equity while positions are open, with full round-trip cost reserved. The engine uses the permitted favorable and adverse extrema in a conservative order, limits extrema at the bracket and includes gaps. This gives an OHLC drawdown envelope. Daily loss is the greatest decline from the previous observed day-end equity (initial equity on day one) to an intraday mark. The combined drawdown carries peaks across partition boundaries and the daily calculation merges dates that span a split.

## Monte Carlo on the locked holdout

| Statistic | Observed OOS | Random-entry median | Random-entry 95th percentile | One-sided p | Holm-adjusted p |
|---|---:|---:|---:|---:|---:|
| Daily Sharpe | 0.463 | −0.559 | 1.445 | 0.233 | 0.689 |
| Profit factor | 1.114 | 0.879 | 1.397 | 0.230 | 0.689 |
| Expectancy, R | +0.0418 | −0.0516 | +0.1274 | 0.230 | 0.689 |

All 1,000 random-entry runs executed exactly 63 trades. They preserved trade dates, total long/short counts, costs, exit logic and sizing. The null randomized the hour within the prespecified 01–14 window and shuffled sides across dates. This tests the timing and direction decision conditional on activity dates. Each p-value counts ties and uses the finite-simulation correction. [Phipson and Smyth](https://pubmed.ncbi.nlm.nih.gov/21044043/)

A separate 1,000 order shuffles gave median closed-equity drawdown of 1.45%, a 95th percentile of 2.25%, and a worst draw of 3.16%. Actual OOS closed-equity drawdown was 1.97%. None of the shuffled paths reached 8%. Reordering fixed fractional trade outcomes tests sequence risk. It preserves the underlying collection of trades, so the evidence about entry skill comes from the random-entry experiment.

## Validation sensitivity

Expectancies below use independent $5,000 validation starts. Integer hours and bar lookbacks round to the nearest supported value. The nominal validation expectancy was −0.0671R.

| Parameter | −15% setting | Expectancy, R | +15% setting | Expectancy, R |
|---|---:|---:|---:|---:|
| Entry hour | 10 | +0.2276 | 14 | −0.0446 |
| ATR length | 14 | −0.0600 | 18 | −0.0950 |
| Stop multiplier | 1.70 | −0.1307 | 2.30 | −0.1005 |
| Target multiple | 1.4875 | −0.0885 | 2.0125 | −0.0819 |
| Holding hours | 5 | −0.0870 | 7 | −0.1617 |
| Equity risk | 0.2125% | −0.0671 | 0.2875% | −0.0671 |
| Impulse length | 3 | +0.0295 | 5 | −0.0360 |
| Minimum impulse magnitude | 1.275 | +0.0082 | 1.725 | −0.1451 |
| All eight together | lower settings | +0.1462 | higher settings | −0.1294 |

The joint lower setting returned +0.58% on 25 trades. The joint higher setting returned −1.85% on 55. Doubling the spread floor, commission and slippage returned −1.84% with −0.1811R expectancy. These variations failed the frozen robustness criterion. No parameter was changed after the observed holdout run.

## Reproduction and MT5 verification

Python uses only the standard library. From this directory run `python -m unittest -v` for synthetic execution checks. The completed results are in [benchmark.json](results/benchmark.json), the [trade ledger](results/trades.csv), and the [development and sensitivity log](results/development.json). Ledger prices are integer points, times are epoch seconds, P&L is USD, and fractional risk and returns are decimal fractions.

The historical workflow was `python data_loader.py "<supplied JSON>"`, then `python develop.py fit`, `python develop.py freeze`, and `python validate_oos.py`. The distributed project already contains the normalized partitions, fingerprints, freeze record and consumption receipt. The evaluator refuses a repeat. In an independent clean-source reproduction, fitting recreates the **final** research family. The first family's historical search record is supplied separately. A reproduction using already disclosed results has no new blind-test status.

The standalone [MQL5 EA](SessionBenchmark.mq5) and compiled [EX5](SessionBenchmark.ex5) use native Strategy Tester orders and reject initialization outside the tester. MetaEditor compiled the EA with zero errors and zero warnings. Native MT5 performance has not been measured here. For independent verification, place the EA in a separate MT5 installation's Experts folder, select EURUSD H1 with the same broker clock, use a USD 5,000 deposit and real ticks, and include 2023-11-24 through 2026-11-30. Leave `UseExportPartitions=true` for the recorded warmups and boundaries. Configure the tester's commission, margin and execution assumptions for the contract. Start the full test on or before the first bar. Independent segment tests need the opening equity given in the performance table.

The EA uses actual tester bid/ask, tick order, margin and available fills. The EA input for commission and slippage reserves costs in position sizing. Tester settings determine actual charges and fills. Native test returns can differ from the Python spread floor, adverse fills, and stop-first collision rule. Compare entry timestamps, direction and bracket distances first, then reconcile the fills.
