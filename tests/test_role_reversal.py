import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'/'tracker'))
from structure import build, role_reversal_bar, role_reversals


def scenario(support=False):
    bars = [dict(open=100.,close=100.,low=99.,high=101.) for _ in range(2050)]
    bars[50]['high'] = 110.
    bars[-2] = dict(open=100.,close=112.,low=99.,high=113.)
    bars[-1] = dict(open=110.5,close=112.,low=110.,high=113.)
    if support:
        bars = [dict(open=220-b['open'],close=220-b['close'],low=220-b['high'],high=220-b['low']) for b in bars]
    return bars


def parity_cases():
    cases = []
    for support in (False, True):
        b = scenario(support)
        for end in (2048,2049,2050):
            cases.append(dict(bars=b[:end],pivot_bar=50,pivot=3,low=109.75,high=110.25,was_support=support))
        for price in (109.,110.,111.):
            changed = b + [dict(open=110.,close=price,low=108.,high=113.)]
            cases.append(dict(bars=changed,pivot_bar=50,pivot=3,low=109.75,high=110.25,was_support=support))
    rng = random.Random(441)
    for _ in range(200):
        b = []
        for i in range(80):
            op,cl = rng.uniform(95,105),rng.uniform(95,105)
            b.append(dict(open=op,close=cl,low=min(op,cl)-rng.random()*2,high=max(op,cl)+rng.random()*2))
        cases.append(dict(bars=b,pivot_bar=10,pivot=3,low=99.,high=101.,was_support=rng.choice([True,False])))
    for case in cases:
        case['expected'] = role_reversal_bar(**case)
    return cases


class RoleReversalTests(unittest.TestCase):
    def test_both_roles_boundary_break_retest_and_retirement(self):
        for was_support in (False, True):
            b = scenario(was_support)
            side = 1 if was_support else 0
            args = dict(atr=1.,width=.25,smart_money=False,liquidity=False,head_shoulders=False)
            original = build(b[:-2],**args)
            self.assertTrue(any(lo<110<hi for lo,hi in original[1-side]))
            broken = build(b[:-1],**args)
            self.assertFalse(any(lo<110<hi for lo,hi in broken[0]+broken[1]))
            flipped = build(b,**args)
            self.assertTrue(any(lo<110<hi for lo,hi in flipped[side]))
            self.assertFalse(any(lo<110<hi for lo,hi in flipped[1-side]))
            self.assertFalse(any(lo<110<hi for lo,hi in build(b,role_reversal=False,**args)[side]))
            b.append(dict(open=110.,close=112. if was_support else 108.,high=113.,low=107.))
            self.assertFalse(any(lo<110<hi for lo,hi in build(b,**args)[side]))

    def test_failed_candidate_cannot_resurrect(self):
        b = scenario()
        b.insert(-1,dict(open=112.,close=109.,low=108.,high=113.))
        self.assertIsNone(role_reversal_bar(b,50,3,109.75,110.25,False))

    def test_break_candle_is_not_retest_and_retest_needs_rejection(self):
        b = scenario()
        self.assertIsNone(role_reversal_bar(b[:-1],50,3,109.75,110.25,False))
        b[-1]['open'] = 112.5
        self.assertIsNone(role_reversal_bar(b,50,3,109.75,110.25,False))
        b[-1].update(open=111.,low=111.)
        self.assertIsNone(role_reversal_bar(b,50,3,109.75,110.25,False))

    def test_wick_break_and_unconfirmed_pivot_do_not_qualify(self):
        b = scenario()
        b[-2]['close'] = 110.
        self.assertIsNone(role_reversal_bar(b,50,3,109.75,110.25,False))
        self.assertEqual(role_reversals(b[:53],.25),[])

    def test_confirmation_time_and_future_independence(self):
        b = scenario()
        found = role_reversals(b,.25)
        self.assertEqual([z['confirmed'] for z in found if z['low']==109.75],[2049])
        prefix = [dict(c) for c in b[:-1]]
        b[-1].update(close=999.,high=1000.)
        self.assertIsNone(role_reversal_bar(prefix,50,3,109.75,110.25,False))


if __name__ == '__main__':
    if '--fixtures' in sys.argv:
        (ROOT/'build-output'/'role-reversal-fixtures.json').write_text(json.dumps(parity_cases()),encoding='utf-8')
    else:
        unittest.main()
