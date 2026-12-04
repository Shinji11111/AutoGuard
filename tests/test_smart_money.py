import json
import random
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'/'tracker'))
from smart_money import build, OB, EQ, FVG
from tradeplan import merged, levels, Rules


def candle(o, h, l, c):
    return dict(open=o, high=h, low=l, close=c)


GAP = [candle(100, 101, 99, 100), candle(100, 104, 100, 103), candle(103, 105, 102, 104)]
BREAK = [candle(99,100,98,99), candle(100,102,99,101), candle(100,101,98,99),
         candle(100,104,99,103), candle(101,102,99,100), candle(99,100,96,97)]
EQUAL = [candle(99,100,98,99), candle(100,102,99,101), candle(100,101,98,99),
         candle(100,102.05,99,101), candle(100,101,98,99)]
BOUNDARY_EQ = [candle(100,101,98,100) for _ in range(2050)]
for p in (41,52):
    BOUNDARY_EQ[p] = candle(100,102,99,101)


class SmartMoneyTests(unittest.TestCase):
    def test_gap_and_partial_fill(self):
        z, _ = build(GAP, 5, .25)
        self.assertEqual(z, [dict(low=101, high=102, support=True, source=FVG)])
        self.assertTrue(build(GAP+[candle(103,104,101.5,103)],5,.25)[0])
        self.assertFalse(build(GAP+[candle(102,103,101,102)],5,.25)[0])

    def test_gap_threshold_and_displacement(self):
        self.assertFalse(build(GAP, 10, .25)[0])  # strict threshold equality
        bars = GAP.copy(); bars[1] = candle(103,104,100,103)
        self.assertFalse(build(bars,5,.25)[0])

    def test_break_and_reversal(self):
        z, events = build(BREAK,5,.25,internal=1,swing=2,gaps=False)
        internal = [e for e in events if e['tier']==0]
        self.assertTrue(internal[0]['bullish']); self.assertFalse(internal[0]['change'])
        self.assertFalse(internal[-1]['bullish']); self.assertTrue(internal[-1]['change'])
        self.assertTrue(any(x['source']==OB and not x['support'] for x in z))

    def test_block_wick_vs_close(self):
        bars = BREAK[:4]+[candle(100,103,97,100)]
        wick, _ = build(bars,5,.25,internal=1,swing=2,gaps=False,equal_levels=False)
        close, _ = build(bars,5,.25,internal=1,swing=2,gaps=False,equal_levels=False,close_mitigation=True)
        self.assertFalse(any(z['support'] for z in wick))
        self.assertTrue(any(z['support'] for z in close))

    def test_equal_levels_retire(self):
        z, _ = build(EQUAL,5,.25,internal=1,swing=2,gaps=False,order_blocks=False)
        self.assertTrue(any(x['source']==EQ and not x['support'] for x in z))
        z, _ = build(EQUAL+[candle(102,103,100,102)],5,.25,internal=1,swing=2,gaps=False,order_blocks=False)
        self.assertFalse(any(x['source']==EQ and not x['support'] for x in z))

    def test_features_disabled_and_insufficient_history(self):
        self.assertEqual(build(BREAK,5,.25,order_blocks=False,equal_levels=False,gaps=False)[0], [])
        self.assertEqual(build(GAP[:2],5,.25), ([], []))

    def test_liquidity_boundary_and_sweep_reclaim(self):
        settings = dict(order_blocks=False, gaps=False)
        z, _ = build(BOUNDARY_EQ,5,.25,**settings)
        self.assertEqual(z, [dict(low=101.75, high=102.25, support=False, source=EQ)])
        # Confirmed 1,992 completed candles back, intact across all newer bars.
        taken = BOUNDARY_EQ + [candle(100,103,99,100)]
        z, e = build(taken,5,.25,**settings)
        self.assertEqual(z, [])
        sweeps = [x for x in e if x['tier']==2]
        self.assertEqual(len(sweeps),1)
        self.assertEqual((sweeps[0]['bar'],sweeps[0]['level'],sweeps[0]['bullish']), (0,102.25,False))
        # A later candle cannot relabel an already consumed pool as a new sweep.
        self.assertEqual(len([x for x in build(taken+[candle(100,104,99,100)],5,.25,**settings)[1] if x['tier']==2]),1)

    def test_sweep_requires_full_reclaim_and_both_sides(self):
        for close in (102.,103.):
            z, e = build(BOUNDARY_EQ+[candle(102,103,99,close)],5,.25,order_blocks=False,gaps=False)
            self.assertEqual(z, [])
            self.assertFalse(any(x['tier']==2 for x in e))
        reflected = [candle(200-b['open'],200-b['low'],200-b['high'],200-b['close']) for b in BOUNDARY_EQ]
        z, e = build(reflected+[candle(100,101,97,100)],5,.25,order_blocks=False,gaps=False)
        self.assertEqual(z, [])
        self.assertTrue(any(x['tier']==2 and x['bullish'] and x['level']==97.75 for x in e))
        # Touching the far edge does not consume an EQ pool or create a sweep.
        z, e = build(BOUNDARY_EQ+[candle(100,102.25,99,100)],5,.25,order_blocks=False,gaps=False)
        self.assertTrue(z)
        self.assertFalse(any(x['tier']==2 for x in e))

    def test_prefix_does_not_see_future(self):
        self.assertEqual(build(BREAK[:3],5,.25,internal=1,swing=2,gaps=False)[1], [])
        events = build(BREAK[:4],5,.25,internal=1,swing=2,gaps=False)[1]
        self.assertEqual(len(events), 1)

    def test_price_reflection(self):
        for bars in (GAP, BREAK, EQUAL):
            reflected = [candle(200-b['open'],200-b['low'],200-b['high'],200-b['close']) for b in bars]
            z, events = build(bars,5,.25,internal=1,swing=2)
            rz, revents = build(reflected,5,.25,internal=1,swing=2)
            expected = sorted((200-x['high'],200-x['low'],not x['support'],x['source']) for x in z)
            self.assertEqual(expected, sorted((x['low'],x['high'],x['support'],x['source']) for x in rz))
            self.assertEqual([(x['change'],not x['bullish']) for x in events], [(x['change'],x['bullish']) for x in revents])

    def test_planner_uses_smc_far_edge(self):
        z, _ = build(GAP,5,.25)
        support = merged([(90,91)]+[(x['low'],x['high']) for x in z if x['support']])
        plan = levels(True,104,104.1,5,.01,.01,.1,support,[],Rules(commission=0))
        self.assertEqual(plan['structure'], (101,102))
        self.assertAlmostEqual(plan['sl'],96.)

    def test_invalid_data(self):
        with self.assertRaises(ValueError): build(GAP,0,.25)
        with self.assertRaises(ValueError): build([candle(100,99,98,100)],5,.25)


