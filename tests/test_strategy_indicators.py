import math
import sys
import unittest
from pathlib import Path
from statistics import fmean,pstdev
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'/'tracker'))
from strategy_maker.engine import evaluate, CATEGORIES
from strategy_maker.structure.levels import active, pivots, swings
from strategy_maker.indicators.core import Series


def ramp(n=210):
    return [dict(time=1704067200+i*300,open=100+i-.5,high=101+i,low=99+i,close=100+i,
                 tick_volume=10.,real_volume=0) for i in range(n)]


class IndicatorReferences(unittest.TestCase):
    def test_arithmetic_progression(self):
        bars = ramp()
        rows = evaluate(bars,'M5',CATEGORIES)['rows']
        p = 309.
        # With constant slope the SMA lags 9.5 bars, EMA has the same
        # SMA seed, WMA lags (n-1)/3, and DI+ = 1 / true range 2.
        expected = {
            'SMA':p-9.5,'EMA':p-9.5,'WMA':p-19/3,'HMA':p-2/3,'DEMA':p,'TEMA':p,
            'KAMA':p-1.25,'VWMA':p-9.5,'ALMA':sum((p-19+i)*math.exp(-.5*((i-16.15)/(20/6))**2) for i in range(20))/sum(math.exp(-.5*((i-16.15)/(20/6))**2) for i in range(20)),
            'ZLEMA':p,'MACD':('line',7.),'ADX':('plus_di',50.),'Aroon':('up',100.),
            'Parabolic':p-4,'Supertrend':p-6,'Ichimoku':('tenkan',p-4),
            'Linear regression':('slope',1.),'Vortex':('plus',1.5),'TRIX':100/(p-22),
            'Donchian':('upper',p),'Golden':('sma50',p-24.5),'RSI':100.,
            'Stochastic (':('k',100*14/15),'Stochastic RSI':50.,'Williams':-100/15,
            'CCI':9.5/.075,'ROC':100*10/(p-10),'Momentum':10.,'Ultimate':50.,
            'Connors':200/3,'Schaff':50.,
            'Awesome':14.5,'Accelerator':0.,'TSI':100.,'PPO':700/(p-12.5),'DPO':-1.5,
            'Elder Ray':('bull',7.),'Chande':100.,'Relative vigor':.25,
            'ATR':2.,'Normalized':200/p,'Bollinger':('middle',p-9.5),
            'Keltner':('upper',p-5.5),'Standard deviation':math.sqrt(399/12),'Chaikin volatility':0.,
            'Ulcer':0.,'Mass':25.,'OBV':2090.,'History-anchored':('vwap',204.5),
            'UTC session VWAP':('vwap',204.5),'Accumulation':0.,'Chaikin money':0.,
            'Chaikin oscillator':0.,'Money flow':100.,'Force':10.,'Ease':.2,'Volume oscillator':0.,
            'Negative':('pvi',1000.),'Volume price':10*sum(1/x for x in range(100,309)),
            'Relative volume':1.,'Z-score':9.5/math.sqrt(399/12),'Close percentile':100.,
            'Maximum close':0.,'Candle and divergence':[],
        }
        # Independent expressions use the defined trailing samples.
        ret = [math.log((x+1)/x) for x in range(100,309)]
        expected.update({'Historical volatility':100*pstdev(ret[-20:])*math.sqrt(20/19),
                         'Log return':('mean',fmean(ret[-60:])),
                         'Historical VaR':('var_loss_pct',-100*sorted(ret[-100:])[4]),
                         'Sharpe':('sharpe',fmean(ret[-60:])/pstdev(ret[-60:])),
                         'Fisher':math.log(1.999/.001),'Volume profile':('poc',99+(211/24)*1.5),
                         'Parkinson':100*math.sqrt(fmean(math.log((x+1)/(x-1))**2 for x in range(290,310))/(4*math.log(2))),
                         'Garman-Klass':100*math.sqrt(fmean(.5*math.log((x+1)/(x-1))**2-(2*math.log(2)-1)*math.log(x/(x-.5))**2 for x in range(290,310))),
                         'Rogers-Satchell':100*math.sqrt(fmean(math.log((x+1)/x)*math.log((x+1)/(x-.5))+math.log((x-1)/x)*math.log((x-1)/(x-.5)) for x in range(290,310))),
                         'KST':sum(w*fmean(100*n/(x-n) for x in range(310-length,310)) for w,n,length in ((1,10,10),(2,15,10),(3,20,10),(4,30,15))),
                         'Coppock':sum(w*(1400/(x-14)+1100/(x-11)) for w,x in enumerate(range(300,310),1))/55})
        for prefix,ref in expected.items():
            with self.subTest(prefix=prefix):
                row = next(r for r in rows if r['name'].startswith(prefix))
                value = row['value']
                if isinstance(ref,tuple):
                    field,ref = ref
                    value = value[field]
                if isinstance(ref,list): self.assertEqual(value,ref)
                else: self.assertAlmostEqual(value,ref,places=6)

    def test_constant_reference_and_small_history(self):
        flat = [dict(b,open=100.,high=100.,low=100.,close=100.) for b in ramp()]
        for n in (1,2,10,13,14,15,20,28,38,62,128,210):
            result = evaluate(flat[:n],'M5',CATEGORIES)
            for r in result['rows']:
                self.assertTrue(r['notes'] if r['value'] is None else -1<=r['signal']<=1,r['name'])
        rows = {r['name']:r for r in result['rows']}
        for name in ('Hurst log-variance slope (128)','Return autocorrelation (lag 1)',
                     'Dickey-Fuller regression (0 lags)','Confirmed fractal structure'):
            self.assertIsNone(rows[name]['value'])
        self.assertAlmostEqual(rows['Kalman local level']['value'],100)
        for group in ('UTC weekday returns','UTC hour returns','UTC session returns'):
            values = rows[group]['value'].values()
            self.assertEqual(sum(v['bars'] for v in values),209)
            self.assertTrue(all(v['mean_log_return']==0 for v in values))
        rows = evaluate([dict(b,tick_volume=0) for b in ramp()],'H1',['volume'])['rows']
        self.assertTrue(all(r['value'] is None and r['notes'] for r in rows))

    def test_confirmed_pivots_and_retired_boundary(self):
        bars = [dict(b,open=110.,high=111.,low=109.,close=110.) for b in ramp(2050)]
        bars[51]['low'] = 100.
        self.assertIn((51,'low',100.),swings(Series(bars)))
        def has_level(bars):
            return any(row['low']<=100<=row['high'] and row['role']=='support' for row in active(Series(bars)))
        self.assertTrue(has_level(bars))
        broken = [dict(bars[-1],time=bars[-1]['time']+300*i,open=98.,high=98.,low=95.,close=95.) for i in (1,2)]
        self.assertFalse(has_level(bars+broken))
        self.assertEqual(pivots(12,8,10,9)[0]['price'],10.)
