import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'/'tracker'))
import research
import execution
from lab_analytics import diagnostics, validation_summary
from test_execution import bars, options, FixedContext


class WorkbenchTests(unittest.TestCase):
    def test_all_new_signals_and_overlays_are_prefix_invariant(self):
        import math
        b=bars(300)
        for i,x in enumerate(b):
            value=100+math.sin(i/5)*3+i*.01
            x.update(open=value,close=value,high=value+.5,low=value-.5,tick_volume=10+i%20,real_volume=20)
        for kind in ('donchian','momentum','stochastic','zscore','vwap'):
            params=dict(indicator=kind,period=20)
            full,ov=research.signals(b,params)
            prefix,pov=research.signals(b[:190],params)
            self.assertEqual(full[:190],prefix,kind)
            for a,z in zip(ov,pov):self.assertEqual(a['values'][:190],z['values'],kind)
            self.assertTrue(any(full),kind)

    def test_donchian_excludes_current_high_and_scans_old_history(self):
        b=bars(2100)
        b[21].update(close=101,high=102)
        sig,ov=research.signals(b,dict(indicator='donchian',period=20))
        self.assertEqual(sig[21],1)
        self.assertEqual(ov[0]['values'][21],100.2)
        self.assertEqual(len(sig),2100)
        self.assertEqual(sig[20],0)

    def test_vwap_resets_utc_and_requires_explicit_volume(self):
        b=[dict(time=86340,open=100,close=100,high=100,low=100,tick_volume=10),
           dict(time=86400,open=200,close=200,high=200,low=200,tick_volume=20)]
        sig,ov=research.signals(b,dict(indicator='vwap'))
        self.assertEqual(ov[0]['values'],[100,200])
        with self.assertRaisesRegex(ValueError,'volume source'):research.signals(b,dict(indicator='vwap',volume_source='real_volume'))

    def test_diagnostics_reconcile_months_drawdown_sides_and_interval(self):
        trades=[dict(side='Long',net=100,r=1,reason='Target',entry_time=0,exit_time=120),
                dict(side='Short',net=-50,r=-.5,reason='Stop',entry_time=120,exit_time=180)]
        d=diagnostics(dict(curve=[[1704067200,1100],[1706745600,1050]],journal=trades,net=50),1000)
        self.assertAlmostEqual(d['monthly'][0]['return_pct'],10)
        self.assertAlmostEqual(d['monthly'][1]['return_pct'],-100*50/1100)
        self.assertAlmostEqual(d['drawdown'][-1][1],-100*50/1100)
        self.assertEqual(sum(x['net'] for x in d['by_side'].values()),50)
        self.assertEqual(d['average_hold_minutes'],1.5)
        lo,hi=d['win_rate_interval_95'];self.assertLess(lo,50);self.assertGreater(hi,50)
        empty=diagnostics(dict(curve=[],journal=[],net=0),1000)
        self.assertIsNone(empty['average_trade']);self.assertIsNone(empty['win_rate_interval_95'])

    def test_short_only_fixed_exit_stress_and_training_independence(self):
        b=bars(220);o=options();o.update(direction='short',cost_stress=True)
        o['execution']['exit_mode']='fixed'
        with patch.object(execution.Context,'get',FixedContext(False).get):
            r=execution.run(b,o,lambda b,p:([-1]*len(b),[]),lambda:[])
        self.assertTrue(r['full']['journal'])
        self.assertTrue(all(t['side']=='Short' for t in r['full']['journal']))
        for t in r['full']['journal']:self.assertEqual(t['sl'],t['original_sl'])
        self.assertTrue(all(w['cost_stress'] is not None for w in r['walk_forward']))
        self.assertEqual(r['validation_summary']['trades'],sum(w['out_of_sample']['trades'] for w in r['walk_forward']))
        self.assertIn('diagnostics',r)

    def test_stress_uses_selected_config_and_doubled_costs(self):
        o=options();calls=[];real=execution.simulate
        def capture(b,sig,start,end,capital,p,*args):
            calls.append(dict(p));return real(b,sig,start,end,capital,p,*args)
        with patch.object(execution,'simulate',side_effect=capture):
            execution.run(bars(150),o,lambda b,p:([0]*len(b),[]),lambda:[])
        stressed=[p for p in calls if p['commission']==14]
        self.assertEqual(len(stressed),2)
        self.assertTrue(all(p['slippage_points']==1 for p in stressed))

    def test_sample_is_executable_offline_with_reproducible_hash(self):
        with tempfile.TemporaryDirectory() as folder:
            lab=research.Research(folder,None,{'connected':False},threading.RLock())
            meta=lab.load(dict(source='sample'))
            self.assertEqual(meta['timeframe'],'M1');self.assertIn('broker',meta)
            p=options();p.update(dataset=meta['id'],direction='short')
            p.pop('broker');p['execution']['exit_mode']='fixed'
            r=lab.run_dataset(p)
            self.assertEqual(r['dataset']['source'],'sample')
            self.assertEqual(r['broker']['currency'],'DEMO')
            self.assertEqual(len(r['experiment']['signal_sha256']),64)
            self.assertNotIn('_signal_bars',r['experiment']['options'])

    def test_invalid_new_parameters_and_no_volume_auto_skip(self):
        for kind in ('donchian','momentum','stochastic','zscore'):
            with self.assertRaises(ValueError):research.signals(bars(),dict(indicator=kind,period=0))
        o=options();o['automatic']=True
        r=execution.run(bars(150),o,research.signals,lambda:[dict(indicator='vwap'),dict(indicator='ema')])
        self.assertEqual(r['tested'],1)
        self.assertTrue(any('VWAP candidates skipped' in w for w in r['warnings']))

    def test_csv_contract_survives_import_reuse_and_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            lab=research.Research(folder,None,{'connected':False},threading.RLock())
            demo=lab.load(dict(source='sample'));csv=lab.export(demo['id']).decode()
            p=dict(source='csv',symbol='CUSTOM',timeframe='M1',csv=csv,broker=demo['broker'])
            first=lab.load(p);self.assertEqual(first['broker']['tick_size'],.01)
            self.assertEqual(lab.load(p)['id'],first['id'])
            changed=dict(p,broker=dict(p['broker'],tick_value=2))
            second=lab.load(changed);self.assertNotEqual(first['id'],second['id'])
            restarted=research.Research(folder,None,{'connected':False},threading.RLock())
            self.assertEqual(restarted.dataset(first['id'])['meta']['broker']['tick_value'],1)
            self.assertEqual(restarted.dataset(second['id'])['meta']['broker']['tick_value'],2)
            with self.assertRaises(ValueError):lab.load(dict(p,broker=dict(p['broker'],point=0)))


if __name__=='__main__':unittest.main()
