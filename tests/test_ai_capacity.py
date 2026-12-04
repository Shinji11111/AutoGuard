import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import news_ai as ai
import news_hierarchy as hierarchy
from test_news_advisor import result, send_stage, NOW


class CapacityTests(unittest.TestCase):
    def large_result(self):
        r = result()
        r['hierarchy_evidence'] = [dict(id=str(i), sign=1, weight=i+1, reason='policy') for i in range(205)]
        r['hierarchy_records'] = {str(i): dict(id=str(i), title='Public policy report', published=NOW) for i in range(205)}
        return r

    def test_all_205_clusters_reviewed_before_context_and_senior(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', return_value=NOW), patch('news_ai.REQUEST_INTERVAL', 0):
            store = ai.NewsAI(folder)
            r = self.large_result()
            def send(*args, **kwargs):
                durable = ai.NewsAI(folder)
                self.assertEqual(durable.requests_today, store.requests_today)
                if kwargs['role'] == 'critic': self.assertLessEqual(len(args[1]['clusters']), hierarchy.CRITIC_LIMIT)
                if kwargs['role'] == 'context': self.assertEqual(len(args[1]['critic_findings']), 205)
                return send_stage(*args, **kwargs)
            with patch('news_ai.request_json', side_effect=send) as network:
                row = store.advisory(r, analyze=True)
            self.assertTrue(row['available'], row)
            self.assertEqual([c.kwargs['role'] for c in network.call_args_list], ['critic']*3+['context','senior'])
            self.assertEqual(store.requests_today, 5)
            self.assertEqual(row['decision']['final_verdict'], 'BUY')
            self.assertEqual(len(row['stages']['critic']['output']['clusters']), 205)
            self.assertEqual(row['stages']['critic']['coverage']['weight_coverage_pct'], 100)

    def test_reservation_covers_every_page_before_first_spend(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', return_value=NOW):
            store = ai.NewsAI(folder)
            store.day = datetime.fromtimestamp(NOW, timezone.utc).strftime('%Y-%m-%d')
            store.requests_today = 46
            store.save()
            with patch('news_ai.request_json') as network:
                row = store.advisory(self.large_result(), analyze=True)
            network.assert_not_called()
            self.assertIn('5 daily attempts', row['status'])

    def test_slow_critic_is_saved_but_never_authorizes_stale_advice(self):
        clock = [NOW]
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', side_effect=lambda: clock[0]), patch('news_ai.REQUEST_INTERVAL', 0):
            store = ai.NewsAI(folder)
            def slow(*args, **kwargs):
                clock[0] += 61
                return send_stage(*args, **kwargs)
            with patch('news_ai.request_json', side_effect=slow) as network:
                row = store.advisory(result(), analyze=True)
            self.assertFalse(row['available'])
            self.assertEqual(network.call_count, 1)
            self.assertEqual(len(ai.NewsAI(folder).critic_cache), 1)
            fresh = result(); fresh['valid_until'] = clock[0]+60
            store.next_attempt = 0; store.save()
            with patch('news_ai.request_json', side_effect=send_stage) as network:
                row = store.advisory(fresh, analyze=True)
            self.assertTrue(row['available'], row)
            self.assertEqual([c.kwargs['role'] for c in network.call_args_list], ['context','senior'])
            self.assertTrue(row['stages']['critic']['batches'][0]['reused'])

    def test_limit_window_distinguishes_reserves_exhaustion_and_midnight(self):
        clock = [NOW]
        with tempfile.TemporaryDirectory() as folder, patch('news_ai.time.time', side_effect=lambda: clock[0]), patch('openrouter_key.load_all', return_value=['test-key']):
            store = ai.NewsAI(folder)
            store.day = datetime.fromtimestamp(NOW, timezone.utc).strftime('%Y-%m-%d')
            store.requests_today = 41
            self.assertFalse(store.limit_state()['reached'])
            store.requests_today = 50
            self.assertTrue(store.limit_state()['reached'])
            store.requests_today = 4
            store.capacity = dict(status='verified', checked_at=NOW, free_requests=dict(used=50, limit=50, remaining=0))
            self.assertTrue(store.limit_state()['reached'])
            clock[0] = (int(NOW//86400)+1)*86400
            self.assertFalse(store.limit_state()['reached'])

    def test_http_errors_redact_body_and_distinguish_daily_from_temporary(self):
        for code, message, daily in [(429, 'Rate limit exceeded: free-models-per-day', True), (429, 'Provider busy', False), (402, 'sk-or-secret credits', False)]:
            error = urllib.error.HTTPError('https://openrouter.ai', code, 'error', {'Retry-After':'90'}, io.BytesIO(json.dumps(dict(error=dict(message=message))).encode()))
            with patch('news_ai.urllib.request.urlopen', side_effect=error):
                with self.assertRaises(ai.AnalysisError) as caught: ai.open_ai(None, None)
            self.assertEqual(caught.exception.daily_limit, daily)
            self.assertEqual(caught.exception.headers['Retry-After'], '90')
            self.assertNotIn('secret', str(caught.exception))

    def test_critic_and_context_have_structured_reasoning_fallback(self):
        for role in ('critic','context'):
            self.assertEqual(ai.ROLE_CONFIG[role]['models'], [ai.FALLBACK_MODEL, ai.MODEL])
            self.assertTrue(ai.ROLE_CONFIG[role]['reasoning']['enabled'])

    def test_gateway_rejection_falls_back_with_identical_plan_and_charged_attempt(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, n):
                return json.dumps(dict(model=ai.FALLBACK_MODEL,usage=dict(cost=0),
                    choices=[dict(finish_reason='stop',message=dict(content='{"ok":true}'))])).encode()
        error = urllib.error.HTTPError('https://openrouter.ai',403,'denied',{},io.BytesIO(b'{}'))
        charge = __import__('unittest').mock.Mock()
        wire = dict(plan='Keep this exact public evidence and senior plan')
        with patch('news_ai.urllib.request.urlopen',side_effect=[error,Response()]) as send:
            _,usage,_ = ai.request_json('test-key',wire,dict(type='object'),'Review',4000,role='senior',before_retry=charge)
        charge.assert_called_once()
        first,second = [json.loads(c.args[0].data) for c in send.call_args_list]
        self.assertEqual(first['messages'],second['messages'])
        self.assertEqual(first['provider'],second['provider'])
        self.assertEqual(second['models'],[ai.FALLBACK_MODEL])
        self.assertTrue(usage['fallback'])

    def test_authentication_and_daily_limit_never_trigger_model_rotation(self):
        for code,message in [(401,'Invalid credential'),(429,'free-models-per-day')]:
            error=urllib.error.HTTPError('https://openrouter.ai',code,'denied',{},io.BytesIO(json.dumps(dict(error=dict(message=message))).encode()))
            charge = __import__('unittest').mock.Mock()
            with patch('news_ai.urllib.request.urlopen',side_effect=error) as send:
                with self.assertRaises(ai.AnalysisError):
                    ai.request_json('test-key',{},dict(type='object'),'Review',4000,role='senior',before_retry=charge)
            charge.assert_not_called()
            self.assertEqual(send.call_count,1)


if __name__ == '__main__': unittest.main()
