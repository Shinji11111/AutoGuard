import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import news_advisor as advisor
import news_ai
import news_context
import news_hierarchy as hierarchy
from test_news_context import NOW, INS, assessment_with_ids, prices


def result():
    items = [dict(id=str(i), title='Public policy report '+str(i), source='Publisher', published=NOW-7200, ai_analysis=dict(effects=[dict(asset='EUR', direction=1 if i == 0 else -1)])) for i in range(2)]
    base = assessment_with_ids()
    for h in base['horizons'].values():
        h['conflict'] = False
    return news_context.conclusions(base, items,
        [dict(source=news_context.FF_SOURCE, last_success=NOW, error='')], NOW, prices(),
        ai=dict(enabled=True, pending=999))


def response(**kw):
    row = dict(verdict='BUY', confidence=60, why=['Policy and price align'],
        against=['USD policy may offset EUR strength'], invalidated_if='H4 reverses',
        uncertainties=['Expectations unknown'], expected_horizon='24h')
    row.update(kw)
    return json.dumps(row)


def send_stage(key, wire, schema, system, max_tokens, **kwargs):
    role = kwargs.get('role', 'senior')
    if role == 'critic':
        output = dict(clusters=[dict(id=c['id'], status='supported', reliability='medium',
            novelty='unknown', contradiction='absent', reasons=['Supplied public policy report'],
            cited_ids=[r['id'] for r in c['records']]) for c in wire['clusters']])
    elif role == 'context':
        output = dict(alignment=1, confirmation='confirmed', priced_in_risk='unknown',
            regime='trending', reasons=['Completed trends align'], against=['Expectations unknown'],
            cited_ids=['market:H1', 'market:H4'])
    else:
        output = json.loads(response())
    return json.dumps(output), dict(resolved_model=news_ai.FALLBACK_MODEL), 'test'


def complete_row(r):
    with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load',return_value='test-key'), patch('news_ai.time.time',return_value=NOW), patch('news_ai.REQUEST_INTERVAL',0):
        store = news_ai.NewsAI(folder)
        with patch('news_ai.request_json',side_effect=send_stage):
            store.advisory(r,analyze=True)
        return store.advisories[r['instrument']['symbol']]


