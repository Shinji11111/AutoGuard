import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'/'tracker'))
import reaction_zones
import structure
from tradeplan import levels, Rules


def candles(n=200, origin=50, supply=False):
    bars = [dict(open=100.,close=100.,high=101.,low=99.) for _ in range(n)]
    bars[origin] = dict(open=94.,close=95.,high=96.,low=90.)
    if supply:
        bars = [dict(open=200-b['open'],close=200-b['close'],high=200-b['low'],low=200-b['high']) for b in bars]
    return bars


def fixtures():
    out = []
    for supply in (False,True):
        for kind in ('intact','boundary','unconfirmed','new_extreme','decisive','two_closes','one_weak','exhausted'):
            b = candles(2050 if kind=='boundary' else 200,supply=supply)
            if kind=='unconfirmed': b=b[:58]
            if kind=='new_extreme':
                b[55] = dict(open=94.,close=95.,high=96.,low=89.) if not supply else dict(open=106.,close=105.,high=111.,low=104.)
            if kind=='decisive':
                b[-1] = dict(open=100.,close=70.,high=101.,low=69.) if not supply else dict(open=100.,close=130.,high=131.,low=99.)
            if kind in ('two_closes','one_weak'):
                for i in ([-2,-1] if kind=='two_closes' else [-1]):
                    b[i] = dict(open=91.,close=89.6,high=91.1,low=89.5) if not supply else dict(open=109.,close=110.4,high=110.5,low=108.9)
            if kind=='exhausted':
                for i in range(70,82,2):
                    b[i]['high' if supply else 'low'] = 109.5 if supply else 90.5
            out.append(dict(name=f'{supply}-{kind}',bars=b,zones=reaction_zones.build(b)))
    return out


class ReactionTests(unittest.TestCase):
    def test_boundary_and_both_break_directions(self):
        for supply in (False,True):
            b=candles(2050,supply=supply)
            found=reaction_zones.build(b)
            self.assertEqual(len(found),1)
            self.assertEqual(found[0]['support'],not supply)
            self.assertEqual(found[0]['high' if supply else 'low'],110 if supply else 90)
            b[-1]=dict(open=100.,high=131.,low=99.,close=130.) if supply else dict(open=100.,high=101.,low=69.,close=70.)
            self.assertEqual(reaction_zones.build(b),[])

    def test_confirmation_retirement_and_exhaustion(self):
        for case in fixtures():
            if any(case['name'].endswith(x) for x in ('intact','boundary','one_weak')):
                self.assertEqual(len(case['zones']),1,case['name'])
            elif not any(case['name'].endswith(x) for x in ('new_extreme','exhausted')):
                self.assertEqual(case['zones'],[],case['name'])
            else:
                self.assertFalse(any(z['confirmed']==58 for z in case['zones']),case['name'])

    def test_contiguous_retests_are_one_visit(self):
        b=candles()
        for i in range(80,100):b[i]['low']=90.5
        z=reaction_zones.build(b)
        original=[x for x in z if x['confirmed']==58]
        self.assertEqual(len(original),1)
        self.assertEqual(original[0]['retests'],1)

    def test_shared_planner_uses_new_zones_for_sl(self):
        for supply in (False,True):
            b=candles(supply=supply)
            with patch('tradeplan.zones',return_value=([],[])):
                support,resistance=structure.build(b,2.,.5,smart_money=False,liquidity=False,head_shoulders=False,role_reversal=False)
            p=levels(not supply,100.,100.1,2.,.01,.01,0.,support,resistance,Rules(advisory=True))
            self.assertAlmostEqual(p['sl'],111.1 if supply else 89.)
            self.assertAlmostEqual(p['rr'],2.)
            with patch('tradeplan.zones',return_value=([],[])):
                self.assertEqual(structure.build(b,2.,.5,smart_money=False,liquidity=False,head_shoulders=False,role_reversal=False,reaction_zones=False),([],[]))

    def test_future_candle_cannot_change_prior_snapshot(self):
        b=candles(); prior=copy.deepcopy(b[:59]); before=reaction_zones.build(prior)
        b[59]=dict(open=100.,close=70.,high=101.,low=69.)
        self.assertEqual(reaction_zones.build(b[:59]),before)
        self.assertEqual(reaction_zones.build(b[:60]),[])


if __name__=='__main__':
    if '--fixtures' in sys.argv:
        (ROOT/'build-output'/'reaction-fixtures.json').write_text(json.dumps(fixtures()))
    else:
        unittest.main()
