import copy
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from test_execution import bars, options, FixedContext
import execution
import research
from lab_replay import Manager
from paper_wallet import Wallet


class WalletTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.lab=research.Research(self.temp.name,None,{'connected':False},threading.RLock())
        self.manager=Manager(self.lab);self.addCleanup(self.manager.close)

    def start(self):
        meta=self.lab.load(dict(source='sample'))
        p=options();p.update(dataset=meta['id'],native=False,indicator='ema',fast=2,slow=4,capital=999999)
        return self.manager.call('start',p),p

    def test_5000_usd_never_reads_connected_balance_and_currency_mismatch_rejected(self):
        f,p=self.start()
        self.assertEqual(f['cash'],5000);self.assertEqual(f['account']['currency'],'USD')
        self.manager.call('stop',dict(id=f['id']))
        self.lab.mt5=Mock();self.lab.state['connected']=True
        self.lab.mt5.account_info.side_effect=AssertionError('Broker balance must not be accessed')
        f=self.manager.call('start',p);self.assertEqual(f['cash'],5000)
        self.manager.call('stop',dict(id=f['id']))
        p['broker']['currency']='EUR'
        with self.assertRaisesRegex(ValueError,'wallet is USD'):self.manager.call('start',p)
        self.assertEqual(self.manager.wallet.summary()['balance'],5000)
        self.assertIsNone(self.manager.wallet.summary()['active_run'])

    def test_restart_preserves_position_and_uses_frozen_strategy_and_candles(self):
        with patch('execution.Context.get',side_effect=FixedContext().get):
            f,p=self.start()
            for _ in range(600):
                if f['open_position']:break
                f=self.manager.call('step',dict(id=f['id'],revision=f['revision']))
            self.assertIsNotNone(f['open_position'])
            self.manager.close()
            # Simulate history refresh after deployment. Frozen inputs must win.
            data=self.lab.dataset(p['dataset']);data['bars'][3]['close']+=900
            self.lab.write_history(p['dataset'],data)
            self.manager=Manager(self.lab);self.addCleanup(self.manager.close)
            recovered=self.manager.call('current',{})
            self.assertFalse(recovered['playing']);self.assertFalse(recovered['native'])
            for k in ('cash','equity','open_position','index','phase','id'):
                self.assertEqual(recovered[k],f[k],k)
            self.manager.call('stop',dict(id=f['id']))
            self.assertIsNone(self.manager.wallet.summary()['active_run'])

    def fixture_run(self,sign):
        data=bars(70);proposals=[sign]*70;p,spec=execution.config(options())
        p['slippage_points']=2
        stream=execution.simulate_steps(data,proposals,65,70,5000,p,spec,FixedContext(sign==1))
        f=next(stream);self.assertIsNotNone(f['open_position'])
        r=SimpleNamespace(id=('a' if sign==1 else 'b')*32,snapshot=f,p=p,spec=spec,result=None,
            data=dict(bars=data),signal_data=dict(bars=data),settings=dict(capital=5000),account={},basis='simulation')
        self.addCleanup(stream.close)
        self.manager.wallet.begin(r)
        return r,data

    def test_stop_long_and_short_charges_spread_slippage_and_both_commissions_once(self):
        for sign in (1,-1):
            with self.subTest(sign=sign):
                r,data=self.fixture_run(sign);original=copy.deepcopy(r.snapshot);pos=original['open_position']
                expected=5000-(.1+.04)*100*pos['lots']-7*pos['lots']
                # Unobserved data cannot improve an exit.
                data[65].update(close=999,high=999,low=1)
                self.manager.wallet.settle(r)
                self.assertAlmostEqual(r.snapshot['cash'],expected)
                self.assertIsNone(r.snapshot['open_position'])
                self.manager.wallet.settle(r);self.manager.wallet.checkpoint(r)
                self.assertAlmostEqual(self.manager.wallet.summary()['balance'],expected)
                report=self.manager.wallet.report(r.id)
                self.assertEqual(len(report['full']['journal']),1)
                self.assertEqual(report['full']['journal'][0]['remaining'],0)
                self.assertEqual(report['full']['journal'][0]['reason'],'Replay stopped')

    def test_stop_charges_only_remaining_volume_after_partial_exit(self):
        r,_=self.fixture_run(1);pos=r.snapshot['open_position'];pos['remaining']=pos['lots']/2
        r.snapshot['cash']=5012
        expected=5012+((100-.02)-pos['entry'])*100*pos['remaining']-7*pos['remaining']/2
        self.manager.wallet.settle(r)
        self.assertAlmostEqual(self.manager.wallet.summary()['balance'],expected)

    def test_settled_funds_size_next_run_and_report_survives_restart(self):
        r,_=self.fixture_run(1);self.manager.wallet.settle(r)
        balance=self.manager.wallet.summary()['balance']
        self.assertLess(balance,5000)
        self.manager=Manager(self.lab);self.addCleanup(self.manager.close)
        self.assertEqual(self.manager.call('wallet-report',dict(id=r.id))['status'],'settled')
        f,_=self.start();self.assertEqual(f['account']['balance'],balance)

    def test_batch_simulation_never_changes_wallet(self):
        f,p=self.start();self.manager.call('stop',dict(id=f['id']))
        before=self.manager.wallet.summary()
        p.update(capital=1234,balance_source='simulation')
        report=self.lab.run_dataset(p)
        self.assertEqual(report['account']['balance'],1234)
        self.assertEqual(self.manager.wallet.summary(),before)


if __name__=='__main__':unittest.main()
