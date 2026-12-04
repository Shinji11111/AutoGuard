"""Offline behavioral reference tests + MQL5 source checks. NOT MQL5 compilation."""
from dataclasses import dataclass
from pathlib import Path
import re

BASE = Path(__file__).resolve().parent
EA = (BASE/'SRLP_MarketMap_EA.mq5').read_text()
IND = (BASE/'SRLP_MarketMap_Indicator.mq5').read_text()

def check(expression, message):
    assert expression, message
    print('PASS:',message)

shared_start = '//| SRLP Market Map - deterministic visual structure engine'
def core(s):
    return s[s.index(shared_start):s.index('int OnInit()')]
check(core(EA)==core(IND), 'EA/indicator share byte-identical detection and drawing core')
check('OnTick() { SRLP_Update(); }' in EA and 'OnCalculate(' in IND,
      'Separate event handlers both call the same updated engine')
check(all('OrderSend(' not in s and 'CTrade' not in s for s in (EA,IND)),
      'No trade execution calls in either visualization file')
check('int newest_pivot = InpSwingDepth + 1;' in EA and
      'confirmed_at = i - (int)MathMax(InpSwingDepth, InpReactionBars)' in EA,
      'Pool pivots no longer wait for reaction-zone confirmation')
check('r[confirmed_at - 1].time' in EA and
      'r[p.index - InpSwingDepth - 1].time' in EA and
      'r[merged.formed_index - 1].time' in EA,
      'All three confirmed signals begin only AFTER close of last needed candle')
check('r[j].high > r[i].high' in EA and 'r[j].low < r[i].low' in EA,
      'Post-pivot new extreme rejection implemented both directions')
check('InpInstantBreakATR' in EA and 'displacement >= InpInstantBreakATR * atr[j]' in EA,
      'One-candle strong breakout invalidation implemented')
check('InpMergeDistanceATR      = 0.00' in EA and
      'SRLP_ZoneStillValid(merged, merged.origin_index' in EA,
      'Default no-merge; optional merge recomputes union validity and retests')
check('SRLP_SweepReached' in EA and 'atr[j+1]' in EA and
      'atr[b+1]' in EA and 'atr[p.index+1]' in EA and
      'p.high + InpSweepBufferATR * atr[1]' in EA,
      'Live / historical / pivot sweeps share prior-closed-bar ATR basis')
check('int winner = -1;' in EA and 'best_merge = merged;' in EA and
      'if(!SRLP_ZoneStillValid(merged' in EA and
      'zones[winner] = best_merge;' in EA,
      'Merge candidates are accepted only after validation, allowing fallbacks')
check('InpIntrabarPoolSweeps    = true' in EA and
      'void SRLP_CheckLiveSweeps()' in EA and
      'g_live_pools[k].threshold' in EA,
      'Intrabar sweep removes existing rendered pools without re-running entire history')

@dataclass
class Bar:
    hi:float=10.0
    lo:float=9.0
    close:float=9.5

def alive(kind, z_lo, z_hi, series, pivot, confirmed, max_close_breaks=2,
          close_buffer=.07, instant_break=.8):
    consecutive = 0
    touches = 0
    touching = False
    for j in range(pivot-1,0,-1):
        bar=series[j]
        beyond=(bar.close>z_hi+close_buffer if kind==1
                else bar.close<z_lo-close_buffer)
        displacement=(bar.close-z_hi if kind==1 else z_lo-bar.close)
        if instant_break and displacement>=instant_break:return False,touches
        consecutive=consecutive+1 if beyond else 0
        if consecutive>=max_close_breaks:return False,touches
        if j<confirmed:
            intersects=bar.hi>=z_lo and bar.lo<=z_hi
            if intersects and not touching:touches+=1
            touching=intersects
    return True,touches

s=[Bar() for _ in range(25)]
s[0]=Bar(hi=200,lo=1,close=200)
check(alive(1,10,11,s,20,12)[0], 'Unclosed forming candle does not break zone')
s[7]=Bar(hi=12,lo=10.3,close=11.1)
check(alive(1,10,11,s,20,12)[0], 'One weak break does not destroy 2-close zone')
s[6]=Bar(hi=12,lo=10.3,close=11.2)
check(not alive(1,10,11,s,20,12)[0], 'Two ordinary consecutive closes break supply')
s[6]=Bar()
s[7]=Bar(hi=14,lo=10.3,close=12.1)
check(not alive(1,10,11,s,20,12)[0], 'One >=0.8 ATR close breaks supply')
s[7]=Bar()
s[8]=Bar(hi=10.0,lo=7.0,close=8.0)
check(not alive(-1,9,10,s,20,12)[0], 'One strong close below far edge breaks demand')
s=[Bar() for _ in range(25)]
s[0]=Bar(hi=200,lo=1,close=200)

