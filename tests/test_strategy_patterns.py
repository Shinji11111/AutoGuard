import math
import unittest
from statistics import correlation, linear_regression, pstdev
from test_strategy_indicators import ramp, Series, evaluate
from strategy_maker.patterns.detection import candles, divergences
from strategy_maker.patterns.chart import formations
from strategy_maker.structure.levels import geometry,pivots


def series(rows):
    return Series([dict(b,open=o,high=h,low=l,close=c) for b,(o,h,l,c) in zip(ramp(len(rows)),rows)])


class PatternReferences(unittest.TestCase):
    def test_candlestick_geometry(self):
        cases = {
            'Doji':[(10,12,9,10)],
            'Hammer shape':[(10,11,7,11)],
            'Shooting star shape':[(11,14,10,10)],
            'Marubozu':[(10,12,10,12)],
            'Engulfing':[(12,12,10,10),(9,13,9,13)],
            'Harami':[(12,12,9,9),(10,11,10,11)],
            'Piercing line':[(12,12,10,10),(9,11.5,9,11.5)],
            'Dark cloud cover':[(10,12,10,12),(13,13,10.5,10.5)],
            'Morning star':[(12,12,9,9),(8,9,8,8.5),(9,12,9,12)],
            'Evening star':[(9,12,9,12),(13,14,13,13.5),(12,12,9,9)],
            'Three soldiers':[(10,12,10,12),(11,13,11,13),(12,14,12,14)],
            'Three crows':[(14,14,12,12),(13,13,11,11),(12,12,10,10)],
            'Tweezer bottom':[(10,10,8,8)]*14+[(8,11,8,10)],
            'Tweezer top':[(8,10,8,10)]*14+[(10,10,8,8)],
        }
        for name,rows in cases.items():
            with self.subTest(name=name):
                found=candles(series(rows))
                p=next(r for r in found if r['name']==name)
                self.assertGreater(p['confidence'],0)
                self.assertEqual(p['time'],1704067200+300*(len(rows)-1))

    def test_confirmed_breakout_and_divergence(self):
        s=series([(10,11,9,10)]*23+[(10,10,7,7.5)])
        peaks=[(3,'high',14),(11,'low',8),(17,'high',14)]
        result=formations(s,peaks)
        self.assertEqual(result[0]['name'],'Double top breakout')
        self.assertLess(result[0]['signal'],0)
        s=Series(ramp(120))
        # At each selected low the oscillator rises as the price falls.
        s.rsi=list(range(120))
        s.macd=list(range(95))
        s.k=list(range(107))
        s.obv=list(range(120))
        events=divergences(s,[(50,'low',100),(80,'low',98)])
        self.assertEqual(len(events),4)
        self.assertTrue(all(e['signal']>0 and e['confirmed_at']==s.bars[82]['time'] for e in events))
        hidden=divergences(s,[(50,'high',100),(80,'high',98)])
        self.assertTrue(all('hidden' in e['name'] and e['signal']<0 for e in hidden))

    def test_geometric_references(self):
        refs=geometry([(2,'low',10.),(6,'high',18.),(10,'low',14.)],14.,14)
        result={r['type']:r['price'] for r in refs}
        self.assertEqual(result['Gann swing eighth 4/8'],16.)
        self.assertEqual(result['Andrews pitchfork median'],22.)
        pivot=pivots(12.,8.,10.,9.)
        for name,value in [('classic pivot',10.),('Fibonacci pivot',10.),('Camarilla pivot',10-4.4/12),
                           ('Woodie (prior close) pivot',10.),('DeMark pivot',10.5)]:
            self.assertAlmostEqual(next(r['price'] for r in pivot if r['type']==name),value)

    def test_statistical_references(self):
        bars=ramp(1200)
        for i,b in enumerate(bars):
            b['time']=1704067200+i*86400
            p=math.exp(5+.1*math.sin(i/7)+.03*math.cos(i/3))
            b.update(open=p,high=p+1,low=p-1,close=p)
        s=Series(bars)
        r={x['name']:x['value'] for x in evaluate(bars,'D1',['statistics','cycle'])['rows']}
        self.assertAlmostEqual(r['Return autocorrelation (lag 1)'],correlation(s.returns[-61:-1],s.returns[-60:]))
        x=[math.log(c) for c in s.c[-61:-1]]
        self.assertAlmostEqual(r['Dickey-Fuller regression (0 lags)']['beta'],linear_regression(x,s.returns[-60:]).slope)
        logs=[math.log(c) for c in s.c[-128:]]
        lags=[2,4,8,16,32]
        widths=[math.log(pstdev(logs[i]-logs[i-k] for i in range(k,128))) for k in lags]
        self.assertAlmostEqual(r['Hurst log-variance slope (128)'],linear_regression(list(map(math.log,lags)),widths).slope)
        self.assertEqual(len(r['UTC calendar-month seasonality']),12)
        self.assertEqual(sum(v['bars'] for v in r['UTC calendar-month seasonality'].values()),1199)
