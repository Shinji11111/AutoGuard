"""Regression cases found during review of the external news-v2 patch."""
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import news_calibration as cal
import news_events as events
import news_intelligence as news
from test_news import NOW, contract, story


class ReviewTests(unittest.TestCase):
    def test_busy_senior_is_queued_once_and_get_reports_progress(self):
        import research
        with tempfile.TemporaryDirectory() as folder:
            info=SimpleNamespace(name='XAUUSD',description='Gold',path='Metals',currency_base='XAU',currency_profit='USD',trade_mode=4)
            lab=research.Research(folder,SimpleNamespace(symbol_info=lambda s:info),{'connected':True},threading.RLock())
            with patch.object(lab.news_store.ai, 'advisory', return_value={'available':False,'status':'AI worker busy; try again shortly'}), patch('research.threading.Thread.start') as start:
                for analyze in (True,True,False):
                    result=lab.news_assessment('XAUUSD',analyze=analyze)
                    self.assertIn('queued',result['senior_review']['status'])
                self.assertEqual(start.call_count,1)
                self.assertTrue(lab.news_store.ai.review_requested)
            with patch.object(lab.news_store.ai,'advisory') as assess, patch('research.time.sleep'):
                lab._queued_senior('XAUUSD')
            self.assertEqual(assess.call_count,1)
            self.assertTrue(assess.call_args.kwargs['analyze'])
            self.assertTrue(callable(assess.call_args.kwargs['refresh']))
            self.assertFalse(lab.news_store.ai.review_requested)
            with patch.object(lab.news_store.ai,'advisory',return_value=dict(available=False,status='Hierarchy unavailable: fewer than three attempts remain')), patch('research.time.sleep'):
                lab._queued_senior('XAUUSD')
            with patch.object(lab.news_store.ai,'advisory',return_value=dict(available=False,status='Press Analyze now')):
                polled = lab.news_assessment('XAUUSD')
            self.assertIn('fewer than three attempts',polled['senior_review']['status'])

    def assess(self, stories, ins=None):
        status = [dict(source=x['source'], last_success=NOW, error='') for x in stories]
        return news.assess(stories, ins or contract(), status, NOW)['horizons']['day']

    def test_opposite_near_duplicate_reports_preserve_disagreement(self):
        h = self.assess([story('ECB raises rates after policy meeting', 'One'),
                         story('ECB cuts rates after policy meeting', 'Two')])
        self.assertEqual(h['count'], 2)
        self.assertTrue(h['conflict'])
        self.assertEqual(h['bias'], 'WAIT')

    def test_different_policy_actors_do_not_corroborate_on_gold(self):
        gold = contract('XAUUSD', 'XAU', 'USD', 'Gold', 'Metals')
        h = self.assess([story('Fed turns hawkish', 'One'),
                         story('US yields rise', 'Two')], gold)
        self.assertEqual(h['count'], 2)
        self.assertTrue(all(e['corroboration'] == 1 for e in h['evidence']))

    def test_different_macro_releases_do_not_merge(self):
        h = self.assess([story('US GDP above expectations', 'One'),
                         story('US payrolls above expectations', 'Two')])
        self.assertEqual(h['count'], 2)

    def test_primary_authority_is_limited_to_its_own_policy(self):
        h = self.assess([story('ECB raises rates', 'Federal Reserve')])
        self.assertEqual(h['bias'], 'WAIT')
        h = self.assess([story('Fed raises rates', 'Federal Reserve')])
        self.assertEqual(h['bias'], 'SELL')

    def test_failed_log_write_does_not_claim_recorded_samples(self):
        from test_calibration import result, T0
        with tempfile.TemporaryDirectory() as d:
            c = cal.Calibration(d)
            with patch.object(c, '_save', side_effect=OSError('disk full')):
                with self.assertRaises(OSError): c.log(result(), T0)
            self.assertEqual(c.report()['logged'], 0)
            c.log(result(), T0)
            self.assertEqual(c.report()['logged'], 2)

    def test_changed_numeric_prints_do_not_merge(self):
        h = self.assess([story('US CPI 3.2% vs 3.0% expected', 'One'),
                         story('US CPI 3.4% vs 3.0% expected', 'Two')])
        self.assertEqual(h['count'], 2)

    def test_opposing_publisher_does_not_validate_a_lone_dominant_driver(self):
        h = self.assess([story('Fed turns hawkish', 'One'),
                         story('US Dollar rises', 'One'), story('Euro rises', 'Two', 22 * 3600)])
        self.assertEqual(h['bias'], 'WAIT')

    def test_opposing_fresh_report_does_not_refresh_stale_signal(self):
        h = self.assess([story('Fed turns hawkish', 'One', 13 * 3600),
                         story('ECB cuts rates', 'Two', 13 * 3600), story('Euro rises', 'Three')])
        self.assertEqual(h['bias'], 'WAIT')
        self.assertIn('No fresh evidence from a currently healthy source', h['reasons'])

    def test_many_price_echoes_cannot_create_signal(self):
        h = self.assess([story(t, str(i)) for i, t in enumerate(
            ['Euro rises', 'Euro strengthens', 'EUR/USD climbs', 'Euro surges', 'Euro rebounds'])])
        self.assertEqual(h['bias'], 'WAIT')

    def test_clustering_cannot_chain_reports_across_six_hours(self):
        h = self.assess([story('Fed turns hawkish', 'One', 11 * 3600),
                         story('Fed turns hawkish: Powell', 'Two', 6 * 3600),
                         story('Fed turns hawkish: Powell today', 'Three', 3600)])
        self.assertEqual(h['count'], 2)

    def test_inverse_pair_reporting(self):
        inverse = contract('USDEUR', 'USD', 'EUR')
        self.assertEqual(news.impact(story('EUR/USD rises'), inverse)['sign'], -1)
        self.assertEqual(news.impact(story('EUR USD rises'), contract())['sign'], 1)

    def test_unrelated_regional_deal_does_not_imply_oil_supply(self):
        self.assertEqual(events.extract_text('Russia signs wheat export deal'), [])

    def test_declining_haven_demand_is_not_bullish_gold(self):
        out = events.extract_text('Safe-haven demand falls')
        self.assertFalse(any(e['effects'].get('gold', 0) > 0 for e in out))

    def test_invalid_saved_rows_are_skipped_without_poisoning_log(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'calibration.jsonl'
            p.write_text('\n'.join([json.dumps({'symbol': 'X', 'horizon': ['day']}),
                json.dumps({'symbol': 'X', 'horizon': 'day', 't': 'bad'}), '{bad json']), encoding='utf-8')
            self.assertEqual(cal.Calibration(d).report()['logged'], 0)

    def test_weekend_or_missing_history_is_not_a_later_price(self):
        bars = [(10000, 1.0, 1.1, .9, 1.0)]
        self.assertIsNone(cal.Calibration.price_at(bars, 1000))
        self.assertEqual(cal.Calibration.price_at(bars, 9999), 1.0)

    def test_daily_range_excludes_current_day_and_future_high_low(self):
        day = int(NOW // 86400) * 86400
        bars = [(day - i * 86400, 1.0, 1.1, .9, 1.0) for i in range(1, 5)]
        bars.append((day, 1.0, 100, .01, 1.0))
        self.assertAlmostEqual(cal.Calibration.daily_range(bars, day + 100), .2)

    def test_malformed_price_bars_are_not_outcomes(self):
        raw = [dict(time=100, open=float('nan'), high=2, low=1, close=1.5),
               dict(time=200, open=2, high=1, low=3, close=2)]
        self.assertEqual(cal.Calibration._bars(raw), [])


if __name__ == '__main__':
    unittest.main()
