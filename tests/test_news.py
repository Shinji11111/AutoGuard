import json
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import news_intelligence as news
import research

NOW = datetime(2026, 10, 5, 12, tzinfo=timezone.utc).timestamp()


def contract(name='EURUSD.a', base='EUR', quote='USD', description='', path='Forex'):
    return news.instrument(SimpleNamespace(name=name, currency_base=base, currency_profit=quote,
        description=description, path=path, trade_mode=4))


def story(title, source='One', age=3600):
    return dict(id=title+source, title=title, source=source, url='https://example.com/story',
        published=NOW-age, first_seen=NOW-age, last_seen=NOW, summary='', category='Forex')


class NewsTests(unittest.TestCase):
    def test_base_quote_and_pair_direction(self):
        ins=contract()
        self.assertEqual(news.impact(story('US Dollar rises'),ins)['sign'],-1)
        self.assertEqual(news.impact(story('Euro rises'),ins)['sign'],1)
        self.assertEqual(news.impact(story('EUR/USD falls as Fed turns hawkish'),ins)['sign'],-1)
        self.assertEqual(news.impact(story('Fed cuts rates'),ins)['sign'],1)
        self.assertEqual(news.impact(story('ECB raises rates'),ins)['sign'],1)
        self.assertIsNone(news.impact(story('USD/JPY rises'),ins))
        self.assertIsNone(news.impact(story('Fed says inflation rises'),ins))
        self.assertIsNone(news.impact(story('Canadian Dollar rises'),ins))
        article=story('Central bank publishes statement');article['summary']='ECB raises rates.'
        self.assertEqual(news.impact(article,ins)['sign'],1)

    def test_economic_surprise_actual_consensus_and_inverse_unemployment(self):
        ins=contract()
        for title,sign in [('US CPI 3.2% vs 3.0% expected',-1),
                           ('US CPI 2.8% vs 3.0% expected',1),
                           ('US unemployment above expectations',1),
                           ('Eurozone GDP beats expectations',1)]:
            self.assertEqual(news.impact(story(title),ins)['sign'],sign,title)
        self.assertIsNone(news.impact(story('US CPI expected to beat consensus'),ins))

    def test_cnbc_sections_are_one_publisher(self):
        items=[story('Euro rises','CNBC Markets'),story('Euro strengthens','CNBC Economy'),story('Euro surges','CNBC Investing')]
        status=[dict(source=x['source'],last_success=NOW,error='') for x in items]
        h=news.assess(items,contract(),status,NOW)['horizons']['day']
        self.assertEqual(h['publishers'],1);self.assertEqual(h['bias'],'WAIT')

    def test_abstains_on_forecast_negation_unrelated_and_conflict(self):
        ins=contract()
        for title in ('Euro may rise', 'Euro not rising', 'Oil prices surge', 'Euro expected to rise', 'Will Euro rise?'):
            self.assertIsNone(news.impact(story(title),ins),title)
        self.assertEqual(news.impact(story('Euro rises while US Dollar rises'),ins)['sign'],0)

    def test_equity_not_misclassified_as_currency_and_company_matching(self):
        ins=contract('AAPL.US','','USD','Apple Inc','Stocks\\US')
        self.assertEqual(ins['category'],'Stocks')
        self.assertEqual(news.impact(story('Apple beats earnings estimates'),ins)['sign'],1)
        self.assertIsNone(news.impact(story('Microsoft beats earnings estimates'),ins))
        self.assertIsNone(news.impact(story('US Dollar rises'),ins))
        self.assertEqual(news.impact(story('Apple cuts guidance'),ins)['sign'],-1)
        self.assertEqual(news.impact(story('Apple raises guidance'),ins)['sign'],1)

    def test_futures_commodity_supply_and_gold_rate_sensitivity(self):
        oil=contract('WTI-Z6','','USD','WTI Crude Oil December','Futures')
        self.assertEqual(oil['category'],'Futures')
        self.assertEqual(news.impact(story('Oil supply disruption threatens production'),oil)['sign'],1)
        self.assertEqual(news.impact(story('Oil inventories rise'),oil)['sign'],-1)
        gold=contract('XAUUSD.a','XAU','USD','Gold','Metals')
        self.assertEqual(news.impact(story('Fed turns hawkish'),gold)['sign'],-1)
        nasdaq=contract('USTEC','','USD','Nasdaq index','Indices')
        self.assertIsNone(news.impact(story('Dow Jones stocks surge'),nasdaq))

    def test_bias_requires_fresh_independent_evidence_and_compares_history(self):
        # Two independent drivers from two publishers (a dovish Fed, a hawkish ECB) carry a BUY.
        stories=[story('Fed turns dovish','One'),story('ECB raises rates','Two'),story('Euro rises','One'),story('Euro falls','One',2*86400)]
        status=[dict(source=x,last_success=NOW,error='') for x in ('One','Two')]
        d=news.assess(stories,contract(),status,NOW)['horizons']
        self.assertEqual(d['day']['bias'],'BUY');self.assertEqual(d['day']['drivers'],2)
        self.assertLess(d['day']['baseline_score'],0);self.assertGreater(d['day']['change'],d['day']['score']-1)
        stale=[dict(source=x,last_success=NOW-200,error='') for x in ('One','Two')]
        self.assertEqual(news.assess(stories,contract(),stale,NOW)['horizons']['day']['bias'],'WAIT')
        duplicates=[story('Euro rises',x) for x in ('One','Two','Three')]
        r=news.assess(duplicates,contract(),status,NOW)['horizons']['day']
        self.assertEqual(r['count'],1);self.assertEqual(r['publishers'],3);self.assertEqual(r['bias'],'WAIT')

    def test_price_echoes_alone_lean_but_never_reach_buy(self):
        stories=[story('Euro rises','One'),story('Euro strengthens','Two'),story('EUR/USD climbs','One')]
        status=[dict(source=x,last_success=NOW,error='') for x in ('One','Two')]
        d=news.assess(stories,contract(),status,NOW)['horizons']['day']
        self.assertEqual(d['bias'],'WAIT');self.assertEqual(d['lean'],'BUY');self.assertEqual(d['strength'],'Tentative')
        with patch.object(news,'ECHO_VOTE',1.0):
            self.assertEqual(news.assess(stories,contract(),status,NOW)['horizons']['day']['bias'],'WAIT')

    def test_one_event_confirmed_by_a_second_publisher_is_enough(self):
        status=[dict(source=x,last_success=NOW,error='') for x in ('One','Two')]
        single=news.assess([story('Fed turns hawkish','One')],contract(),status,NOW)['horizons']['day']
        self.assertEqual(single['bias'],'WAIT');self.assertEqual(single['lean'],'SELL')
        both=news.assess([story('Fed turns hawkish','One'),story('Fed turns hawkish: Powell','Two')],contract(),status,NOW)['horizons']['day']
        self.assertEqual(both['bias'],'SELL');self.assertEqual(both['count'],1);self.assertEqual(both['publishers'],2)

    def test_reworded_reports_of_one_event_cluster_instead_of_voting_twice(self):
        status=[dict(source=x,last_success=NOW,error='') for x in ('One','Two')]
        items=[story('Fed turns hawkish','One'),story('Powell turns hawkish on rates','Two',1800)]
        d=news.assess(items,contract(),status,NOW)['horizons']['day']
        self.assertEqual(d['count'],1);self.assertEqual(d['stories'],2);self.assertEqual(d['evidence'][0]['corroboration'],2)

    def test_score_reflects_evidence_mass_not_just_agreement(self):
        status=[dict(source='One',last_success=NOW,error='')]
        one=news.assess([story('Fed turns hawkish')],contract(),status,NOW)['horizons']['day']['score']
        self.assertTrue(-60<one<-20,one)   # a lone story no longer saturates at -100
        many=news.assess([story('Fed turns hawkish'),story('ECB cuts rates'),story('Euro slides to a low against the dollar')],contract(),status,NOW)['horizons']['day']['score']
        self.assertLess(many,one)

    def test_mixed_sources_and_old_story_cannot_force_trade(self):
        stories=[story('Euro rises','One'),story('Euro falls','Two'),story('Euro drops','One'),story('Euro strengthens','Two')]
        status=[dict(source=x,last_success=NOW,error='') for x in ('One','Two')]
        result=news.assess(stories,contract(),status,NOW)['horizons']['day']
        self.assertTrue(result['conflict']);self.assertEqual(result['bias'],'WAIT')
        stories=[story(t,s,2*86400) for t,s in [('Euro rises','One'),('Euro climbs','Two'),('Euro surges','One')]]
        self.assertEqual(news.assess(stories,contract(),status,NOW)['horizons']['day']['bias'],'WAIT')

    def test_rss_atom_sanitizing_undated_future_and_all_entries(self):
        xml='<rss><channel>'+''.join('<item><title>Euro rises</title><link>https://example.com/%d</link><description>&lt;b&gt;Text&lt;/b&gt;</description><pubDate>Mon, 05 Oct 2026 10:00:00 GMT</pubDate></item>'%i for i in range(100))+'</channel></rss>'
        rows=news.parse_feed(xml.encode(),'Test','Forex',NOW)
        self.assertEqual(len(rows),100);self.assertEqual(rows[0]['summary'],'Text')
        atom=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Euro rises</title><link href="https://example.com/a"/><updated>2026-10-05T10:00:00Z</updated></entry></feed>'
        self.assertEqual(len(news.parse_feed(atom,'Test','Forex',NOW)),1)
        bad=b'<rss><channel><item><title>Bad</title><link>javascript:bad</link></item><item><title>No date</title><link>https://example.com/1</link></item><item><title>Future</title><link>https://example.com/2</link><pubDate>Mon, 05 Oct 2026 14:00:00 GMT</pubDate></item></channel></rss>'
        rows=news.parse_feed(bad,'Test','Forex',NOW)
        self.assertEqual(len(rows),2);self.assertTrue(all(x['published'] is None for x in rows))

    def test_rolling_retention_and_scoped_cleanup_restart(self):
        leap=datetime(2024,4,30,tzinfo=timezone.utc).timestamp()
        self.assertEqual(leap-news.cutoff(leap),35*86400)
        with tempfile.TemporaryDirectory() as folder, patch('news_intelligence.time.time',return_value=NOW):
            store=news.NewsStore(folder)
            old=story('Old',age=70*86400);current=story('Euro rises')
            store.records={x['id']:x for x in (old,current)};store.save()
            keep=Path(folder,'trade-data.json');keep.write_text('{}')
            store.prune(NOW);store.save()
            self.assertEqual(list(store.records),[current['id']]);self.assertTrue(keep.exists())
            restored=news.NewsStore(folder)
            self.assertEqual(list(restored.records),[current['id']])
            self.assertFalse(list(Path(folder).glob('news-2026-07-*.json')))

    def test_partial_outage_persists_and_fetch_throttles(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_intelligence.time.time',return_value=NOW):
            store=news.NewsStore(folder)
            def fetch(feed):
                label=feed[0]
                return (label,[story('Euro rises',label)],'') if label=='FXStreet' else (label,[],'Offline')
            with patch.object(store,'fetch',side_effect=fetch) as get:
                store.refresh();store.refresh();self.assertEqual(get.call_count,len(news.FEEDS))
            d=store.snapshot();self.assertEqual(len(d['items']),1);self.assertFalse(d['stale']);self.assertEqual(len(d['errors']),len(news.FEEDS)-1)
            store.attempt=0
            with patch('news_intelligence.time.time',return_value=NOW+121), patch.object(store,'fetch',side_effect=lambda feed:(feed[0],[],'Offline')):
                store.refresh()
            self.assertTrue(store.snapshot()['stale']);self.assertEqual(len(store.snapshot()['items']),1)
            self.assertEqual(len(news.NewsStore(folder).snapshot()['items']),1)

    def test_checkpoints_write_only_changed_days_and_retry_failure(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_intelligence.time.time', return_value=NOW):
            store = news.NewsStore(folder)
            today, yesterday = story('Euro rises'), story('Fed turns hawkish', age=86400)
            store.records = {x['id']: x for x in (today, yesterday)}
            store.save()
            with patch('news_intelligence.os.replace', wraps=news.os.replace) as replace:
                store.save()
                self.assertEqual(replace.call_count, 0)
                store.records[today['id']] = dict(today, summary='Changed summary')
                store.save()
                self.assertEqual(replace.call_count, 1)
            store.records[today['id']]['summary'] = 'Retry me'
            stamp = store.last_checkpoint
            with patch('news_intelligence.os.replace', side_effect=OSError('disk busy')):
                store.checkpoint()
            self.assertEqual(store.last_checkpoint, stamp)
            self.assertIn('disk busy', store.archive_error)
            store.checkpoint()
            restored = news.NewsStore(folder)
            self.assertEqual(restored.records[today['id']]['summary'], 'Retry me')

    def test_refresh_buffers_between_checkpoints(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_intelligence.time.time', return_value=NOW):
            store = news.NewsStore(folder)
            store.last_checkpoint = 100
            with patch('news_intelligence.time.monotonic', return_value=101), patch.object(store, 'fetch',
                    side_effect=lambda f: (f[0], [story('Euro rises', f[0]), story('Expired headline', f[0], age=70*86400)], '')), patch.object(store, 'save') as save:
                store.refresh()
                self.assertTrue(store.records)
                self.assertTrue(all(x['published'] >= news.cutoff(NOW) for x in store.records.values()))
                save.assert_not_called()
            store.attempt = 0
            with patch('news_intelligence.time.monotonic', return_value=1000), patch.object(store, 'fetch',
                    side_effect=lambda f: (f[0], [], '')), patch.object(store, 'save') as save:
                store.refresh()
                save.assert_called_once()

    def test_assessment_requires_exact_available_broker_symbol(self):
        with tempfile.TemporaryDirectory() as folder:
            mt5=SimpleNamespace(symbol_info=lambda name:None)
            lab=research.Research(str(Path(folder,'research')),mt5,{'connected':True},threading.RLock())
            with self.assertRaisesRegex(ValueError,'unavailable'):lab.news_assessment('FAKE')

    def test_http_catalog_news_and_assessment_endpoints(self):
        import tracker
        import urllib.request
        import urllib.error
        info=SimpleNamespace(name='EURUSD.a',description='Euro / US Dollar',path='Forex',currency_base='EUR',currency_profit='USD',trade_mode=4)
        mt5=SimpleNamespace(symbol_info=lambda name:info if name==info.name else None,
            symbols_get=lambda:[info],account_info=lambda:SimpleNamespace(server='Broker-test'))
        with tempfile.TemporaryDirectory() as folder:
            lab=research.Research(folder,mt5,{'connected':True},threading.RLock())
            now=news.time.time()
            lab.news_store.records={'1':dict(story('Euro rises'),published=now-100)}
            lab.news_store.attempt=now
            server=tracker.ThreadingHTTPServer(('127.0.0.1',0),tracker.H)
            port=server.server_address[1]
            with patch.object(tracker,'LAB',lab),patch.dict(tracker.CFG,{'port':port}):
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                def get(path):
                    with urllib.request.urlopen('http://127.0.0.1:%d%s'%(port,path),timeout=5) as r:return json.load(r)
                try:
                    self.assertEqual(get('/api/research/symbols')['instruments'][0]['symbol'],'EURUSD.a')
                    self.assertEqual(len(get('/api/news')['items']),1)
                    d=get('/api/news/assessment?symbol=EURUSD.a')
                    self.assertEqual(d['horizons']['day']['bias'],'WAIT')
                    self.assertEqual(d['horizons']['day']['count'],1)
                    calibration=get('/api/news/calibration')
                    self.assertEqual(calibration['logged'],2)
                    self.assertFalse(calibration['adaptive_weights'])
                    with self.assertRaises(urllib.error.HTTPError) as error:get('/api/news/assessment?symbol=FAKE')
                    self.assertEqual(error.exception.code,400)
                finally:server.shutdown();server.server_close();thread.join()


if __name__=='__main__':unittest.main()
