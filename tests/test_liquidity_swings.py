import json
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/tracker'))
from liquidity_swings import build
from tradeplan import levels, merged, Rules


def candle(o=100, h=101, l=99, c=100, v=10):
    return dict(open=o, high=h, low=l, close=c, tick_volume=v)


BOUNDARY = [candle() for _ in range(35)] + [candle(h=110)] + [candle(h=105) for _ in range(2014)]


class LiquidityTests(unittest.TestCase):
    def test_boundary_pool_and_close_retirement(self):
        z = build(BOUNDARY, show_low=False)
        self.assertEqual(len(z), 1)
        self.assertEqual((z[0]['low'], z[0]['high'], z[0]['formedBar']), (100, 110, 2000))
        self.assertEqual(z[0]['touches'], 2000)
        self.assertEqual(z[0]['volume'], 20000)
        self.assertEqual(build(BOUNDARY+[candle(h=112, c=111)], show_low=False), [])
        self.assertTrue(build(BOUNDARY+[candle(h=112, c=100)], show_low=False))
        self.assertTrue(build(BOUNDARY+[candle(h=112, c=110)], show_low=False))

    def test_lower_pool_retirement(self):
        reflected = [candle(200-r['open'], 200-r['low'], 200-r['high'], 200-r['close'], r['tick_volume']) for r in BOUNDARY]
        z = build(reflected, show_high=False)
        self.assertEqual((z[0]['low'], z[0]['high'], z[0]['support']), (90, 100, True))
        self.assertEqual(build(reflected+[candle(l=88, c=89)], show_high=False), [])

    def test_confirmation_and_delayed_filter(self):
        bars = [candle(), candle(h=110), candle(h=105), candle(h=105)]
        self.assertEqual(build(bars[:3], length=1, show_low=False), [])
        z = build(bars, length=1, show_low=False)
        self.assertEqual((z[0]['touches'], z[0]['volume']), (1, 10))
        self.assertEqual(build(bars, length=1, show_low=False, threshold=1), [])
        self.assertEqual(build(bars, length=1, show_low=False, volume_filter=True, threshold=10), [])
        self.assertTrue(build(bars, length=1, show_low=False, volume_filter=True, threshold=9))
        self.assertEqual(build(bars, length=1, show_high=False, show_low=False), [])

    def test_ranges_and_older_pools(self):
        bars = [candle(), candle(h=110), candle(h=105), candle(h=105), candle(h=108), candle(h=105), candle(h=105)]
        z = build(bars, length=1, show_low=False)
        self.assertEqual([x['high'] for x in z], [110, 108])
        full = build(bars, length=1, show_low=False, full_range=True)
        self.assertTrue(all(x['low'] == 99 for x in full))
        # Zero-height wick areas are ignored, never widened artificially.
        self.assertEqual(build([candle(), candle(h=110,c=110), candle(), candle()], length=1, show_low=False), [])

    def test_planner_uses_swing_far_edge(self):
        reflected = [candle(200-r['open'], 200-r['low'], 200-r['high'], 200-r['close']) for r in BOUNDARY]
        support = merged([(z['low'], z['high']) for z in build(reflected, show_high=False)])
        plan = levels(True, 105, 105.1, 2, .01, .01, .1, support, [], Rules())
        self.assertEqual(plan['sl'], 88)

    def test_invalid_settings(self):
        for setting in (dict(length=0), dict(length=501), dict(threshold=-1), dict(threshold=float('nan'))):
            with self.assertRaises(ValueError): build(BOUNDARY, **setting)


def fixtures():
    rng = random.Random(427)
    histories = [BOUNDARY, BOUNDARY+[candle(h=112,c=111)], BOUNDARY+[candle(h=112)],
                 [candle(), candle(h=110), candle(h=105), candle(h=105)],
                 [candle(), candle(h=110), candle(h=110), candle(h=105), candle(h=105)]]
    for _ in range(6):
        bars=[]
        for i in range(120):
            o=rng.uniform(98,102); c=rng.uniform(98,102)
            bars.append(candle(o,max(o,c)+rng.random()*3,min(o,c)-rng.random()*3,c,rng.randrange(100)))
        histories.append(bars)
    cases=[]
    for bars in histories:
        bars = bars[-2050:]
        for length in (1,14):
            for full in (False,True):
                for vf in (False,True):
                    settings=dict(length=length,full_range=full,volume_filter=vf,threshold=5 if vf else 0)
                    cases.append(dict(bars=bars,settings=settings,zones=build(bars,**settings)))
    Path('build-output/swings-parity-fixtures.json').write_text(json.dumps(cases))


if __name__ == '__main__':
    if '--fixtures' in sys.argv: fixtures()
    else: unittest.main()
