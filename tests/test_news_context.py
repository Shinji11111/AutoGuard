import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import news_context as context
import news_intelligence as news

NOW = 1791201600
INS = dict(symbol='EURUSD', category='Forex', base='EUR', quote='USD', topic='', description='Euro / Dollar')


def row(**kw):
    return dict(title='US CPI', country='USD', date='2026-10-05T08:30:00-04:00', impact='High', forecast='3.0%', previous='2.9%', **kw)


def assessment(bias='BUY'):
    h = dict(bias=bias, lean='SELL' if bias == 'WAIT' else None, reasons=['Thin evidence'] if bias == 'WAIT' else [],
             score=60, count=3, publishers=2, evidence=[dict(sign=1, reason='ECB hawkish', kind='driver', published=NOW-10800), dict(sign=-1, reason='Fed hawkish')])
    return dict(instrument=INS, horizons={'day':dict(h), 'week':dict(h)})


def assessment_with_ids():
    result = assessment()
    for h in result['horizons'].values():
        for i, evidence in enumerate(h['evidence']):
            evidence['id'] = str(i)
    return result


def prices():
    return dict(available=True, bid=1.2, ask=1.201, spread_atr=.02, frames={f:dict(trend='BUY',range_atr=1, momentum_atr=1, atr=.01, bars=[dict(time=NOW-14400,close=1.19),dict(time=NOW-7200,close=1.2)]) for f in ('H1','H4')})


