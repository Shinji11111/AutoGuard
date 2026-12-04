import sys, unittest, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/tracker'))
from live_rules import evaluate,protection_stop,SPEC
from live_replay import replay
from sheets_sync import export_payload
from journal import reconstruct_ticks
from structure_metrics import measure


def deal(ticket,pid,time,entry,volume=1,profit=0,price=None,**kw):
    return dict(ticket=ticket,position_id=pid,time=time,entry=entry,type=0 if entry==0 else 1,volume=volume,
                profit=profit,commission=kw.pop('commission',0),swap=kw.pop('swap',0),fee=kw.pop('fee',0),
                price=price if price is not None else (100 if entry==0 else 120),tp=120,reason=kw.pop('reason',0),**kw)


class OperationalRulesTests(unittest.TestCase):
    def test_lifecycle_costs_partial_exits_restart_and_midnight(self):
        day=86400*100
        history=[deal(1,1,day+1,0,commission=-1),deal(2,1,day+2,1,.5,profit=1,fee=-1)]
        self.assertEqual(evaluate(day+3,history,{1})['cooldown_until'],0)
        history.append(deal(3,1,day+4,1,.5,profit=0,swap=-1))
        state=evaluate(day+4,history)
        self.assertEqual(state['trades'],1);self.assertEqual(state['cooldown_until'],day+3604)
        self.assertFalse(evaluate(day+3603,json.loads(json.dumps(history)))['allowed'])
        self.assertTrue(evaluate(day+3604,history)['allowed'])
        self.assertEqual(evaluate(day+86400,history)['trades'],0)
        history.extend([deal(4,2,day+4000,0),deal(5,2,day+4100,1,profit=10)])
        state2=evaluate(day+4200,history)
        self.assertTrue(state2['allowed'])
        self.assertEqual(state2['first_win'],10)
        history.extend([deal(6,3,day+4300,0),deal(7,3,day+4400,1,profit=24)])
        state3=evaluate(day+4500,history)
        self.assertTrue(state3['allowed'])
        self.assertEqual(state3['first_win'],24)
        history.extend([deal(8,4,day+4600,0),deal(9,4,day+4700,1,profit=-5)])
        state4=evaluate(day+4800,history)
        self.assertTrue(state4['allowed'])
        self.assertEqual(state4['first_win'],0)
        self.assertEqual(state4['cooldown_until'],day+3604)

    def test_prior_day_partial_fill_is_not_first_lifecycle_today(self):
        day=86400
        history=[deal(1,1,day-1,0,.5),deal(2,1,day+1,0,.5),deal(3,1,day+2,1,1,profit=10),
                 deal(4,2,day+3,0),deal(5,2,day+4,1,profit=20)]
        state=evaluate(day+5,history)
        self.assertEqual(state['trades'],1)
        self.assertEqual(state['first_win'],20)

    def test_win_exclusions_and_occupancy(self):
        history=[deal(1,1,100,0,commission=-2),deal(2,1,200,1,profit=20)]
        self.assertEqual(evaluate(300,history)['first_win'],18)
        history[-1]['reason']=4;self.assertEqual(evaluate(300,history)['first_win'],0)
        history[-1]['reason']=0;history[-1]['price']=101;self.assertEqual(evaluate(300,history)['first_win'],0)
        self.assertFalse(evaluate(300,[],pending_orders=1)['allowed'])
        self.assertFalse(evaluate(300,None)['allowed'])
        history[-1]['entry']=2;self.assertIn('reversal',evaluate(300,history)['reason'])

    def test_protection_pending_acceptance_mobile_and_no_regression(self):
        args=dict(buy=True,entry=100,original_sl=90,tp=120,current_sl=90,bid=105,ask=105.1,tick=.01,origin='EA')
        self.assertEqual(protection_stop(**args),97.5)
        self.assertEqual(args['current_sl'],90) # candidate never overwrites accepted lock
        self.assertEqual(protection_stop(**dict(args,bid=110,ask=110.1)),101)
        self.assertEqual(protection_stop(**dict(args,current_sl=102,bid=110,ask=110.1)),102)
        self.assertEqual(protection_stop(**dict(args,origin='mobile')),90)
        self.assertEqual(protection_stop(**dict(args,origin='unknown')),90)
        self.assertEqual(protection_stop(**dict(args,origin='unrecognized')),90)
        self.assertEqual(protection_stop(False,100,110,80,110,89.9,90,.01,'EA'),99)

    def test_sell_win_requires_positive_recorded_target(self):
        history=[deal(1,1,100,0),deal(2,1,200,1,profit=20,price=80)]
        history[0]['type']=1;history[1]['type']=0
        for target in (0,-1,float('nan'),float('inf')):
            for row in history:row['tp']=target
            state=evaluate(300,history)
            self.assertTrue(state['allowed'])
            self.assertEqual(state['first_win'],0)
        history[0]['tp']=80;history[1]['tp']=0
        self.assertEqual(evaluate(300,history)['first_win'],20)

    def test_weighted_partial_exit_and_prior_day_inout(self):
        day=86400*100
        partial=[deal(1,1,day+10,0,1.0,price=100),
                 deal(2,1,day+20,1,0.9,profit=90,price=118,reason=0),
                 deal(3,1,day+30,1,0.1,profit=5,price=101,reason=4)]
        state=evaluate(day+40,partial)
        self.assertTrue(state['allowed'])
        self.assertEqual(state['trades'],1)
        self.assertEqual(state['first_win'],95)
        inout=[dict(ticket=1,position_id=50,time=day-60,entry=2,type=1,volume=3.0,price=100.0,tp=80.0,profit=0,commission=0,swap=0,fee=0,reason=0),
               dict(ticket=2,position_id=50,time=day+30,entry=1,type=0,volume=2.0,price=90.0,tp=80.0,profit=20.0,commission=0,swap=0,fee=0,reason=0)]
        state_io=evaluate(day+40,inout)
        self.assertTrue(state_io['allowed'])
        self.assertEqual(state_io['trades'],0)
        self.assertEqual(state_io['first_win'],0)
        self.assertEqual(state_io['cooldown_until'],0)

    def test_replay_ohlc_ambiguity_and_version(self):
        result=replay({'events':[dict(time=100,kind='ohlc')]})
        self.assertIn('ambiguous',result['events'][0]);self.assertEqual(result['rules_version'],SPEC['rules_version'])
        event=dict(time=100,kind='review',balance=10000,risk_percent=1,commission_per_lot=100,acknowledged_lots=.05,
                   plan=dict(direction='BUY',entry=100,sl=90),broker=dict(volume_min=.01,volume_max=10,volume_step=.01,
                   free_margin=10000,tick_size=.01,tick_value=1,margin_per_lot=100))
        result=replay({'events':[event]})['events'][0]['plan']
        self.assertEqual(result['lots'],.05);self.assertEqual(result['sl'],90)
        event['plan']['sl']=90.000001
        self.assertIn('off tick',replay({'events':[event]})['events'][0]['blocked'])

    def test_privacy_nested_redactions_and_stable_alias(self):
        payload=dict(token='secret',action='full',acct=dict(login=123,server='Demo',balance=100),meta=dict(login=123),
                     trades=[dict(id=1,symbol='XAUUSD',comment='private',net=2)],stats=dict(net=2),curve=[])
        cfg=dict(sheets_token='secret',sheets_pseudonymize_account=True,sheets_redact_fields=['comment'],sheets_export_fields={'trades':['net','comment']})
        a=export_payload(payload,cfg);b=export_payload(dict(payload,action='live'),cfg)
        self.assertEqual(a['acct']['login'],b['acct']['login']);self.assertNotIn('login',a['meta'])
        self.assertEqual(a['trades'],[{'net':2}]);self.assertEqual(payload['trades'][0]['comment'],'private')
        other=export_payload(dict(payload,acct=dict(login=123,server='Other')),cfg)
        self.assertNotEqual(a['acct']['login'],other['acct']['login'])

    def test_tick_excursions_sell_ask_and_coverage(self):
        trade=dict(entry=100,exit=99,vol=1,side='sell',open=100,close=110,risk=10)
        ticks=[dict(time=101,time_msc=101000,bid=89,ask=90),dict(time=109,time_msc=109000,bid=104,ask=105)]
        result=reconstruct_ticks(trade,ticks,lambda v,e,x:e-x)
        self.assertEqual(result['mae_price'],5);self.assertEqual(result['mfe_price'],10)
        self.assertEqual(result['excursion_coverage'],.8)
        self.assertIn('not proof',result['excursion_source'])

    def test_structure_boundary_and_retirement(self):
        bars=[dict(time=i+1,low=100,high=102,close=101,completed=True) for i in range(2000)]
        zone=dict(low=99,high=100,confirmed_time=1,support=True,source='pivot')
        result=measure(dict(candles=bars,zones=[zone]));self.assertEqual(result['zones'][0]['outcome'],'intact after touch')
        bars[-1].update(low=98,close=98)
        result=measure(dict(candles=bars,zones=[zone]));self.assertEqual(result['zones'][0]['outcome'],'retired')
        bars[-1]['completed']=False
        self.assertEqual(measure(dict(candles=bars,zones=[zone]))['zones'][0]['outcome'],'intact after touch')
        older=[dict(time=1,low=98,high=102,close=98,completed=True)]
        for bar in bars:bar['time']+=1
        zone['confirmed_time']=.5
        self.assertEqual(measure(dict(candles=older+bars,zones=[zone]))['zones'][0]['outcome'],'retired')


if __name__=='__main__': unittest.main()
