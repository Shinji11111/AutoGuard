import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/tracker'))
import tracker
import analytics
import sheets_sync
from account_identity import account_id
from live_rules import protection_transition
from live_replay import replay


def account(server):
    return NS(login=123456,server=server,name='fixture',company='Broker',currency='USD',
              leverage=100,trade_mode=0,balance=1000,equity=1000,profit=0,margin=0,margin_free=1000,margin_level=0)


class AuditFixes(unittest.TestCase):
    def test_equal_logins_do_not_share_storage_or_exports(self):
        current=[account('Broker-A')]
        broker=NS(account_info=lambda:current[0],terminal_info=lambda:NS(path='fixture',data_path='fixture'),history_deals_get=lambda *a:[])
        with tempfile.TemporaryDirectory() as directory,patch.object(tracker,'DATA',directory),patch.object(tracker,'mt5',broker),patch.object(tracker,'ACC',{}),patch.object(tracker,'DIRTY',set()):
            for server in ('Broker-A','Broker-B'):
                current[0]=account(server)
                tracker.refresh_history(current[0],set(),{})
            self.assertEqual(len(tracker.ACC),2)
            self.assertEqual(len(list(Path(directory).glob('account_*.json'))),2)
            a,b=(account_id(123456,s) for s in ('Broker-A','Broker-B'))
            self.assertNotEqual(tracker.rpath(a),tracker.rpath(b))
            self.assertNotEqual(tracker.fpath(a),tracker.fpath(b))
            self.assertIsNone(tracker.analysis('123456',{}))
            self.assertEqual(tracker.analysis(a,{})['meta']['server'],'Broker-A')
            self.assertEqual(tracker.analysis(b,{})['meta']['server'],'Broker-B')
            keys=[sheets_sync.export_payload(dict(acct=dict(login=123456,server=s),token='x',action='live'),{})['acct']['account_key'] for s in ('Broker-A','Broker-B')]
            self.assertNotEqual(*keys)

    def test_history_switch_discards_every_write(self):
        current=[account('Broker-A')]
        def history(*args):
            current[0]=account('Broker-B')
            return []
        broker=NS(account_info=lambda:current[0],terminal_info=lambda:NS(path='fixture',data_path='fixture'),history_deals_get=history)
        with patch.object(tracker,'mt5',broker),patch.object(tracker,'jsave') as save:
            with self.assertRaisesRegex(RuntimeError,'Account changed'):
                tracker.refresh_history(current[0],set(),{})
            save.assert_not_called()

    def test_native_switch_during_positions_never_publishes(self):
        from test_source_review import StopLoop
        current=[account('Broker-A')]
        def positions():
            current[0]=account('Broker-B')
            return []
        broker=NS(account_info=lambda:current[0],terminal_info=lambda:NS(path='fixture',data_path='fixture'),positions_get=positions,shutdown=lambda:None)
        with patch.object(tracker,'mt5',broker),patch.dict(tracker.S,connected=True,live=None),patch.object(tracker,'jsave') as save,patch.object(tracker.time,'sleep',side_effect=StopLoop),patch.object(tracker.logging,'exception'):
            with self.assertRaises(StopLoop): tracker.poll_loop()
            save.assert_not_called()
            self.assertIsNone(tracker.S['live'])

    def test_legacy_migration_preserves_ambiguous_sidecars(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(tracker,'DATA',directory),patch.object(tracker,'ACC',{}):
            old=Path(directory)/'account_123456.json'
            old.write_text(json.dumps(dict(meta=dict(login=123456,server='Broker-A'),trades=[],cash=[],adj=[])))
            sidecar=Path(directory)/'risk_123456.json';sidecar.write_text('{"42":{"risk":99}}')
            tracker.load_accounts()
            identity=account_id(123456,'Broker-A')
            self.assertIn(identity,tracker.ACC)
            self.assertTrue(old.exists());self.assertTrue(sidecar.exists())
            self.assertFalse(Path(tracker.rpath(identity)).exists())

    def test_linked_cost_changes_lifecycle_outcome_without_double_count(self):
        base=dict(position_id=42,symbol='TEST',volume=1,price=100,commission=0,swap=0,fee=0,reason=3,comment='')
        deals=[dict(base,ticket=1,time=1,type=0,entry=0,profit=0),dict(base,ticket=2,time=2,type=1,entry=1,profit=10),dict(base,ticket=3,time=3,type=7,entry=0,volume=0,profit=-15)]
        trades,cash,adjustments,opened=analytics.build(deals,set())
        self.assertEqual(trades[0]['net'],-5)
        self.assertEqual(trades[0]['vol'],1)
        self.assertEqual(adjustments,[])
        self.assertEqual(len(trades[0]['fills']),2)
        self.assertEqual(analytics.analyze(trades,cash,adjustments)['stats']['losses'],1)
        self.assertEqual(analytics.build(deals,{42})[3],-5)

    def test_replay_acceptance_then_target_extension_does_not_trail(self):
        args=dict(buy=True,entry=100,original_sl=96,tp=108,current_sl=96,bid=104,ask=104.1,tick=.01,origin='EA')
        first,state=protection_transition(**args)
        self.assertEqual(first,100.4)
        second,state=protection_transition(**dict(args,current_sl=100.4,tp=120,bid=110,ask=110.1),state=state)
        self.assertEqual(second,100.4)
        self.assertEqual(state['accepted_stage'],'profit')
        self.assertEqual(state['generation'],3)
        result=replay(dict(events=[dict(time=1,kind='protection',position=args,position_id=42),dict(time=2,kind='protection',position=dict(args,current_sl=100.4,tp=120,bid=110,ask=110.1),position_id=42)]))
        self.assertEqual(result['events'][1]['candidate_sl'],100.4)

    def test_target_change_cancels_only_unaccepted_intent(self):
        args=dict(buy=True,entry=100,original_sl=96,tp=108,current_sl=96,bid=104,ask=104.1,tick=.01,origin='EA')
        _,state=protection_transition(**args)
        candidate,state=protection_transition(**dict(args,tp=120),state=state)
        self.assertEqual(candidate,96)
        self.assertNotIn('pending',state)
        old=dict(accepted_sl=100.2,accepted_stage='profit',generation=2,target=108)
        candidate,state=protection_transition(**dict(args,current_sl=100.2,bid=103,ask=103.1),state=old)
        self.assertEqual(candidate,100.4)
        self.assertEqual(state['accepted_sl'],100.2)


if __name__=='__main__': unittest.main()