class ContextTests(unittest.TestCase):
    def test_news_failures_have_distinct_audit_codes(self):
        reasons = ['Weak or balanced news pressure', 'Material disagreement between drivers',
                   'Need two independent confirming events, or one event reported by a second publisher',
                   'No dated, interpretable instrument evidence in this window']
        r = assessment()
        for h in r['horizons'].values(): h['reasons'] = reasons
        context.conclusions(r, [], [], NOW, prices())
        codes = {b['code']: b['kind'] for b in r['horizons']['day']['blocker_codes']}
        for code in ('NEWS_PRESSURE', 'NEWS_DISAGREEMENT', 'NEWS_CORROBORATION'):
            self.assertEqual(codes[code], 'confirmation')
        self.assertEqual(codes['NEWS_EVIDENCE_MISSING'], 'data')

    def test_unrelated_archive_backlog_does_not_block_reviewed_decision_evidence(self):
        items=[dict(id=str(i),ai_analysis={'effects':[dict(asset='EUR',direction=1 if i==0 else -1)]}) for i in range(2)]
        d=context.conclusions(assessment_with_ids(),items,[dict(source=context.FF_SOURCE,last_success=NOW,error='')],NOW,prices(),
                              ai={'enabled':True,'pending':1})
        h=d['horizons']['day']
        self.assertEqual(h['decision'],'BUY')
        self.assertTrue(h['action_allowed'])
        self.assertTrue(h['ai_readiness']['ready'])
        self.assertEqual(h['ai_readiness']['archive_pending'],1)

    def test_fresh_tradingview_calendar_fallback_requires_currency_coverage_and_preserves_release_block(self):
        sources=[dict(source='TradingView Calendar',last_success=NOW,error=''),
                 dict(source=context.FF_SOURCE,last_success=None,error='429')]
        items=[dict(id=c,record_type='calendar',source='TradingView Calendar',currency=c,
                    title=c+' release',scheduled=NOW+7200,calendar_impact='High',last_seen=NOW) for c in ['EUR','USD']]
        d=context.conclusions(assessment(),items,sources,NOW,prices())
        self.assertEqual(d['horizons']['day']['decision'],'BUY')
        self.assertEqual(d['horizons']['day']['analysis']['calendar_providers'],['TradingView Calendar'])
        for bad_items,bad_sources in [(items[:1],sources),([dict(x,last_seen=NOW-1801) for x in items],sources),
                                     (items,[dict(sources[0],error='offline')])]:
            d=context.conclusions(assessment(),bad_items,bad_sources,NOW,prices())
            self.assertEqual(d['horizons']['day']['decision'],'NO TRADE')
        items[1]['scheduled']=NOW+1800
        d=context.conclusions(assessment(),items,sources,NOW,prices())
        self.assertEqual(d['horizons']['day']['decision'],'NO TRADE')
        self.assertIn('High-impact',d['horizons']['day']['verdict'])

    def test_broker_clock_requires_fresh_matching_ea_heartbeat(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'MQL5' / 'Files' / 'AutoGuard-status.ini'
            path.parent.mkdir(parents=True)
            path.write_text('State=ready\nLogin=123\nServer=Test\nUTC=%d\nBrokerTime=%d\n' % (NOW, NOW+10800), encoding='utf-8')
            os.utime(path, (NOW, NOW))
            mt5 = SimpleNamespace(terminal_info=lambda:SimpleNamespace(data_path=folder),
                account_info=lambda:SimpleNamespace(login=123,server='Test'))
            self.assertEqual(context.verified_broker_offset(mt5,NOW),10800)
            mt5.account_info=lambda:SimpleNamespace(login=456,server='Test')
            with self.assertRaises(ValueError):context.verified_broker_offset(mt5,NOW)
            mt5.account_info=lambda:SimpleNamespace(login=123,server='Test')
            with self.assertRaises(ValueError):context.verified_broker_offset(mt5,NOW+16)

    def test_verified_server_time_normalizes_candles_and_preserves_stale_quote_block(self):
        offset = 10800
        def bars(symbol,frame,start,count):
            end=int(NOW//frame)*frame-frame
            return [dict(time=end-(79-i)*frame+offset,close=1+i*.001,high=1+i*.001+.002,low=1+i*.001-.002) for i in range(80)]
        mt5=SimpleNamespace(symbol_info_tick=lambda s:SimpleNamespace(time=NOW+offset,bid=1.079,ask=1.0791),TIMEFRAME_H1=3600,TIMEFRAME_H4=14400,copy_rates_from_pos=bars)
        with patch('news_context.verified_broker_offset',return_value=offset):
            p=context.price_context(mt5,'EURUSD',NOW)
            self.assertTrue(p['available'],p['error'])
            self.assertEqual(p['broker_utc_offset_seconds'],offset)
            self.assertLess(p['frames']['H1']['bars'][-1]['time'],NOW)
            mt5.symbol_info_tick=lambda s:SimpleNamespace(time=NOW+offset-301,bid=1.079,ask=1.0791)
            self.assertFalse(context.price_context(mt5,'EURUSD',NOW)['available'])
        with patch('news_context.verified_broker_offset',side_effect=ValueError('unverified clock')):
            self.assertFalse(context.price_context(mt5,'EURUSD',NOW)['available'])
    def test_incomplete_ai_evidence_blocks_an_otherwise_confirmed_buy(self):
        sources = [dict(source=context.FF_SOURCE, last_success=NOW, error='')]
        result = assessment()
        for h in result['horizons'].values():
            for i, evidence in enumerate(h['evidence']):
                evidence['id'] = str(i)
        items = [dict(id='0', ai_analysis={'effects':[dict(asset='EUR',direction=1)]}), dict(id='1')]
        context.conclusions(result, items, sources, NOW, prices(), ai={'enabled': True})
        self.assertEqual(result['horizons']['day']['decision'], 'NO TRADE')
        self.assertFalse(result['horizons']['day']['action_allowed'])
        self.assertEqual(result['horizons']['day']['ai_readiness']['pending'], 1)
        items[1]['ai_analysis'] = {'effects':[dict(asset='EUR',direction=-1)]}
        result = context.conclusions(assessment_with_ids(), items, sources, NOW, prices(), ai={'enabled': True})
        self.assertEqual(result['horizons']['day']['decision'], 'BUY')
        result = context.conclusions(assessment_with_ids(), items, sources, NOW, prices(), ai={'enabled': False})
        self.assertEqual(result['horizons']['day']['decision'], 'NO TRADE')
    def test_export_timezone_forecasts_and_no_directional_vote(self):
        rows=context.parse_calendar(json.dumps([row()]).encode(),NOW)
        self.assertEqual(rows[0]['scheduled'], NOW+1800)
        self.assertIsNone(rows[0]['published'])
        self.assertEqual(rows[0]['forecast'],'3.0%')
        d=news.assess(rows,INS,[],NOW)
        self.assertEqual(d['horizons']['day']['count'],0)
        self.assertEqual(context.volatility(rows[0])['basis'],'Forex Factory')

    def test_malformed_and_naive_dates_are_skipped(self):
        r=row(); r['date']='2026-10-05T08:30:00'
        self.assertEqual(context.parse_calendar(json.dumps([r,None]).encode(),NOW),[])
        with self.assertRaises(ValueError):context.parse_calendar(b'{}',NOW)
        with self.assertRaises(ValueError):context.parse_calendar(b'x'*2_000_001,NOW)

    def test_estimates_do_not_default_unknown_to_low(self):
        for title,level in [('Fed interest rate decision','High'),('Apple cuts earnings guidance','Medium'),('Euro climbs','Low'),('Business update','Unknown')]:
            self.assertEqual(context.volatility({'title':title})['level'],level)

    def test_imminent_high_release_blocks_buy(self):
        rows=context.parse_calendar(json.dumps([row()]).encode(),NOW)
        d=context.conclusions(assessment(),rows,[dict(source=context.FF_SOURCE,last_success=NOW,error='')],NOW,prices())
        self.assertEqual(d['horizons']['day']['decision'],'NO TRADE')
        self.assertIn('High-impact',d['horizons']['day']['verdict'])

    def test_unrelated_release_does_not_block(self):
        r=row();r['country']='JPY'
        d=context.conclusions(assessment(),context.parse_calendar(json.dumps([r]).encode(),NOW),[dict(source=context.FF_SOURCE,last_success=NOW,error='')],NOW,prices())
        self.assertEqual(d['horizons']['day']['decision'],'BUY')

    def test_stale_calendar_conflicting_trends_and_spread(self):
        cases=[([],prices(),'calendar'),([dict(source=context.FF_SOURCE,last_success=NOW,error='')],dict(prices(),spread_atr=.3),'Spread')]
        p=prices();p['frames']['H4']['trend']='SELL'
        cases.append(([dict(source=context.FF_SOURCE,last_success=NOW,error='')],p,'trends'))
        for sources,price,word in cases:
            d=context.conclusions(assessment(),[],sources,NOW,price)['horizons']['day']
            self.assertEqual(d['decision'],'NO TRADE');self.assertIn(word,d['verdict'])

    def test_thin_bias_still_produces_explicit_conclusion(self):
        h=context.conclusions(assessment('WAIT'),[],[],NOW)['horizons']['day']
        self.assertEqual(h['decision'],'NO TRADE');self.assertEqual(h['directional_view'],'SELL')
        self.assertEqual(h['analysis']['bull_case'],['ECB hawkish'])
        self.assertEqual(h['analysis']['bear_case'],['Fed hawkish'])

    def test_completed_candles_and_stale_tick(self):
        def bars(symbol,frame,start,count):
            self.assertEqual(start,1)
            end=int(NOW//frame)*frame-frame
            return [dict(time=end-(79-i)*frame,close=1+i*.001,high=1+i*.001+.002,low=1+i*.001-.002) for i in range(80)]
        mt5=SimpleNamespace(symbol_info_tick=lambda s:SimpleNamespace(time=NOW,bid=1.079,ask=1.0791),TIMEFRAME_H1=3600,TIMEFRAME_H4=14400,copy_rates_from_pos=bars)
        with patch('news_context.verified_broker_offset',return_value=0):
            p=context.price_context(mt5,'EURUSD',NOW)
            self.assertTrue(p['available'],p['error']);self.assertEqual(p['frames']['H4']['trend'],'BUY')
            mt5.symbol_info_tick=lambda s:SimpleNamespace(time=NOW-301)
            self.assertFalse(context.price_context(mt5,'EURUSD',NOW)['available'])

    def test_calendar_refresh_throttled_independently_and_cached(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_intelligence.time.time',return_value=NOW):
            store=news.NewsStore(folder)
            items=context.parse_calendar(json.dumps([row()]).encode(),NOW)
            def fetch(f):return f[0],items if f[0]==context.FF_SOURCE else [],'' if f[0]==context.FF_SOURCE else 'offline'
            with patch.object(store,'fetch',side_effect=fetch) as get:
                store.refresh();first=get.call_count
                with patch('news_intelligence.time.time',return_value=NOW+31):store.refresh()
                self.assertEqual(get.call_count-first,len(news.FEEDS)-2-len(news.social_news.FEEDS)-1)
            snap=store.snapshot();self.assertEqual(len(snap['calendar']),1);self.assertEqual(snap['items'],[])
            self.assertEqual(len(news.NewsStore(folder).records),1)


if __name__ == '__main__':unittest.main()
