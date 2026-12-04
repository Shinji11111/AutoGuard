import random
import unittest
from dataclasses import replace

from backtest_engine import Costs, enter, resolve, simulate
from data_loader import Bar, development
from indicators import features
from strategy import Rule
from validate_oos import holm, monte_carlo, shuffle_dd


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.b = Bar(0,100000,100500,99500,100000,6)
        self.rule = Rule(8,"long")

    def test_collisions_and_gaps(self):
        for side in (-1,1):
            p = enter(self.b,6,50,side,self.rule,5000,Costs())
            exit_q, _, _, reason = resolve(p,self.b,6,False)
            self.assertEqual((reason,side*exit_q),("stop",p.stop))
            opening = p.stop-side*50-(6 if side<0 else 0)
            gap = self.b._replace(open=opening)
            q,_,_,reason = resolve(p,gap,6,True)
            self.assertEqual(reason,"gap_stop")
            self.assertEqual(side*q,p.stop-side*50)
            self.assertLessEqual(p.planned,5000*self.rule.risk)

    def test_no_current_prices_in_features(self):
        bars = [self.b._replace(time=i*3600,close=self.b.close+i) for i in range(40)]
        altered = bars[:30]+[b._replace(high=b.high+1000,close=b.close+250) for b in bars[30:]]
        self.assertEqual(features(bars)[30],features(altered)[30])
        self.assertEqual(features(bars[:31])[30],features(bars)[30])

    def test_flat_roundtrip_cost(self):
        bars = [self.b._replace(time=i*3600,high=100030,low=99970) for i in range(40)]
        for side in (-1,1):
            run=simulate(bars,self.rule,signals={20:side})
            t=run.trades[0]
            self.assertEqual(t["time"],bars[20].time)
            self.assertEqual(t["exit_time"],bars[24].time)
            self.assertAlmostEqual(t["pnl"],-(6+2*2+7)*t["lots"])

    def test_holdout_block(self):
        with self.assertRaises(ValueError):
            development("holdout")

    def test_randomization_pipeline_on_synthetic_bars(self):
        rng=random.Random(13)
        bars=[]
        close=100000
        for i in range(24*80):
            op=close
            close=op+rng.randint(-65,65)
            bars.append(Bar(i*3600,op,max(op,close)+20,min(op,close)-20,close,5))
        rule=replace(self.rule,mode="follow",threshold=0.1)
        run=simulate(bars,rule)
        m=monte_carlo(bars,rule,run,10,1)
        self.assertEqual(m["random_entries_min_max"],[len(run.trades)]*2)
        self.assertTrue(all(0<p<=1 for p in m["p_raw"].values()))
        self.assertEqual(holm({"a":.01,"b":.03,"c":.04}),{"a":.03,"b":.06,"c":.06})
        self.assertAlmostEqual(shuffle_dd([.1,-.1]),10.0)


if __name__=="__main__":
    unittest.main()
