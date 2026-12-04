import math
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'/'tracker'))
import execution, research
from tradeplan import partial_volume, levels, Rules, size


def bars(n=400):
    return [dict(time=1700000040+i*60,open=100.,high=100.2,low=99.8,close=100.,spread=10.) for i in range(n)]


def options():
    return dict(timeframe='M1',spread_units='points',capital=10000,indicator='ema',random_trials=2,walk_windows=2,
                execution=dict(commission=7,require_trend=False,require_news=False,cooldown_minutes=0,
                               maximum_streak=100,daily_percent=95),
                broker=dict(point=.01,tick_size=.01,tick_value=1,volume_min=.01,volume_max=100,
                            volume_step=.01,margin_per_lot=1000,currency='USD'))


class FixedContext:
    atr=[1.]*1000
    def __init__(self,buy=True):self.buy=buy
    def get(self,i):return 1.,1.,([(99.1,99.2)],[]) if self.buy else ([],[(100.9,101.)]),None


class ExecutionTests(unittest.TestCase):
    def simulate(self,b,sig,mode='breakeven'):
        p,spec=execution.config(options());p['exit_mode']=mode
        return execution.simulate(b,sig,65,len(b),10000,p,spec,FixedContext(sig[64]>=0))

    def test_halfway_actual_tp_stop_plus_two_percent(self):
        for sign in (1,-1):
            b=bars(67);sig=[0]*len(b);sig[64]=sign
            original=self.simulate(b,sig)['journal'][0]
            entry=original['entry'];tp=original['original_tp']
            halfway=(entry+tp)/2
            # SELL research quotes include the 0.10 Ask spread.
            spread=.1 if sign==-1 else 0
            mid=halfway-spread
            b[65].update(high=max(100,mid)+.1,low=min(100,mid)-.1,close=mid)
            stop=entry+sign*abs(tp-entry)*.02
            stop=(math.ceil if sign==1 else math.floor)(stop/.01- sign*1e-8)*.01
            b[66].update(open=mid,high=max(mid,stop-spread)+.1,
                         low=min(mid,stop-spread)-.1,close=entry-spread)
            t=self.simulate(b,sig)['journal'][0]
            self.assertEqual(t['reason'],'Stop loss')
            self.assertAlmostEqual(t['exit'],stop)

    def test_selected_timeframe_closed_signals_and_replay(self):
        from unittest.mock import patch
        minute=bars(6200)
        higher=[dict(minute[i]) for i in range(0,6000,60)]
        o=options();o.update(_signal_bars=higher,signal_timeframe='H1')
        calls=[]
        real=execution.simulate
        def capture(b, sig, start, end, *args):
            calls.append((start,end,list(sig)))
            return real(b,sig,start,end,*args)
        def signal(b,c):
            self.assertEqual(b,higher)
            return [1]*len(b),[dict(label='H1',values=[x['close'] for x in b])]
        with patch('execution.simulate',side_effect=capture):
            r=execution.run(minute,o,signal,lambda:[])
        self.assertEqual(r['signal_timeframe'],'H1')
        self.assertEqual(r['replay']['bars'],higher)
        self.assertEqual(len(r['replay']['overlays'][0]['values']),100)
        expected={next(i for i,b in enumerate(minute) if b['time']>=h['time']+3600)-1 for h in higher}
        self.assertEqual({i for i,v in enumerate(calls[0][2]) if v},expected)
        for start,end,sig in calls:
            self.assertTrue({i for i,v in enumerate(sig) if v}.issubset(expected))
        self.assertFalse(any(calls[0][2][:59]))

    def test_buy_sell_plan_and_cost_parity(self):
        for sign in (1,-1):
            b=bars(67);sig=[0]*len(b);sig[64]=sign
            t=self.simulate(b,sig)['journal'][0]
            p,spec=execution.config(options())
            plan=levels(sign==1,100,100.1,1,.01,.01,0,[(99.1,99.2)] if sign==1 else [],[] if sign==1 else [(100.9,101.)],Rules(commission=7))
            expected=size(plan,100,.01,100,.01,10000,.01,1.,lambda v,e:v*1000,7)
            self.assertAlmostEqual(t['entry'],100.1 if sign==1 else 100)
            self.assertEqual(t['lots'],expected['lots']);self.assertAlmostEqual(t['risk'],expected['risk'])
            self.assertAlmostEqual(t['net'],-.1*100*t['lots']-7*t['lots'])

    def test_stop_first_ambiguity_and_gap(self):
        b=bars(68);sig=[0]*len(b);sig[64]=1
        b[65].update(low=97,high=106)
        t=self.simulate(b,sig)['journal'][0]
        self.assertEqual(t['reason'],'Stop loss');self.assertAlmostEqual(t['exit'],98.1)
        b[65].update(low=99.8,high=100.2);b[66].update(open=95,low=94,high=96,close=95)
        t=self.simulate(b,sig)['journal'][0]
        self.assertEqual(t['reason'],'Stop loss (gap)');self.assertEqual(t['exit'],95)

    def test_partial_single_lifecycle_original_r(self):
        b=bars(69);sig=[0]*len(b);sig[64]=1
        b[65].update(high=102.5,close=102.2)
        b[66].update(open=102.2,high=103,low=101,close=102.5)
        b[67].update(open=100,low=99,high=101)
        t=self.simulate(b,sig,'partial_trail')['journal'][0]
        self.assertEqual(sum(e['reason']=='Partial at 1R' for e in t['exits']),1)
        self.assertAlmostEqual(t['distance'],2)
        self.assertAlmostEqual(t['net'],sum(e['net'] for e in t['exits'])-7*t['lots']/2)
        self.assertAlmostEqual(t['r'],t['net']/t['risk'])
        self.assertEqual(partial_volume(.01,.01,.01,.01),0)
        self.assertEqual(partial_volume(.03,.03,.01,.01),.01)

    def test_missing_spread_not_zero(self):
        b=bars(67);sig=[0]*len(b);sig[64]=1;b[65]['spread']=None
        r=self.simulate(b,sig);self.assertEqual(r['trades'],0);self.assertIn('Historical spread missing',r['blocked'])
        raw=[{k:v for k,v in x.items() if k!='spread'} for x in bars(100)]
        self.assertIsNone(research.normalize(raw)[0]['spread'])

    def test_slippage_updates_reported_reward_geometry(self):
        for sign in (1, -1):
            b=bars(67);sig=[0]*len(b);sig[64]=sign
            p,spec=execution.config(options());p['slippage_points']=20
            trade=execution.simulate(b,sig,65,len(b),10000,p,spec,FixedContext(sign==1))['journal'][0]
            self.assertAlmostEqual(trade['sl_distance'],sign*(trade['entry']-trade['original_sl']))
            self.assertAlmostEqual(trade['rr'],sign*(trade['original_tp']-trade['entry'])/trade['distance'])
            self.assertAlmostEqual(trade['reward'],sign*(trade['original_tp']-trade['entry'])*100*trade['lots'])

    def test_slippage_beyond_target_blocks_entry(self):
        b=bars(67);sig=[0]*len(b);sig[64]=1
        p,spec=execution.config(options());p['slippage_points']=1000
        result=execution.simulate(b,sig,65,len(b),10000,p,spec,FixedContext())
        self.assertEqual(result['trades'],0)
        self.assertIn('Slippage crossed submitted target',result['blocked'])

    def test_partial_before_non_gap_target(self):
        b=bars(67);sig=[0]*len(b);sig[64]=1;b[65]['high']=105
        r=self.simulate(b,sig,'partial_trail');t=r['journal'][0]
        self.assertEqual([e['reason'] for e in t['exits']],['Partial at 1R','Take profit'])
        self.assertLess(t['net'],self.simulate(b,sig)['net'])

    def test_training_selection_ignores_first_test_window(self):
        from unittest.mock import patch
        b=bars(400);o=options();o['automatic']=True
        configs=[dict(indicator='ema',fast=5,slow=20),dict(indicator='ema',fast=10,slow=30)]
        for i,x in enumerate(b):
            c=100+math.sin(i/10);x.update(open=c,close=c,high=c+.2,low=c-.2)
        with patch('research.candidates',return_value=configs):a=research.run(b,o)
        for x in b[200:]:x.update(open=200,close=200,high=202,low=198)
        with patch('research.candidates',return_value=configs):c=research.run(b,o)
        self.assertEqual(a['walk_forward'][0]['selected'],c['walk_forward'][0]['selected'])
        self.assertEqual([x['training'] for x in a['rankings']],[x['training'] for x in c['rankings']])

    def test_calendar_unavailable_default_blocks(self):
        p,s=execution.config(options());p['require_news']=True
        self.assertFalse(execution.news_check(1000,p,None)[0])
        p['news_currencies']=['USD'];a=dict(time_basis='UTC',start=0,end=10000,currencies=['USD'],events=[])
        self.assertTrue(execution.news_check(1000,p,a)[0])
        a['events']=[dict(time=2000,currency='USD',importance='high')]
        self.assertFalse(execution.news_check(1000,p,a)[0])

    def test_context_no_lookahead(self):
        b=bars(400);p,s=execution.config(options());p.update(trend_seconds=300,trend_period=3)
        a=execution.Context(b,p,s).get(200)
        b[200].update(high=999,low=1,close=900)
        self.assertEqual(a,execution.Context(b,p,s).get(200))

    def test_walk_forward_baselines_and_exit_comparison(self):
        b=bars(400)
        for i,x in enumerate(b):
            c=100+math.sin(i/10);x.update(open=c,close=c,high=c+.2,low=c-.2)
        r=research.run(b,options())
        self.assertEqual(len(r['walk_forward']),2)
        for w in r['walk_forward']:
            self.assertLess(w['train_end'],w['test_start']);self.assertEqual(len(w['random_trials']),2)
            self.assertEqual(set(w['exit_comparison']),{'breakeven','partial_trail'})
        self.assertEqual(r['walk_forward'],research.run(b,options())['walk_forward'])

    def test_required_units_and_broker_metadata(self):
        o=options();o.pop('spread_units')
        with self.assertRaisesRegex(ValueError,'spread units'):execution.config(o)
        o=options();o['execution'].pop('commission')
        with self.assertRaisesRegex(ValueError,'commission'):execution.config(o)
        o=options();o['timeframe']='H1'
        with self.assertRaisesRegex(ValueError,'saved timeframe'):research.run(bars(),o)


if __name__=='__main__':unittest.main()
