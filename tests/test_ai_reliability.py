"""Regression tests for AI reliability, routing, token budgets, batching, and event/asset logic."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import news_advisor as advisor
import news_ai as ai
import news_events
import news_hierarchy as hierarchy
from strategy_maker.ai import interpret as sm_interpret
from test_news_advisor import NOW, complete_row, response, result, send_stage
from test_news_ai import story, structured_output


class AIReliabilityTests(unittest.TestCase):
    def test_role_budgets_and_provider_schema_cleaning(self):
        for role, cfg in ai.ROLE_CONFIG.items():
            self.assertTrue(all(m.endswith(':free') for m in cfg['models']), role)
            self.assertEqual(len(set(cfg['models'])), len(cfg['models']), role)
        cleaned = ai.provider_schema(sm_interpret.REQUEST_SCHEMA)
        self.assertNotIn('$schema', json.dumps(cleaned))
        self.assertNotIn('uniqueItems', json.dumps(cleaned))
        seen_tokens = {}

        def capture(*args, **kwargs):
            seen_tokens[kwargs.get('role')] = args[4]
            return send_stage(*args, **kwargs)

        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', return_value=NOW), patch('news_ai.REQUEST_INTERVAL', 0):
            store = ai.NewsAI(folder)
            with patch('news_ai.request_json', side_effect=capture):
                row = store.advisory(result(), analyze=True)
            self.assertTrue(row['available'])
        self.assertGreaterEqual(seen_tokens['context'], 8192)
        self.assertGreaterEqual(seen_tokens['senior'], 8192)
        self.assertGreater(seen_tokens['context'], ai.ROLE_CONFIG['context']['reasoning']['max_tokens'] * 2)
        self.assertGreater(seen_tokens['senior'], ai.ROLE_CONFIG['senior']['reasoning']['max_tokens'] * 2)

    def test_bulk_coalescing_defers_small_routine_drips_but_not_urgent_or_focused(self):
        routine = dict(story('routine-1'), title='Company quarterly recap', first_seen=NOW - 10, published=NOW - 10)
        urgent = dict(story('urgent-1'), title='US CPI inflation surprise', first_seen=NOW - 10, published=NOW - 10)
        old_routine = dict(story('old-1'), title='Company quarterly recap', first_seen=NOW - 400, published=NOW - 400)
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', return_value=NOW), patch('news_ai.REQUEST_INTERVAL', 0):
            store = ai.NewsAI(folder)
            def respond(key, batch, **kwargs):
                return ai.validate(json.dumps(dict(items=[dict(id=x['id'], summary='Summary', evidence=x['title'],
                    uncertainty='Headline only', relevance=50, impact=40, confidence=60, event_type='other',
                    expected_horizon='24h', effects=[]) for x in batch])), batch), {}, 'gen'
            with patch('news_ai.request', side_effect=respond) as send:
                store.refresh([routine], single_batch=True, coalesce_seconds=300)
                send.assert_not_called()
                store.prioritize([routine['id']])
                store.refresh([routine], single_batch=True, coalesce_seconds=300)
                self.assertEqual(send.call_count, 1)
                store.refresh([urgent], single_batch=True, coalesce_seconds=300)
                self.assertEqual(send.call_count, 2)
                store.refresh([old_routine], single_batch=True, coalesce_seconds=300)
                self.assertEqual(send.call_count, 3)

    def test_fenced_json_decoded_across_bulk_hierarchy_and_strategy_maker(self):
        rec = story('f1')
        fenced_bulk = '```json\n' + structured_output([rec]) + '\n```'
        decoded = ai.decode_structured(fenced_bulk, {'r0': 'f1'})
        self.assertIn('f1', ai.validate(decoded, [rec]))

        r = result()
        wire = hierarchy.critic_input(r)
        raw_critic = send_stage(None, wire, None, None, 0, role='critic')[0]
        self.assertEqual(len(hierarchy.validate_critic('```json\n' + raw_critic + '\n```', wire)['clusters']), len(wire['clusters']))

        stages = complete_row(r)['stages']
        cwire = hierarchy.context_input(r, stages['critic'])
        raw_ctx = send_stage(None, cwire, None, None, 0, role='context')[0]
        self.assertEqual(hierarchy.validate_context('```json\n' + raw_ctx + '\n```', cwire)['confirmation'], 'confirmed')

        self.assertEqual(advisor.validate('```json\n' + response() + '\n```', r, NOW)['verdict'], 'BUY')

        sample_sm = dict(bias='bullish', confidence=65, market_regime_summary='Trend',
            strategy=dict(type='Pullback', entry_conditions=['Above EMA'], entry_zone='1.10',
                stop_loss='1.09', take_profits=['1.12'], invalidation='Close below 1.09', timeframe_to_trade='H1'),
            key_risks=['CPI'], what_would_change_my_mind=['Break 1.09'], plain_english_summary='Summary', rules=None)
        parsed = sm_interpret.parse('```json\n' + json.dumps(sample_sm) + '\n```')
        self.assertIsNone(parsed['raw'])
        self.assertEqual(parsed['warning'], '')
        self.assertIsNone(parsed['rules'])
        self.assertIn('did not supply machine-readable rules', parsed['rules_warning'])
        self.assertNotIn('missing or unexpected fields', parsed['rules_warning'])

    def test_news_events_blocks_inverted_against_exotic_slash_and_dismissed_selloff(self):
        ev1 = news_events.extract(dict(
            title='Indian Rupee: RBI hikes to support gains against US Dollar - Commerzbank',
            summary='Expected RBI tightening should support INR against USD.'))
        self.assertFalse(any(e['effects'].get('ccy:USD', 0) > 0 for e in ev1), ev1)

        ev2 = news_events.extract(dict(
            title='Singapore Dollar: Consolidation bias within tight band against US Dollar - UOB',
            summary='USD/SGD has slipped into a short-term consolidation after failing to extend gains above 1.2919.'))
        self.assertFalse(any('ccy:USD' in e['effects'] for e in ev2), ev2)

        ev3 = news_events.extract(dict(
            title='Singapore raised its growth forecast as AI boom delivers a lift, defying the drag from higher oil prices and the recent tech selloff in the stock market',
            summary=''))
        self.assertFalse(any(e['etype'] == 'risk' and e['effects'].get('gold', 0) > 0 for e in ev3), ev3)

    def test_advisor_direction_handles_normalized_aliases_and_usd_metals(self):
        gold = dict(symbol='XAUUSD', category='Commodities', base='XAU', quote='USD', topic='gold')
        eurusd = dict(symbol='EURUSD', category='Forex', base='EUR', quote='USD', topic=None)
        oil = dict(symbol='USOIL', category='Commodities', base='USOIL', quote='USD', topic='oil')
        spx = dict(symbol='US500', description='S&P 500 Index', path='Indices', category='Indices', base='US500', quote='USD', topic='index')

        self.assertEqual(advisor.direction(dict(effects=[dict(asset='XAU/USD', direction=1)]), gold), 1)
        self.assertEqual(advisor.direction(dict(effects=[dict(asset='USD', direction=1)]), gold), -1)
        self.assertEqual(advisor.direction(dict(effects=[dict(asset='US Dollar', direction=-1)]), gold), 1)
        self.assertEqual(advisor.direction(dict(effects=[dict(asset='Gold', direction=1), dict(asset='USD', direction=1)]), gold), 1)
        self.assertEqual(advisor.direction(dict(effects=[dict(asset='Gold', direction=1), dict(asset='XAU/USD', direction=-1)]), gold), 0)
        self.assertEqual(advisor.direction(dict(effects=[dict(asset='DXY', direction=1)]), eurusd), -1)
        self.assertEqual(advisor.direction(dict(effects=[dict(asset='Euro', direction=1)]), eurusd), 1)
        self.assertEqual(advisor.direction(dict(effects=[dict(asset='Brent Crude', direction=1)]), oil), 1)
        self.assertEqual(advisor.direction(dict(effects=[dict(asset='S&P 500', direction=-1)]), spx), -1)

    def test_context_validator_accepts_derived_percentages_and_counts_but_rejects_hallucinations(self):
        r = result()
        stages = complete_row(r)['stages']
        wire = hierarchy.context_input(r, stages['critic'])
        wire['market']['spread_atr'] = 0.052
        wire['windows'] = {'24h': {'available': True, 'score': 42.5, 'count': 2}}
        bar_count = len(wire['market']['frames']['H1']['bars'])
        base = json.loads(send_stage(None, wire, None, None, 0, role='context')[0])
        ok = dict(base, reasons=[f'Spread is 5.2% of H1 ATR across {bar_count} completed H1 bars over the last 24 hours'])
        self.assertEqual(hierarchy.validate_context(json.dumps(ok), wire)['confirmation'], 'confirmed')
        bad = dict(base, reasons=['CPI unexpectedly jumped to 9.9%'])
        with self.assertRaises(ValueError):
            hierarchy.validate_context(json.dumps(bad), wire)


if __name__ == '__main__':
    unittest.main()
