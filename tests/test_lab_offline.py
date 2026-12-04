import json
import math
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from test_execution import bars, options, FixedContext
import research
import execution


class OfflineLabTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.lab = research.Research(self.temp.name, None, {'connected': False}, threading.RLock())

    def saved(self, key='a', frame='H1', login=123, server='Original', currency='USD', count=160):
        data = bars(count)
        for i, b in enumerate(data):
            value = 100 + math.sin(i / 5)
            b.update(time=1704067200 + i * research.FRAME_SECONDS[frame], open=value,
                     close=value, high=value+.5, low=value-.5, tick_volume=100)
        meta = dict(id=key*32, source='mt5', timeframe=frame, symbol='XAUUSD', login=login,
                    server=server, first=data[0]['time'], last=data[-1]['time'], count=len(data),
                    saved_at=1, coverage_days=len(data)*research.FRAME_SECONDS[frame]/86400,
                    broker=dict(options()['broker'], currency=currency), spread_units='points')
        self.lab.write_history(meta['id'], dict(meta=meta, bars=data))
        return meta

    def run_saved(self, meta, **extra):
        p=options();p.pop('broker');p.update(dataset=meta['id'],capital=2500);p.update(extra)
        return self.lab.run_dataset(p)

    def test_offline_native_h1_real_engine_and_restart_preserve_dataset(self):
        meta=self.saved();path=Path(self.temp.name)/(meta['id']+'.json');before=path.read_bytes()
        self.lab=research.Research(self.temp.name,None,{'connected':False},threading.RLock())
        r=self.run_saved(meta)
        self.assertEqual(r['account'],dict(balance=2500,currency='USD'))
        self.assertEqual(r['execution_timeframe'],'H1')
        self.assertEqual(r['execution']['bar_seconds'],3600)
        self.assertEqual(r['missing_minutes'],0)
        self.assertEqual(len(r['walk_forward']),2)
        self.assertTrue(any('coarse estimates' in x for x in r['warnings']))
        self.assertEqual(path.read_bytes(),before)

    def test_no_terminal_access_when_disconnected_even_with_module_present(self):
        meta=self.saved(frame='M1')
        self.lab.mt5=Mock();self.lab.mt5.account_info.side_effect=AssertionError('No terminal access')
        self.run_saved(meta)
        self.lab.mt5.account_info.assert_not_called()

    def test_stale_connected_flag_and_missing_account_use_offline_capital(self):
        meta=self.saved();self.lab.state['connected']=True
        self.lab.mt5=Mock();self.lab.mt5.account_info.return_value=None
        self.assertEqual(self.run_saved(meta)['account']['balance'],2500)

    def test_different_account_same_currency_is_allowed_and_currency_mismatch_is_offline(self):
        meta=self.saved();self.lab.state['connected']=True;self.lab.mt5=Mock()
        self.lab.mt5.account_info.return_value=SimpleNamespace(balance=7000,currency='USD',login=999,server='Other')
        self.assertEqual(self.run_saved(meta)['account']['balance'],7000)
        self.lab.mt5.account_info.return_value.currency='EUR'
        r=self.run_saved(meta)
        self.assertEqual(r['account'],dict(balance=2500,currency='USD'))
        self.assertIn('Offline',r['balance_basis'])

    def test_matching_saved_m1_is_used_without_loading_or_mutating(self):
        meta=self.saved(count=100);minute=self.saved('b',frame='M1',count=6000)
        before={p.name:p.read_bytes() for p in Path(self.temp.name).glob('*.json')}
        with patch.object(self.lab,'load',side_effect=AssertionError('No downloads')),patch('research.run',return_value={}) as run:
            r=self.run_saved(meta)
        self.assertEqual(r['execution_dataset']['id'],minute['id'])
        self.assertEqual(run.call_args.args[1]['timeframe'],'M1')
        self.assertEqual(run.call_args.args[1]['signal_timeframe'],'H1')
        self.assertEqual(before,{p.name:p.read_bytes() for p in Path(self.temp.name).glob('*.json')})

    def test_wrong_account_or_incomplete_m1_never_replaces_native_history(self):
        meta=self.saved(count=100)
        self.saved('b',frame='M1',login=999,count=6000)
        self.saved('c',frame='M1',count=500)
        with patch('research.run',return_value={}) as run:self.run_saved(meta)
        self.assertEqual(run.call_args.args[1]['timeframe'],'H1')

    def test_native_context_waits_for_close_and_does_not_invent_minutes(self):
        meta=self.saved();data=self.lab.dataset(meta['id'])['bars']
        p=options();p.update(timeframe='H1',signal_timeframe='H1')
        config,spec=execution.config(p);context=execution.Context(data,config,spec)
        self.assertEqual(context.zone_bars,data)
        self.assertEqual(context.zone_end[0],data[0]['time']+3600)
        with patch.object(execution.Context,'get',FixedContext().get):
            r=execution.run(data,p,lambda b,p:([1]*len(b),[]),lambda:[])
        self.assertTrue(r['full']['journal'])
        self.assertTrue(all(t['entry_time'] in {b['time'] for b in data[1:]} for t in r['full']['journal']))

    def test_missing_contract_and_invalid_balance_still_fail(self):
        meta=self.saved();d=self.lab.dataset(meta['id']);d['meta'].pop('broker');self.lab.write_history(meta['id'],d)
        with self.assertRaisesRegex(ValueError,'Missing broker inputs'):self.run_saved(meta)
        with self.assertRaisesRegex(ValueError,'Offline test balance'):self.run_saved(meta,capital=0)


if __name__=='__main__':unittest.main()
