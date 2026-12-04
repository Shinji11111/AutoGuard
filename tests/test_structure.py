import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'/'tracker'))
import structure
import execution
from test_execution import bars, options
from tradeplan import Rules, levels, PlanError


class StructureTests(unittest.TestCase):
    def test_default_history_and_selected_timeframe(self):
        for frame, seconds in [('M1',60),('M5',300),('M15',900),('M30',1800),('H1',3600),('H4',14400),('D1',86400)]:
            p,_=execution.config(dict(options(),signal_timeframe=frame))
            self.assertEqual(p['zone_lookback'],2000)
            self.assertEqual(p['zone_seconds'],seconds)
            self.assertTrue(p['smart_money'] and p['liquidity'] and p['head_shoulders'])

    def test_context_retains_boundary_pivot_and_retires_after_break(self):
        b=bars(2100)
        for candle in b:
            candle.update(high=101.,low=99.,close=100.)
        b[50].update(low=90.,high=110.)
        p,s=execution.config(options())
        p.update(smart_money=False,liquidity=False,head_shoulders=False)
        ctx=execution.Context(b,p,s)
        support,resistance=ctx.get(2050)[2]
        self.assertTrue(any(lo<90<hi for lo,hi in support))
        self.assertTrue(any(lo<110<hi for lo,hi in resistance))
        b[2050].update(open=100.,close=89.,low=88.,high=111.)
        support,_=execution.Context(b,p,s).get(2051)[2]
        self.assertFalse(any(lo<90<hi for lo,hi in support))

    def test_higher_timeframe_stop_uses_closed_zone_atr(self):
        b=bars(200)
        for i,c in enumerate(b):
            price=100+(i%5)*2
            c.update(open=price,close=price,high=price+.2,low=price-.2)
        p,s=execution.config(options());p['zone_seconds']=300
        ctx=execution.Context(b,p,s)
        atr=ctx.get(150)[0]
        self.assertEqual(atr,ctx.zone_atr[29])
        self.assertNotAlmostEqual(atr,ctx.atr[149])
        b[150].update(high=999,low=1,close=800)
        self.assertEqual(atr,execution.Context(b,p,s).get(150)[0])

    def test_shared_sources_are_merged(self):
        with patch('tradeplan.zones',return_value=([(90.,91.)],[])), \
             patch('smart_money.build',return_value=([dict(low=90.5,high=92.,support=True)],[])), \
             patch('liquidity_swings.build',return_value=[dict(low=110.,high=111.,support=False)]), \
             patch('structure.shoulders',return_value=[dict(low=109.,high=110.,support=False)]):
            self.assertEqual(structure.build(bars(100),1.,.25), ([(90.,92.)],[(109.,111.)]))

    def test_sell_bid_zones_translate_to_ask_without_double_spread(self):
        p=levels(False,100.,100.1,1.,.01,.01,0.,[(80.,81.)],[(102.,103.)],Rules(advisory=True))
        self.assertAlmostEqual(p['sl'],103.6)
        self.assertAlmostEqual(p['tp'],92.8)
        self.assertAlmostEqual(p['distance'],3.6)
        self.assertAlmostEqual(p['structure_quote_offset'],.1)
        self.assertAlmostEqual(p['rr'],2.)
        self.assertAlmostEqual(100.-2*3.6,p['tp'])

    def test_sell_opposition_does_not_veto_two_r_target(self):
        p=levels(False,100.,100.1,1.,.01,.01,0.,[(91.,92.)],[(102.,103.)],Rules(advisory=True))
        self.assertAlmostEqual(p['tp'],92.8)
        self.assertAlmostEqual(p['rr'],2.)

    @staticmethod
    def pattern(inverse=False, boundary=False):
        b=[dict(open=95.,close=95.,high=96.,low=94.) for _ in range(2050 if boundary else 60)]
        # Five alternating strict pivots; shoulder context begins near scan boundary.
        knots=[(0,95.),(10,109.),(18,101.),(26,119.),(34,102.),(42,110.),(50,100.)]
        for (a,x),(end,y) in zip(knots,knots[1:]):
            for i in range(a,end+1):
                c=x+(y-x)*(i-a)/(end-a)
                b[i].update(open=c,close=c,high=c+1,low=c-1)
        for c in b[51:]:c.update(open=100.,close=100.,high=101.,low=99.)
        if inverse:
            b=[dict(open=200-x['open'],close=200-x['close'],high=200-x['low'],low=200-x['high']) for x in b]
        return b

    def test_shoulders_boundary_and_retirement(self):
        for inverse in (False,True):
            b=self.pattern(inverse,True)
            found=structure.shoulders(b,10.,.25)
            self.assertEqual(len(found),2)
            self.assertTrue(all(z['support']==inverse for z in found))
            b[-1].update(open=75 if inverse else 125,close=75 if inverse else 125,
                         low=74 if inverse else 124,high=76 if inverse else 126)
            self.assertEqual(structure.shoulders(b,10.,.25),[])

    def test_newer_pattern_keeps_older_intact_shoulders_at_boundary(self):
        old = self.pattern()
        newer = [{k: v-20 for k,v in c.items()} for c in self.pattern()]
        flat = lambda n,p: [dict(open=p,close=p,high=p+1,low=p-1) for _ in range(n)]
        b = flat(40,95.) + old + flat(40,75.) + newer + flat(1850,80.)
        b[110].update(open=70.,close=70.,high=71.,low=69.)
        found = structure.shoulders(b,10.,.25)
        for edge in (110.,111.,90.,91.):
            self.assertTrue(any(z['low'] < edge < z['high'] and not z['support'] for z in found), edge)
        b[-1].update(open=112.,close=112.,high=113.,low=111.)
        self.assertFalse(any(not z['support'] for z in structure.shoulders(b,10.,.25)))


if __name__=='__main__':unittest.main()
