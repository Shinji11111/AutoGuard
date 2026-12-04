import csv
import io
import math
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import research


def candles(n=400):
    rows = []
    for i in range(n):
        o = 100+i*.01+3*math.sin(i/12)
        c = o+.2*math.sin(i/3)
        rows.append(dict(time=1700000000+i*3600, open=o, high=max(o,c)+1, low=min(o,c)-1, close=c,tick_volume=100))
    return research.normalize(rows)


class IndicatorTests(unittest.TestCase):
    def test_stop_take_ambiguity_and_gap_fills(self):
        bars=[dict(time=i+1,open=100,high=104,low=96,close=100) for i in range(3)]
        r=research.simulate(bars,[1,1,1],1,3,10000,0,'both',1,2)
        self.assertEqual(r['journal'][0]['exit'],99)
        self.assertEqual(r['journal'][0]['reason'],'Stop loss')
        bars[1].update(high=100.5,low=99.5)
        bars[2].update(open=95,high=96,low=94,close=95)
        r=research.simulate(bars,[1,1,1],1,3,10000,0,'both',1,2)
        self.assertEqual(r['journal'][0]['exit'],95)
        self.assertEqual(r['journal'][0]['reason'],'Stop loss (gap)')
        self.assertEqual(r['trades'],1)

    def test_short_protection_and_open_live_position(self):
        bars=[dict(time=i+1,open=100,high=101,low=97,close=99) for i in range(3)]
        r=research.simulate(bars,[-1]*3,1,3,10000,0,'both',2,2)
        self.assertEqual(r['journal'][0]['exit'],98)
        self.assertEqual(r['journal'][0]['reason'],'Take profit')
        r=research.simulate(bars,[1]*3,1,3,10000,0,'both',0,0,False)
        self.assertEqual(r['trades'],0)
        self.assertEqual(r['open_position']['side'],'Long')
        self.assertEqual(r['net'],-100)

    def test_combinations_and_risk_are_causal(self):
        bars=candles()
        for mode in ('all','majority'):
            p={'indicators':[{'indicator':'ema'},{'indicator':'rsi'},{'indicator':'macd'}], 'combine':mode}
            sig,overlays=research.signals(bars,p)
            self.assertEqual(sig[:300],research.signals(bars[:300],p)[0])
            parts=[research.signals(bars,x)[0] for x in p['indicators']]
            for i,s in enumerate(sig):
                votes=[x[i] for x in parts];threshold=3 if mode=='all' else 2
                self.assertEqual(s,1 if votes.count(1)>=threshold else -1 if votes.count(-1)>=threshold else 0)
            r=research.legacy_run(bars,dict(p,stop_pct=1,take_pct=2,automatic=True))
            self.assertEqual(r['tested'],44)
            self.assertAlmostEqual(sum(t['net'] for t in r['full']['journal']),r['full']['net'],places=2)
        for p in ({'stop_pct':-1},{'take_pct':'nan'},{'indicators':[{'indicator':'ema'}]},{'indicators':[{'indicator':'ema'},{'indicator':'rsi'}],'combine':'bad'}):
            with self.assertRaises(ValueError):research.legacy_run(bars,p)

    def test_sma_and_ema_seed(self):
        self.assertEqual(research.sma([1,2,3,4], 3), [None,None,2,3])
        self.assertEqual(research.ema([1,2,3,4], 3), [None,None,2,3])

    def test_all_indicators_are_causal(self):
        bars = candles()
        for p in research.candidates():
            with self.subTest(p=p):
                sig, _ = research.signals(bars, p)
                short, _ = research.signals(bars[:300], p)
                self.assertEqual(sig[:300], short)

    def test_next_open_fill_and_costs(self):
        bars = [dict(time=i+1,open=o,close=c) for i,(o,c) in enumerate([(100,100),(110,120),(130,140)])]
        r = research.simulate(bars,[1,0,0],1,3,10000,10,'both')
        trade = r['journal'][0]
        self.assertEqual(trade['entry'],110)
        self.assertEqual(trade['exit'],130)
        expected = 10000/110*20-10-10000/110*130*.001
        self.assertAlmostEqual(r['net'],expected,places=2)
        self.assertAlmostEqual(r['curve'][-1][1],10000+r['net'],places=2)

    def test_long_only_ignores_short_signals(self):
        r = research.simulate(candles(),[-1]*400,1,400,10000,2,'long')
        self.assertEqual(r['trades'],0)
        self.assertEqual(r['return_pct'],0)

    def test_final_liquidation_and_trade_net_reconcile(self):
        bars = candles()
        r = research.legacy_run(bars,{'indicator':'ema'})['full']
        self.assertAlmostEqual(sum(t['net'] for t in r['journal']),r['net'],places=2)
        self.assertAlmostEqual(r['curve'][-1][1],10000+r['net'],places=2)
        self.assertAlmostEqual((r['benchmark_curve'][-1][1]/10000-1)*100,r['benchmark_pct'],places=3)

    def test_validation_does_not_change_training_rank(self):
        bars = candles()
        altered = [dict(b) for b in bars]
        for i in range(280,400):
            for k in ('open','high','low','close'): altered[i][k] *= 2+(i-280)/10
        a = research.legacy_run(bars,{'automatic':True})
        b = research.legacy_run(altered,{'automatic':True})
        self.assertEqual(a['tested'],44)
        self.assertEqual([x['parameters'] for x in a['rankings']],[x['parameters'] for x in b['rankings']])
        self.assertEqual(a['rankings'][0]['training'],b['rankings'][0]['training'])
        self.assertNotEqual(a['validation']['return_pct'],b['validation']['return_pct'])

    def test_invalid_inputs(self):
        for p in ({'capital':'nan'},{'cost_bps':101},{'direction':'invalid'},{'fast':30,'slow':20},{'indicator':'unknown'},{'period':2.5,'indicator':'rsi'}):
            with self.subTest(p=p), self.assertRaises(ValueError): research.legacy_run(candles(),p)

    def test_duplicate_and_invalid_candles(self):
        for kind in ('duplicate','range','nan'):
            bars = candles(100)
            if kind == 'duplicate': bars[1]['time']=bars[0]['time']
            if kind == 'range': bars[0]['high']=1
            if kind == 'nan': bars[0]['close']=float('nan')
            with self.subTest(kind=kind), self.assertRaises(ValueError): research.normalize(bars)

    def test_mt5_tab_separated_csv(self):
        text='<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>\n'
        text+=''.join('2024.01.%02d\t%02d:00:00\t100\t102\t99\t101\t25\t0\t2\n' % (i//24+1,i%24) for i in range(100))
        bars=research.parse_csv(text)
        self.assertEqual(len(bars),100)
        self.assertEqual(bars[0]['tick_volume'],25)
        self.assertEqual(bars[0]['time'],1704067200)

    def test_dataset_roundtrip_and_path_guard(self):
        with tempfile.TemporaryDirectory() as folder:
            lab=research.Research(folder,None,{'connected':False},threading.RLock())
            meta=lab.load({'source':'sample'})
            self.assertEqual(meta['source'],'sample')
            exported=lab.export(meta['id']).decode()
            self.assertEqual(research.parse_csv(exported),lab.dataset(meta['id'])['bars'])
            self.assertEqual(lab.datasets()[0]['id'],meta['id'])
            with self.assertRaises(ValueError): lab.dataset('../config')
            with self.assertRaises(ValueError): lab.load({'source':'mt5'})

    def fake_mt5(self, count=9000):
        class Scalar:
            def __init__(self,x): self.x=x
            def item(self): return self.x
            def __int__(self): return int(self.x)
        class MT5:
            TIMEFRAME_H1=16385
            login=123
            balance=12500
            currency="USD"
            history=candles(count)
            current=candles(count+1)[-1]
            def symbol_select(self,*args): return True
            def copy_rates_from_pos(self,*args):
                self.request=args
                bars=[self.current] if args[-1]==1 else self.history[-1999:]+[self.current]
                return [{k:Scalar(v) for k,v in b.items()} for b in bars]
            def copy_rates_range(self,*args):
                self.range_request=args
                return [{k:Scalar(v) for k,v in b.items()} for b in self.history]
            def account_info(self): return type('Account',(),{'server':'Broker','login':self.login,'balance':self.balance,'currency':self.currency})()
            def symbol_info_tick(self,symbol): return type('Tick',(),{'time':self.current['time'],'bid':100,'ask':100.1})()
            def positions_get(self,**kw): return ()
        return MT5()

    def test_saved_history_reuse_refresh_and_account_isolation(self):
        import os
        with tempfile.TemporaryDirectory() as folder:
            mt5=self.fake_mt5();lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
            request=dict(symbol='EURUSD',timeframe='H1')
            meta=lab.load(request);path=Path(folder)/(meta['id']+'.json')
            content=path.read_bytes();stamp=path.stat().st_mtime_ns
            with patch.object(mt5,'copy_rates_range',side_effect=AssertionError('No duplicate fetch')):
                again=lab.load(request)
                self.assertTrue(again['reused']);self.assertEqual(again['id'],meta['id'])
            refreshed=lab.load(dict(request,refresh=True))
            self.assertTrue(refreshed['reused']);self.assertEqual(path.read_bytes(),content)
            self.assertEqual(path.stat().st_mtime_ns,stamp)
            mt5.history[-1]['high']+=1
            changed=lab.load(dict(request,refresh=True))
            self.assertEqual(changed['id'],meta['id']);self.assertNotEqual(path.read_bytes(),content)
            self.assertEqual(len(list(Path(folder).glob('[a-f0-9]'*32+'.json'))),1)
            mt5.login+=1
            other=lab.load(request);self.assertNotEqual(other['id'],meta['id'])

    def test_next_day_download_fetches_only_new_closed_candles(self):
        with tempfile.TemporaryDirectory() as folder:
            mt5=self.fake_mt5();lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
            first=lab.load(dict(symbol='EURUSD',timeframe='H1'))
            before=lab.dataset(first['id'])
            future=candles(9025)
            mt5.history=future[:-1];mt5.current=future[-1]
            with patch.object(mt5,'copy_rates_range',wraps=mt5.copy_rates_range) as fetch:
                second=lab.load(dict(symbol='EURUSD',timeframe='H1'))
            fetch.assert_called_once()
            symbol,frame,start,end=fetch.call_args.args
            self.assertEqual(int(start.timestamp()),first['last']+3600)
            self.assertEqual(int(end.timestamp())-int(start.timestamp())+1,86400)
            self.assertEqual(second['id'],first['id'])
            self.assertEqual(second['last'],first['last']+86400)
            self.assertLess(second['last'],mt5.current['time'])
            self.assertEqual(len(list(lab.history_files())),1)
            saved={b['time']:b for b in lab.dataset(first['id'])['bars']}
            for b in before['bars']:
                if b['time'] in saved:self.assertEqual(saved[b['time']],b)

    def test_incremental_one_candle_and_failed_fetch_preserve_saved_file(self):
        with tempfile.TemporaryDirectory() as folder:
            mt5=self.fake_mt5();lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
            first=lab.load(dict(symbol='EURUSD',timeframe='H1'))
            future=candles(9002);mt5.history=future[:-1];mt5.current=future[-1]
            second=lab.load(dict(symbol='EURUSD',timeframe='H1'))
            self.assertEqual(second['last'],first['last']+3600)
            path=Path(folder)/(first['id']+'.json');original=path.read_bytes()
            mt5.current=candles(9003)[-1]
            with patch.object(mt5,'copy_rates_range',return_value=None):
                with self.assertRaisesRegex(ValueError,'missing history'):
                    lab.load(dict(symbol='EURUSD',timeframe='H1'))
            self.assertEqual(path.read_bytes(),original)

    def test_empty_missing_interval_does_not_rewrite_or_fabricate(self):
        with tempfile.TemporaryDirectory() as folder:
            mt5=self.fake_mt5();lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
            first=lab.load(dict(symbol='EURUSD',timeframe='H1'))
            path=Path(folder)/(first['id']+'.json');stamp=path.stat().st_mtime_ns
            mt5.current=candles(9025)[-1]
            with patch.object(mt5,'copy_rates_range',return_value=[]),patch.object(lab,'write_history',side_effect=AssertionError('No rewrite')):
                second=lab.load(dict(symbol='EURUSD',timeframe='H1'))
            self.assertTrue(second['reused']);self.assertEqual(first['last'],second['last'])
            self.assertEqual(path.stat().st_mtime_ns,stamp)

    def test_demo_real_and_unknown_origin_labels(self):
        from types import SimpleNamespace
        self.assertEqual(research.Research.account_kind(SimpleNamespace(trade_mode=0)),'Demo')
        self.assertEqual(research.Research.account_kind(SimpleNamespace(trade_mode=2)),'Real')
        self.assertEqual(research.Research.account_kind(SimpleNamespace(trade_mode=1)),'Contest')
        self.assertEqual(research.Research.account_kind(SimpleNamespace()),'Unknown')
        with tempfile.TemporaryDirectory() as folder:
            mt5=self.fake_mt5();base=mt5.account_info()
            account=SimpleNamespace(**vars(type(base)))
            account.trade_mode=0
            with patch.object(mt5,'account_info',return_value=account):
                lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
                meta=lab.load(dict(symbol='EURUSD',timeframe='H1'))
            self.assertEqual(meta['account_type'],'Demo');self.assertEqual(meta['data_origin'],'MT5 broker history')

    def test_exact_duplicate_cleanup_preserves_distinct_data_and_old_ids(self):
        import json
        with tempfile.TemporaryDirectory() as folder:
            lab=research.Research(folder,self.fake_mt5(),{'connected':True},threading.RLock())
            meta=lab.load(dict(symbol='EURUSD',timeframe='H1'))
            original=lab.dataset(meta['id'])
            duplicate=json.loads(json.dumps(original));duplicate['meta'].update(id='a'*32,saved_at=meta['saved_at']-1)
            distinct=json.loads(json.dumps(original));distinct['meta']['id']='b'*32;distinct['bars'][0]['high']+=1
            for data in (duplicate,distinct):lab.write_history(data['meta']['id'],data)
            extra=Path(folder)/'trade-record.json';extra.write_text('{"trade":1}')
            report=lab.cleanup_duplicates()
            self.assertEqual(report['removed'],['a'*32+'.json'])
            self.assertGreater(report['bytes_reclaimed'],0)
            self.assertEqual(lab.dataset('a'*32),original)
            self.assertTrue((Path(folder)/('b'*32+'.json')).exists());self.assertTrue(extra.exists())
            self.assertEqual(lab.cleanup_duplicates()['removed'],[])

    def test_identical_csv_import_does_not_write_again(self):
        with tempfile.TemporaryDirectory() as folder:
            lab=research.Research(folder,None,{'connected':False},threading.RLock())
            rows=candles(100);buf=io.StringIO();writer=csv.DictWriter(buf,fieldnames=research.FIELDS)
            writer.writeheader();writer.writerows(rows)
            p=dict(source='csv',symbol='EURUSD',timeframe='H1',csv=buf.getvalue())
            first=lab.load(p)
            with patch.object(lab,'write_history',side_effect=AssertionError('No duplicate write')):
                second=lab.load(p)
            self.assertEqual(first['id'],second['id']);self.assertTrue(second['reused'])

    def test_saved_mt5_test_does_not_download_or_require_original_account(self):
        with tempfile.TemporaryDirectory() as folder:
            mt5=self.fake_mt5();lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
            meta=lab.load({'symbol':'EURUSD','timeframe':'H1'})
            old=lab.dataset(meta['id']);mt5.login=456
            with patch.object(lab,'load',side_effect=AssertionError('No implicit downloads')),patch('research.run',return_value={}) as run:
                result=lab.run_dataset({'dataset':meta['id']})
            self.assertEqual(run.call_args.args[0],old['bars'])
            self.assertEqual(run.call_args.args[1]['timeframe'],'H1')
            self.assertEqual(result['dataset'],old['meta'])
            self.assertEqual(lab.dataset(meta['id']),old)

    def test_higher_timeframe_csv_cannot_be_relabelled_as_m1(self):
        with tempfile.TemporaryDirectory() as folder:
            lab=research.Research(folder,None,{'connected':False},threading.RLock())
            d=dict(meta=dict(source='csv',timeframe='H1'),bars=candles())
            with patch.object(lab,'dataset',return_value=d),patch('research.run',return_value={}) as run:
                lab.run_dataset({'dataset':'a'*32,'timeframe':'M1'})
            self.assertEqual(run.call_args.args[1]['timeframe'],'H1')

    def test_mt5_year_request_excludes_forming_bar(self):
        with tempfile.TemporaryDirectory() as folder:
            mt5=self.fake_mt5()
            lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
            meta=lab.load({'symbol':'EURUSD.a','timeframe':'H1','count':200})
            symbol,frame,start,end=mt5.range_request
            self.assertEqual((symbol,frame),('EURUSD.a',16385))
            self.assertEqual(start.tzinfo,research.timezone.utc)
            self.assertGreaterEqual((end-start).total_seconds(),research.YEAR_SECONDS)
            self.assertLess(end.timestamp(),mt5.current['time'])
            self.assertGreaterEqual(meta['coverage_days'],365)
            self.assertGreaterEqual(meta['count'],8760)
            self.assertLess(meta['last'],mt5.current['time'])

    def test_mt5_short_history_is_rejected_without_saving(self):
        with tempfile.TemporaryDirectory() as folder:
            mt5=self.fake_mt5(2000)
            lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
            with self.assertRaisesRegex(ValueError,'365 days'): lab.load({'symbol':'EURUSD'})
            self.assertEqual(lab.datasets(),[])

    def test_large_intraday_dataset_and_csv_roundtrip(self):
        bars=candles(21000)
        self.assertEqual(len(bars),21000)
        buf=io.StringIO();writer=csv.DictWriter(buf,fieldnames=research.FIELDS)
        writer.writeheader();writer.writerows(bars)
        self.assertEqual(research.parse_csv(buf.getvalue()),bars)

    def test_saved_review_uses_download_directly_while_offline(self):
        with tempfile.TemporaryDirectory() as folder:
            state={'connected':True}
            lab=research.Research(folder,self.fake_mt5(),state,threading.RLock())
            meta=lab.load({'symbol':'EURUSD'})
            saved=lab.dataset(meta['id'])
            state['connected']=False
            with patch('research.run',side_effect=AssertionError('Review must not run a test')):
                review=lab.review(meta['id'])
            self.assertEqual(review['dataset'],meta)
            self.assertEqual(review['replay']['bars'],saved['bars'])
            self.assertEqual(review['replay']['journal'],[])
            self.assertEqual(review['replay']['overlays'],[])
            self.assertTrue(review['review_only'])
            self.assertEqual(lab.dataset(meta['id']),saved)
            with self.assertRaises(ValueError):lab.review('../bad')

    def test_review_endpoint_offline_and_simulated_live_endpoint_removed(self):
        import json
        import urllib.request
        import urllib.error
        import tracker
        with tempfile.TemporaryDirectory() as folder:
            state={'connected':True}
            lab=research.Research(folder,self.fake_mt5(),state,threading.RLock())
            meta=lab.load({'symbol':'EURUSD'})
            state['connected']=False
            server=tracker.ThreadingHTTPServer(('127.0.0.1',0),tracker.H)
            port=server.server_address[1]
            with patch.object(tracker,'LAB',lab),patch.dict(tracker.CFG,{'port':port}):
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                tracker.TEST_LOCK.acquire()
                try:
                    with urllib.request.urlopen('http://127.0.0.1:%d/api/research/review?id=%s' % (port,meta['id']),timeout=5) as response:
                        result=json.load(response)
                        self.assertTrue(result['review_only'])
                        self.assertEqual(len(result['replay']['bars']),meta['count'])
                    req=urllib.request.Request('http://127.0.0.1:%d/api/research/live' % port,
                        data=b'{}',headers={'Content-Type':'application/json','X-AutoGuard':'1'})
                    with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req,timeout=5)
                    self.assertEqual(error.exception.code,404)
                finally:
                    tracker.TEST_LOCK.release();server.shutdown();server.server_close();thread.join()

    def test_download_period_is_configurable_and_persisted(self):
        with tempfile.TemporaryDirectory() as folder:
            mt5=self.fake_mt5(18000);lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
            meta=lab.load({'symbol':'EURUSD','years':2})
            self.assertEqual(meta['years'],2)
            self.assertGreaterEqual(meta['requested_end']-meta['requested_start'],2*research.YEAR_SECONDS)
            start=research.datetime.fromtimestamp(mt5.history[0]['time'],research.timezone.utc).strftime('%Y-%m-%d')
            end=research.datetime.fromtimestamp(mt5.history[-1]['time'],research.timezone.utc).strftime('%Y-%m-%d')
            custom=lab.load({'symbol':'EURUSD','start_date':start,'end_date':end})
            self.assertEqual(custom['start_date'],start)
            self.assertEqual(custom['end_date'],end)
            self.assertEqual(mt5.range_request[2].strftime('%Y-%m-%d'),start)
            self.assertLess(mt5.range_request[3].timestamp(),mt5.current['time'])
            with self.assertRaisesRegex(ValueError,'365 days'):
                lab.load({'start_date':end,'end_date':end})
            with self.assertRaises(ValueError):lab.load({'years':.5})
            with self.assertRaisesRegex(ValueError,'valid download dates'):
                lab.load({'start_date':'garbage','end_date':end})
            with self.assertRaisesRegex(ValueError,'selected range'):
                lab.load({'years':3})

    def test_exact_year_daily_range_counts_the_last_closed_candle(self):
        with tempfile.TemporaryDirectory() as folder:
            mt5=self.fake_mt5(365);mt5.TIMEFRAME_D1=16408
            start=int(research.datetime(2025,1,1,tzinfo=research.timezone.utc).timestamp())
            for i,b in enumerate(mt5.history): b['time']=start+i*86400
            mt5.current['time']=start+365*86400
            lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
            meta=lab.load({'symbol':'EURUSD','timeframe':'D1','start_date':'2025-01-01','end_date':'2025-12-31'})
            self.assertEqual(meta['coverage_days'],365)
            self.assertEqual(meta['count'],365)
            self.assertEqual(lab.run_dataset({'execution_model':'legacy','dataset':meta['id']})['account']['balance'],12500)

    def test_historical_cash_targets_follow_simulated_balance(self):
        bars=[dict(time=i+1,open=100,close=100,high=102,low=100) for i in range(4)]
        result=research.simulate(bars,[1]*4,1,4,10000,0,'both',1,2)
        first,second=result['journal'][:2]
        self.assertEqual(first['balance_at_entry'],10000)
        self.assertEqual(first['stop_amount'],100)
        self.assertEqual(first['take_amount'],200)
        self.assertEqual(first['net'],200)
        self.assertEqual(second['balance_at_entry'],10200)
        self.assertEqual(second['stop_amount'],102)
        self.assertEqual(second['take_amount'],204)
        self.assertAlmostEqual(abs(second['sl']-second['entry'])*second['units'],102)
        self.assertAlmostEqual(abs(second['tp']-second['entry'])*second['units'],204)

    def test_tests_use_current_broker_balance_and_ignore_client_capital(self):
        with tempfile.TemporaryDirectory() as folder:
            mt5=self.fake_mt5();lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
            meta=lab.load({'symbol':'EURUSD'})
            result=lab.run_dataset({'execution_model':'legacy','dataset':meta['id'],'capital':999999,'stop_pct':1,'take_pct':2})
            self.assertEqual(result['risk']['initial_balance'],12500)
            self.assertEqual(result['account']['currency'],'USD')
            mt5.balance=500
            result=lab.run_dataset({'execution_model':'legacy','dataset':meta['id'],'capital':999999,'stop_pct':1,'take_pct':2})
            self.assertEqual(result['risk']['initial_balance'],500)
            trade=result['full']['journal'][0]
            self.assertEqual(trade['stop_amount'],5)
            self.assertEqual(trade['take_amount'],10)
            mt5.login=456
            self.assertEqual(lab.run_dataset({'execution_model':'legacy','dataset':meta['id']})['account']['balance'],500)

    def test_missing_broker_balance_does_not_fall_back_to_manual_capital(self):
        with tempfile.TemporaryDirectory() as folder:
            mt5=self.fake_mt5();lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
            mt5.balance=0
            with self.assertRaisesRegex(ValueError,'balance'):lab.account_balance()
            mt5.balance=float('nan')
            with self.assertRaisesRegex(ValueError,'balance'):lab.account_balance()

    def test_news_cache_and_outage_preserve_headlines(self):
        with tempfile.TemporaryDirectory() as folder:
            lab=research.Research(folder,None,{},threading.RLock())
            now=research.time.time()
            saved={'id':'saved','title':'Saved news','url':'https://example.com/news','source':'BBC Business',
                   'published':now,'first_seen':now,'last_seen':now,'summary':''}
            lab.news_store.records={'saved':saved}
            with patch.object(lab.news_store,'fetch',side_effect=lambda feed:(feed[0],[],'offline')) as fetch:
                lab.news_store.refresh()
                n=lab.news()
                self.assertEqual(n['items'],[dict(saved,volatility=research.news_context.volatility(saved))])
                self.assertTrue(n['stale'])
                self.assertEqual(len(n['errors']),len(research.news_intelligence.FEEDS))
                lab.news()
                self.assertEqual(fetch.call_count,len(research.news_intelligence.FEEDS))


if __name__=='__main__': unittest.main()