def parity_fixtures():
    rng = random.Random(413)
    cases = []
    histories = [GAP, BREAK, EQUAL, BOUNDARY_EQ,
                 BOUNDARY_EQ+[candle(100,103,99,100)],
                 BOUNDARY_EQ+[candle(102,103,99,103)],
                 [candle(200-b['open'],200-b['low'],200-b['high'],200-b['close']) for b in BOUNDARY_EQ]+[candle(100,101,97,100)]]
    for _ in range(15):
        price = 100.; bars = []
        for i in range(180):
            o = price+rng.uniform(-1,1); price = o+rng.uniform(-2,2)
            bars.append(candle(o,max(o,price)+rng.random(),min(o,price)-rng.random(),price))
        histories.append(bars)
    for bars in histories:
        for close in (False, True):
            for enabled in (True, False):
                settings = dict(internal=1, swing=5, equal_atr=.1, gap_atr=.1,
                                order_blocks=enabled, equal_levels=enabled, gaps=enabled, close_mitigation=close)
                z, e = build(bars,5,.25,**settings)
                cases.append(dict(bars=bars, atr=5, width=.25, settings=settings, zones=z, breaks=e))
    Path('build-output/smc-parity-fixtures.json').write_text(json.dumps(cases))


if __name__ == '__main__':
    if '--fixtures' in sys.argv: parity_fixtures()
    else: unittest.main()
