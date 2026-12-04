import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'/'tracker'))
import journal, analytics


class JournalTests(unittest.TestCase):
    def test_original_stop_target_geometry_flags_sub_two_r_winner(self):
        t=dict(side='sell',original_entry=100.,original_stop=104.,original_target=96.,net=40.,reason='TP')
        r=journal.review(t)
        self.assertIn('1.00R',' '.join(r['explanation']))
        self.assertIn('below the current 2R',' '.join(r['next_steps']))
        t['original_target']=92.
        self.assertNotIn('below the current 2R',' '.join(journal.review(t)['next_steps']))

    def test_inverted_original_stop_is_not_assigned_reward_risk(self):
        r=journal.review(dict(side='buy',original_entry=100.,original_stop=101.,original_target=104.))
        self.assertIn('expected risk and reward sides',' '.join(r['limitations']))

    def test_legacy_preserved(self):
        t=journal.migrate(dict(id=1,net=5,risk=10,reason='SL'))
        self.assertEqual(t['net'],5);self.assertIsNone(t['original_stop'])
        self.assertEqual(t['exit_reason'],'SL')
        self.assertEqual(journal.migrate(t),t)

    def test_loss_review_explains_stop_and_missing_context(self):
        r=journal.review(dict(symbol='XAUUSD',side='buy',entry=100,exit=99,net=-10,reason='SL'))
        self.assertEqual(r['outcome'],'loss')
        self.assertIn('stop-loss',' '.join(r['explanation']))
        self.assertIn('not recorded',r['overview'])
        self.assertIn('cannot be verified',' '.join(r['limitations']))
        self.assertTrue(r['next_steps'])

    def test_profitable_trade_with_broken_plan_is_not_praised(self):
        r=journal.review(dict(net=100,reason='TP',followed_plan=False))
        self.assertEqual(r['outcome'],'win')
        self.assertIn('does not validate',' '.join(r['explanation']))
        good=journal.review(dict(net=100,reason='TP',followed_plan=True))
        self.assertIn('disciplined execution',' '.join(good['explanation']))

    def test_costs_can_turn_gross_profit_into_loss(self):
        r=journal.review(dict(net=-2,costs=dict(commission=-3,swap=0,fee=0),reason='manual'))
        self.assertIn('turned it into a loss',' '.join(r['explanation']))
        self.assertIn('commission',' '.join(r['next_steps']))

    def test_mfe_giveback_is_review_question_not_causal_claim(self):
        r=journal.review(dict(net=-10,initial_risk=10,reason='SL',mfe_r=2,mae_r=1,excursion_source='M1 estimate',missing_excursion_minutes=0))
        self.assertIn('Replay the sequence',' '.join(r['next_steps']))
        incomplete=journal.review(dict(net=-10,initial_risk=10,reason='SL',mfe_r=2,missing_excursion_minutes=5))
        self.assertNotIn('Replay the sequence',' '.join(incomplete['next_steps']))

    def test_partial_exit_one_trade_after_costs(self):
        deals=[dict(ticket=i,time=i,type=typ,entry=entry,position_id=1,volume=vol,price=price,
                    commission=-1,profit=p,swap=-.5,symbol='TEST') for i,typ,entry,vol,price,p in
               [(1,0,0,1,100,0),(2,1,1,.5,101,50),(3,1,1,.5,99,-50)]]
        self.assertEqual(analytics.build(deals,{1})[0],[])
        t=analytics.build(deals,set())[0]
        self.assertEqual(len(t),1);self.assertEqual(t[0]['net'],-4.5)

    def test_estimate_boundary_and_missing_bars(self):
        t=dict(side='buy',entry=100,exit=101,vol=1,risk=10,open=10,close=230)
        b=[dict(time=0,low=1,high=1000),dict(time=60,low=99,high=103),dict(time=180,low=98,high=104)]
        r=journal.reconstruct(t,b,.01,lambda v,e,x:(x-e)*v)
        self.assertEqual(r['mfe_price'],3);self.assertEqual(r['mae_price'],1)
        self.assertIn('estimate',r['excursion_source'])
        t['side']='sell';self.assertIn('spread missing',journal.reconstruct(t,b,.01,lambda *a:0)['excursion_source'])

    def test_setup_unknowns_not_zero(self):
        a=journal.setups([dict(net=10,risk=5,setup='A',followed_plan=True),dict(net=-2,setup='A')])[0]
        self.assertEqual(a['n'],2);self.assertEqual(a['r_samples'],1);self.assertEqual(a['expectancy_r'],2)
        self.assertEqual(a['adherence_samples'],1)

    def test_durable_plan_csv_recovers_original_r_after_partial(self):
        import csv,tempfile
        with tempfile.TemporaryDirectory() as folder:
            row=[4,12,'TEST',100,'Pullback',4,1,'entry fill',100,98,104,207,2,1,.1,7,1,123,'TestBroker']
            with (Path(folder)/'AG4.123.1840884500.12.plan.csv').open('w',encoding='utf-8',newline='') as f:csv.writer(f).writerow(row)
            with (Path(folder)/'AG4.123.1840884500.12.excursion.csv').open('w',encoding='utf-8',newline='') as f:csv.writer(f).writerow([1,3,100,300,100/207,300/207,'sampled live ticks',1])
            a=journal.read_ea(folder,123,12,'TestBroker')
            self.assertEqual(a,journal.read_ea(folder,123,12,'TestBroker'))
            self.assertEqual({},journal.read_ea(folder,123,12,'OtherBroker'))
            self.assertEqual(a['risk_distance'],2);self.assertEqual(a['initial_volume'],1)
            self.assertEqual(a['partial_state'],1);self.assertEqual(a['exit_mode'],'trail')


if __name__=='__main__':unittest.main()