# Simulate series indices, confirming next bar is the first knowable start.
i=9; depth=3; reaction=8
zone_confirmed=i-max(depth,reaction)
check(zone_confirmed==1 and zone_confirmed-1==0,
      'Supply/demand with reaction 8 only knowable at opening of current bar')
i=4
check(i-depth==1 and i-depth-1==0,
      'Newest depth-3 pivot only becomes knowable at opening of current bar')

# Reaction must not be attributed to the original high if surpassed later.
s = [Bar(hi=7,lo=6,close=6.5) for _ in range(15)]
s[10] = Bar(hi=10,lo=9,close=9.5)
s[6] = Bar(hi=11,lo=8,close=8.5) # later new high after 3-bar swing confirmation
s[4] = Bar(hi=8,lo=5,close=6)
check(any(s[j].hi > s[10].hi for j in range(10-1,10-8-1,-1)),
      'Later higher high in reaction window disqualifies old supply pivot')
s[6] = Bar(hi=8,lo=6,close=7)
check(not any(s[j].hi > s[10].hi for j in range(10-1,10-8-1,-1)),
      'Without new high supply pivot passes extreme-preservation gate')

s = [Bar(hi=0,lo=0,close=0) for _ in range(15)]
s[8]=Bar(hi=103,lo=101,close=102)  # intersects merged union only, not A or B
s[7]=Bar(hi=99,lo=98,close=98.5)
s[6]=Bar(hi=103,lo=101,close=102)
_, union_retests = alive(1,100,104,s,12,10, instant_break=0)
_, component_a_retests=alive(1,100,100.9,s,12,10, instant_break=0)
check(union_retests>component_a_retests,
      'Merged-union retests can be greater than one component; never use MathMin')
# Regression: during candle formation only PREVIOUS closed ATR is available.
# The large sweep candle expands its own ATR. Retroactively using that ATR
# can resurrect a pool on the next-bar rebuild, which must not happen.
def swept(side, extreme, observed, previous_atr, buffer=.10):
    return observed > extreme + buffer*previous_atr if side > 0 else observed < extreme - buffer*previous_atr

prior_atr = 1.0
sweep_bar_atr = 2.0
check(swept(1, 100., 100.15, prior_atr), 'Live BSL wick crosses known 100.10 threshold')
check(not swept(1, 100., 100.15, sweep_bar_atr), 'Regression reproduced: post-sweep ATR would miss BSL')
check(swept(1, 100., 100.15, prior_atr), 'Historical BSL rebuild must use pre-sweep ATR')
check(swept(-1, 100., 99.85, prior_atr), 'Live SSL wick crosses known 99.90 threshold')
check(not swept(-1, 100., 99.85, sweep_bar_atr), 'Regression reproduced: post-sweep ATR would miss SSL')
check(swept(-1, 100., 99.85, prior_atr), 'Historical SSL rebuild must use pre-sweep ATR')
check(not swept(1, 100., 100.10, prior_atr), 'Exact BSL threshold equality is not a sweep')
check(not swept(-1, 100., 99.90, prior_atr), 'Exact SSL threshold equality is not a sweep')

# Algorithmic bounds for all history-dependent indices used by liquidity.
# b > p.index, p.index >= depth + 1 -> b+1 inside buffer.
# newest_index starts <= oldest_pivot = n - max(period,depth) - 2;
# hence p.index+1 < n, and j <= newest_index-1 -> j+1 < n.
for n in (100, 1200, 10000):
    for depth in (1, 3, 20):
        newest_pivot = depth + 1
        oldest_pivot = n-max(14, depth)-2
        if newest_pivot>oldest_pivot: continue
        check(all(0 < i+1 < n for i in (newest_pivot, oldest_pivot)),
              f'Pre-pivot ATR index in range, n={n}, depth={depth}')

print('All offline reference/source tests passed; MT5 compilation/backtest not performed.')
