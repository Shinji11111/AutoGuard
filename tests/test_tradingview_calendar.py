import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import tradingview_calendar as tv
import news_intelligence as news
import news_context as context

NOW = 1791201600


class TradingViewCalendarTests(unittest.TestCase):
    def event(self, **kw):
        return dict(id='123', date='2026-10-05T12:30:00Z', country='US',
                    title='CPI', importance=1, actual=0, forecast=3, previous=2, **kw)

    def raw(self, rows):
        return json.dumps(dict(status='ok',result=rows)).encode()

    def test_values_timezone_revisions_and_no_headline_votes(self):
        first = tv.parse(self.raw([self.event()]), NOW)[0]
        revised = tv.parse(self.raw([dict(self.event(),date='2026-10-05T13:30:00Z',actual=4)]), NOW)[0]
        self.assertEqual(first['scheduled'], NOW+1800)
        self.assertEqual(first['actual'], '0')
        self.assertEqual(first['currency'], 'USD')
        self.assertEqual(first['id'], revised['id'])
        self.assertEqual(first['calendar_impact'], 'High')
        self.assertEqual(context.volatility(first)['basis'], 'TradingView')
        ins=dict(symbol='EURUSD',category='Forex',base='EUR',quote='USD',topic='',description='Euro')
        self.assertEqual(news.assess([first],ins,[],NOW)['horizons']['day']['count'],0)
        self.assertTrue(context.calendar_relevant(first,ins))
        self.assertEqual(tv.parse(self.raw([dict(self.event(), actual=None,forecast=None)]),NOW)[0]['actual'],'')

    def test_schema_limits_and_ambiguous_dates(self):
        for raw in (b'{}',b'{"status":"error","result":[]}',b'x'*2_000_001):
            with self.assertRaises(ValueError):tv.parse(raw,NOW)
        self.assertEqual(tv.parse(self.raw([None,dict(self.event(),date='bad'),dict(self.event(),date='2026-10-05T12:30:00')]),NOW),[])
        for importance,level in [(-1,'Low'),(0,'Medium'),(1,'High'),(9,'Unknown')]:
            self.assertEqual(tv.parse(self.raw([dict(self.event(),importance=importance)]),NOW)[0]['calendar_impact'],level)

    def test_public_request_no_credentials_and_failure_is_explicit(self):
        with patch('news_transport.urllib.request.urlopen',side_effect=PermissionError('Forbidden')) as get:
            with self.assertRaisesRegex(PermissionError,'Forbidden'):
                tv.fetch(NOW)
            req=get.call_args.args[0]
            self.assertEqual(req.get_header('Origin'),'https://www.tradingview.com')
            self.assertIsNone(req.get_header('Authorization'))
            self.assertIsNone(req.get_header('Cookie'))
            self.assertNotIn('countries=',req.full_url)
            with tempfile.TemporaryDirectory() as folder, patch('news_intelligence.time.time',return_value=NOW):
                label,items,error=news.NewsStore(folder).fetch((tv.SOURCE,'Macro',''))
            self.assertEqual(label,tv.SOURCE);self.assertEqual(items,[]);self.assertIn('Forbidden',error)

    def test_archive_source_isolation_and_supplemental_risk(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_intelligence.time.time',return_value=NOW):
            store=news.NewsStore(folder)
            item=tv.parse(self.raw([self.event()]),NOW)[0]
            ff=dict(item,id='ff',source=context.FF_SOURCE)
            store.records['ff']=ff
            def fetch(feed):return (feed[0],[item],'') if feed[0]==tv.SOURCE else (feed[0],[],'offline')
            with patch.object(store,'fetch',side_effect=fetch):store.refresh()
            self.assertIn('ff',store.records)
            self.assertEqual(len(store.snapshot()['calendar']),1)
            self.assertEqual(len(store.snapshot()['calendar'][0]['sources']),2)
            restored=news.NewsStore(folder)
            self.assertEqual(len(restored.records),2)
            ins=dict(symbol='EURUSD',category='Forex',base='EUR',quote='USD',topic='',description='Euro')
            result=news.assess([item],ins,[],NOW)
            result=context.conclusions(result,[item],[dict(source=context.FF_SOURCE,last_success=NOW,error='')],NOW)
            self.assertEqual(result['horizons']['day']['decision'],'NO TRADE')
            self.assertEqual(result['horizons']['day']['analysis']['imminent_events'][0]['source'],tv.SOURCE)


if __name__ == '__main__':unittest.main()