class AdvisorTests(unittest.TestCase):
    def test_forex_inverse_and_equal_currency_effects(self):
        self.assertEqual(advisor.direction({'effects':[dict(asset='USD',direction=1)]}, INS), -1)
        self.assertEqual(advisor.direction({'effects':[dict(asset='EUR',direction=1),dict(asset='USD',direction=1)]}, INS), 0)
        self.assertEqual(advisor.direction({'effects':[dict(asset='EUR/USD',direction=-1)]}, INS), -1)
        self.assertEqual(advisor.direction({'effects':[dict(asset='EUR',direction=1),dict(asset='EUR',direction=-1)]}, INS), 0)

    def test_contested_neutral_and_opposite_readings_block_directional_advice(self):
        for effects in ([], [dict(asset='EUR',direction=-1)]):
            r = assessment_with_ids()
            d = news_context.conclusions(r, [dict(id='0',ai_analysis=dict(effects=effects)),
                dict(id='1',ai_analysis=dict(effects=[dict(asset='EUR',direction=-1)]))],
                [dict(source=news_context.FF_SOURCE,last_success=NOW,error='')],NOW,prices(),ai=dict(enabled=True))
            self.assertEqual(d['horizons']['day']['decision'], 'NO TRADE')
            self.assertEqual(d['horizons']['day']['ai_readiness']['contested_ids'], ['0'])

    def test_all_corroborating_reports_require_review(self):
        evidence = [dict(id='0',review_ids=['0','1'],weight=.8,sign=1)]
        report = advisor.review_coverage(INS,evidence,[dict(id='0',ai_analysis=dict(effects=[dict(asset='EUR',direction=1)]))])
        self.assertEqual(report['pending'],1)
        self.assertEqual(report['coverage_pct'],0)

    def test_private_account_and_raw_bars_are_excluded(self):
        r = result()
        r['account'] = {'login':123, 'balance':9999}
        d = json.dumps(advisor.digest(r))
        self.assertNotIn('balance',d)
        self.assertNotIn('login',d)
        self.assertNotIn('bars',d)

    def test_expiry_and_changed_checks_invalidate_but_tick_noise_preserves_review(self):
        r = result()
        row = complete_row(r)
        self.assertTrue(advisor.current(row,r,NOW)['available'])
        self.assertFalse(advisor.current(row,r,NOW+60)['available'])
        bad = dict(row, against=[])
        self.assertFalse(advisor.current(bad,r,NOW)['available'])
        r['price_analysis']['bid'] += .001
        self.assertTrue(advisor.current(row,r,NOW)['available'])
        r['price_analysis']['frames']['H1']['trend'] = 'SELL'
        self.assertFalse(advisor.current(row,r,NOW)['available'])

    def test_invalid_schema_and_attempted_check_override_are_rejected(self):
        r = result()
        row = json.loads(response())
        cases = [dict(row,confidence=True),dict(row,confidence=101),dict(row,why=[]),
                 dict(row,against=['']),dict(row,verdict='STRONG_BUY'),dict(row,extra='ignored')]
        for x in cases:
            with self.assertRaises(ValueError):advisor.validate(json.dumps(x),r,NOW)
        r['horizons']['day']['decision']='NO TRADE'
        accepted=advisor.validate(response(),r,NOW)
        self.assertEqual(hierarchy.final_gate(r,accepted,{},True)['final_verdict'],'NO_TRADE')
        row['verdict']='NO_TRADE'
        advisor.validate(json.dumps(row),r,NOW)

    def test_senior_shares_durable_budget_and_cached_review_uses_no_request(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load',return_value='test-key'), patch('news_ai.time.time',return_value=NOW), patch('news_ai.REQUEST_INTERVAL',0):
            store = news_ai.NewsAI(folder)
            with patch('news_ai.request_json',side_effect=send_stage) as send:
                self.assertTrue(store.advisory(result(),analyze=True)['available'])
                self.assertEqual(send.call_args.kwargs['role'],'senior')
                self.assertEqual(store.requests_today,3)
                self.assertTrue(store.advisory(result(),analyze=True)['available'])
                self.assertEqual(send.call_count,3)
            restored = news_ai.NewsAI(folder)
            self.assertEqual(restored.requests_today,3)
            self.assertEqual(restored.audit[-1]['role'],'senior')
            restored.requests_today=news_ai.DAILY_BUDGET
            restored.advisories={}
            restored.save()
            with patch('news_ai.request_json') as send:
                self.assertFalse(restored.advisory(result(),analyze=True)['available'])
            send.assert_not_called()

    def test_failed_senior_response_charges_attempt_without_fabricating_verdict(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load',return_value='test-key'), patch('news_ai.time.time',return_value=NOW), patch('news_ai.REQUEST_INTERVAL',0):
            store = news_ai.NewsAI(folder)
            with patch('news_ai.request_json',return_value=('bad json',{'resolved_model':news_ai.MODEL},'bad')):
                r = store.advisory(result(),analyze=True)
            self.assertFalse(r['available'])
            self.assertNotIn('verdict',r)
            self.assertEqual(news_ai.NewsAI(folder).requests_today,1)

    def test_duplicate_candles_fail_market_data_check(self):
        from types import SimpleNamespace
        mt5 = SimpleNamespace(symbol_info_tick=lambda _:SimpleNamespace(time=NOW,bid=1,ask=1.001),
            TIMEFRAME_H1=3600,TIMEFRAME_H4=14400,copy_rates_from_pos=lambda *args:
                [dict(time=NOW-3600,low=1,high=1.1,close=1.05)]*80)
        with patch('news_context.verified_broker_offset',return_value=0):
            r = news_context.price_context(mt5,'EURUSD',NOW)
        self.assertFalse(r['available'])
        self.assertIn('Duplicate',r['error'])


if __name__ == '__main__':unittest.main()
