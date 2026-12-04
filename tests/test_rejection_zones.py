import copy
import json
import random
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'/'tracker'))
import rejection_zones
import structure
from tradeplan import levels, Rules


def candles(n=90, origin=50, supply=False):
    b = [dict(open=100., close=100., high=101., low=99.) for _ in range(n)]
    b[origin] = dict(open=98., close=98.5, high=99., low=97.)
    if supply:
        b = [dict(open=200-c['open'], close=200-c['close'], high=200-c['low'], low=200-c['high']) for c in b]
    return b


def fixtures():
    cases = []
    for supply in (False, True):
        for kind in ('intact', 'boundary', 'outside_history', 'unconfirmed', 'new_extreme',
                     'no_departure', 'body_only', 'broad_wick', 'base', 'wick_sweep',
                     'broken', 'recovered_after_break', 'equal_extreme', 'short_history'):
            b = candles(2050 if kind in ('boundary', 'outside_history') else 90,
                        origin=49 if kind == 'outside_history' else 50)
            if kind == 'unconfirmed': b = b[:52]
            if kind == 'new_extreme': b[52].update(low=96.9)
            if kind == 'no_departure':
                for c in b[51:54]: c.update(open=98., close=98.1, low=97.5, high=98.5)
            if kind == 'body_only': b[50].update(open=97.)
            if kind == 'broad_wick': b[50].update(low=90.)
            if kind == 'base': b[51].update(open=98.2, close=98.4, low=97.2, high=99.)
            if kind == 'equal_extreme': b[51].update(open=98.2, close=98.4, low=97., high=99.)
            if kind == 'wick_sweep': b[-1].update(low=96.5)
            if kind in ('broken', 'recovered_after_break'):
                b[-1 if kind == 'broken' else -2].update(open=98., close=96.9, low=96.8, high=99.)
            if kind == 'short_history': b=b[40:]
            if supply:
                b=[dict(open=200-c['open'], close=200-c['close'], high=200-c['low'], low=200-c['high']) for c in b]
            cases.append(dict(name=f'{supply}-{kind}', bars=b, zones=rejection_zones.build(b)))
    rng=random.Random(13026)
    for k in range(12):
        b=[]; price=100.
        for _ in range(250):
            close=price+rng.uniform(-1,1)
            b.append(dict(open=price,close=close,high=max(price,close)+rng.uniform(0,.8),low=min(price,close)-rng.uniform(0,.8)))
            price=close
        cases.append(dict(name=f'random-{k}',bars=b,zones=rejection_zones.build(b)))
    return cases


class RejectionTests(unittest.TestCase):
    def test_geometry_confirmation_and_retirement(self):
        for case in fixtures():
            if case['name'].startswith('random'): continue
            kind=case['name'].split('-',1)[1]
            original=[z for z in case['zones'] if z['origin']==50]
            if kind in ('intact','boundary','base','equal_extreme','wick_sweep'):
                self.assertEqual(len(original),1,case['name'])
                z=original[0]; supply=case['name'].startswith('True')
                self.assertEqual(z['confirmed'],52)
                self.assertEqual(z['support'],not supply)
                expected=98.2 if kind in ('base','equal_extreme') else 98.
                self.assertAlmostEqual(z['low'],200-expected if supply else 97.)
                self.assertAlmostEqual(z['high'],103. if supply else expected)
            else:
                self.assertEqual(original,[],case['name'])
                if kind in ('outside_history','short_history'):
                    self.assertEqual(case['zones'],[],case['name'])

    def test_latest_confirmed_bar_and_immutable_past(self):
        b=candles(); snapshot=copy.deepcopy(b[:53])
        self.assertEqual(rejection_zones.build(b[:52]),[])
        self.assertEqual(len(rejection_zones.build(snapshot)),1)
        b[53].update(close=96.,low=95.)
        self.assertEqual(rejection_zones.build(b[:53]),rejection_zones.build(snapshot))
        self.assertEqual(rejection_zones.build(b[:54]),[])

    def test_departure_can_confirm_on_third_bar(self):
        b=candles()
        for c in b[51:53]:c.update(open=98.,close=98.1,low=97.7,high=98.5)
        self.assertEqual(rejection_zones.build(b[:53]),[])
        self.assertEqual(rejection_zones.build(b[:54])[0]['confirmed'],53)

    def test_shared_recommendation_and_overlap_union(self):
        for supply in (False,True):
            b=candles(supply=supply)
            flags=dict(smart_money=False,liquidity=False,head_shoulders=False,role_reversal=False,reaction_zones=False)
            with patch('tradeplan.zones',return_value=([],[])):
                support,resistance=structure.build(b,2.,.5,**flags)
                self.assertEqual(structure.build(b,2.,.5,rejection_zones=False,**flags),([],[]))
            self.assertEqual(resistance if supply else support,[(102.,103.)] if supply else [(97.,98.)])
            p=levels(not supply,100.,100.1,2.,.01,.01,0.,support,resistance,Rules(advisory=True))
            self.assertAlmostEqual(p['sl'],104.1 if supply else 96.)  # optional half-ATR baseline
            self.assertAlmostEqual(p['rr'],2.)
        with patch('tradeplan.zones',return_value=([(96.5,97.5)],[])):
            self.assertEqual(structure.build(candles(),2.,.5,**flags)[0],[(96.5,98.)])

    def test_rejects_invalid_data(self):
        for value in (float('nan'),0.,-1.):
            b=candles();b[0]['close']=value
            with self.assertRaises(ValueError): rejection_zones.build(b)


if __name__=='__main__':
    if '--fixtures' in sys.argv:
        (ROOT/'build-output'/'rejection-fixtures.json').write_text(json.dumps(fixtures()))
    else:
        unittest.main()
