import sys
import unittest
import os,tempfile
from pathlib import Path
from types import SimpleNamespace as NS
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src/tracker'))
import costs
from tradeplan import size, PlanError


class CostContractTests(unittest.TestCase):
    def test_ea_policy_identity_freshness_version_and_spread(self):
        from live_policy import read,spread
        from live_rules import SPEC
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'build-output') as directory:
            path=Path(directory)/'MQL5/Files/AutoGuard-status.ini';path.parent.mkdir(parents=True)
            now=10_000_000
            broker=NS(terminal_info=lambda:NS(data_path=directory))
            account=NS(login=123,server='Demo')
            report=dict(Login='123',Server='Demo',Session='current',DataPath=directory,Protocol=SPEC['protocol_version'],Rules=SPEC['rules_version'],
                        ExecutionAllowancePerLot=2,MaxSpreadPoints=50,MaxSpreadStopPercent=20,FirstWinNet=24,RuleDayUTC=int(now//86400)*86400,
                        CommissionPerLot=7,Symbol='EURUSD',SpreadProfiles='Demo|EURUSD|30|10')
            def save():
                path.write_text('\n'.join(k+'='+str(v) for k,v in report.items()),encoding='utf-8');os.utime(path,(now,now))
            save();policy=read(broker,account,now)
            self.assertEqual(spread(policy,'Demo','EURUSD'),(30,10,'broker/symbol override'))
            self.assertEqual(spread(policy,'Other','EURUSD'),(50,20,'default'))
            for key,value in [('Login','456'),('Server','Other'),('Protocol','old'),('Rules','old'),('Session',''),('DataPath',str(Path(directory)/'other')),('RuleDayUTC',0)]:
                old=report[key];report[key]=value;save()
                with self.assertRaises(ValueError):read(broker,account,now)
                report[key]=old
            save()
            with self.assertRaises(ValueError):read(broker,account,now+11)
            with self.assertRaises(ValueError):read(broker,account,now-1)

    def test_total_risk_and_minimum_only(self):
        plan = dict(entry=100, sl=90, distance=10, rr=2)
        def sized(budget=100, **kwargs):
            return size(plan,budget,.01,10,.01,10000,1,100,lambda v,e:100*v,
                        commission=100,cost_aware=True,execution_allowance=100,**kwargs)
        result=sized()
        self.assertEqual(result['lots'], .08)
        self.assertEqual(result['projected_loss'],80)
        self.assertEqual(result['estimated_costs'],16)
        self.assertEqual(result['total_estimated_risk'],96)
        self.assertEqual(sized(first_win=20)['lots'],.01)
        self.assertEqual(sized(first_win=12)['lots'],.01)
        with self.assertRaises(PlanError): sized(first_win=11.99)
        with self.assertRaises(PlanError): sized(budget=11.99, first_win=20)

    def test_identity_freshness_partial_costs(self):
        account=NS(login=123,server='Demo',currency='USD')
        now=10_000_000
        def deal(entry,volume,cost,time=now,symbol='XAUUSD'):
            return NS(entry=entry,volume=volume,commission=cost,fee=0,time=time,
                      symbol=symbol,type=0 if entry==0 else 1,position_id=1)
        broker=NS(account_info=lambda:account)
        broker.history_deals_get=lambda *args:[deal(0,2,-6),deal(1,1,-3),deal(1,1,-3)]
        result=costs.estimate(broker,account,'XAUUSD',now)
        self.assertEqual(result['per_lot'],6)
        self.assertEqual(result['server'],'Demo')
        with self.assertRaises(ValueError): costs.estimate(broker,account,'EURUSD',now)
        with self.assertRaises(ValueError): costs.estimate(broker,account,'XAUUSD',now+30*86400+1)
        broker.history_deals_get=lambda *args:[deal(0,2,-6),deal(1,1,-3)]
        with self.assertRaises(ValueError): costs.estimate(broker,account,'XAUUSD',now)
        self.assertEqual(costs.estimate(broker,account,'XAUUSD',now,0)['per_lot'],0)

    def test_unknown_cost_and_no_double_spread(self):
        plan=dict(entry=101,sl=90,distance=11,rr=2,spread=1)
        args=(plan,100,.01,10,.01,10000,1,100,lambda v,e:100*v)
        with self.assertRaises(PlanError):size(*args,commission=-1,cost_aware=True)
        result=size(*args,commission=0,cost_aware=True)
        self.assertEqual(result['lots'],.09)
        self.assertEqual(result['total_estimated_risk'],99)


if __name__=='__main__': unittest.main()
