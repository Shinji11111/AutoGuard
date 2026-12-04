"""Regression tests for quota-aware routing and hostile provider envelopes."""
import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/tracker'))
import news_ai as ai
from test_news_ai import story, structured_output


class Response:
    def __init__(self, value): self.value = value
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, n): return json.dumps(self.value).encode()


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.keys = ['sk-or-fixture-one', 'sk-or-fixture-two']
        p = patch('openrouter_key.load_all', return_value=self.keys)
        p.start(); self.addCleanup(p.stop)

    def test_round_robin_survives_restart_and_skips_blocked_key(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ai.NewsAI(folder)
            sent = []
            def send(key):
                sent.append(key)
                return {}, {}, 'fixture'
            for _ in range(4):
                store.send_accounts(send, lambda: None)
                store = ai.NewsAI(folder)
            self.assertEqual(sent, self.keys * 2)
            store.account_blocks[store.account_id(self.keys[0])] = dict(until=ai.time.time()+300)
            self.assertEqual(store.choose_key(), self.keys[1])

    def test_quota_is_not_added_and_old_zero_remains_exhausted(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_ai.time.time', return_value=200000):
            store = ai.NewsAI(folder)
            for key in self.keys:
                store.account_capacity[store.account_id(key)] = dict(status='verified', checked_at=200000,
                    free_requests=dict(used=0, limit=50, remaining=50))
            self.assertEqual(store.limit_state()['account_remaining_estimate'], 50)
            for capacity in store.account_capacity.values():
                capacity.update(checked_at=199000, free_requests=dict(used=50,limit=50,remaining=0))
            self.assertTrue(store.limit_state()['reached'])

    def test_capacity_probes_overlap_and_do_not_expose_labels(self):
        barrier = threading.Barrier(2, timeout=3)
        def probe(*args, **kwargs):
            barrier.wait()
            return Response(dict(data=dict(label='private name', is_free_tier=True,
                limit_remaining=0, limit_reset='daily', free_model_daily_requests=dict(used=7,limit=50,remaining=43))))
        with tempfile.TemporaryDirectory() as folder, patch('news_ai.urllib.request.urlopen', side_effect=probe):
            store = ai.NewsAI(folder)
            store.check_capacity()
            rows = store.accounts()[1]
            self.assertTrue(all(row['quota_fresh'] for row in rows))
            self.assertEqual([row['remaining'] for row in rows], [43,43])
            self.assertNotIn('private name', json.dumps(rows))
            self.assertTrue(all(key not in json.dumps(rows) for key in self.keys))

    def test_failed_probe_preserves_observed_exhaustion(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_ai.time.time', return_value=200000):
            store = ai.NewsAI(folder)
            for key in self.keys:
                store.account_capacity[store.account_id(key)] = dict(status='verified',checked_at=199900,
                    free_requests=dict(used=50,limit=50,remaining=0))
            with patch('news_ai.urllib.request.urlopen', side_effect=OSError('private transport detail')):
                store.check_capacity()
            self.assertTrue(store.limit_state()['reached'])
            self.assertNotIn('private transport', json.dumps(store.accounts()[1]))

    def test_bulk_gateway_fallback_charges_account_and_global_before_send(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_ai.REQUEST_INTERVAL',0):
            store = ai.NewsAI(folder)
            calls = []
            def send(request, **kwargs):
                calls.append(json.loads(request.data))
                saved = ai.NewsAI(folder)
                self.assertEqual(saved.requests_today,len(calls))
                self.assertEqual(saved.account_attempts[store.account_id(self.keys[0])],len(calls))
                if len(calls) == 1:
                    raise urllib.error.HTTPError('https://openrouter.ai',503,'busy',{},io.BytesIO(b'{}'))
                return Response(dict(model=ai.FALLBACK_MODEL, usage=dict(cost=0), choices=[dict(
                    finish_reason='stop',message=dict(content=structured_output([story()])))]))
            with patch('news_ai.urllib.request.urlopen', side_effect=send):
                store.refresh([story()],single_batch=True)
            self.assertEqual(store.pending([story()]),[])
            self.assertEqual(store.requests_today,2)
            self.assertEqual(calls[0]['messages'],calls[1]['messages'])

    def test_malformed_envelopes_raise_redacted_validation_errors(self):
        base = dict(model=ai.MODEL, choices=[dict(finish_reason='stop',message=dict(content='{}'))])
        bad = [[], dict(base,choices=[]), dict(base,choices=[None]),
               dict(base,choices=[dict(finish_reason='stop',message=None)]),
               dict(base,usage=['private data']), dict(base,usage=dict(total_tokens='private data')),
               dict(base,usage=dict(completion_tokens_details=['private data']))]
        for envelope in bad:
            with self.subTest(envelope=envelope), patch('news_ai.urllib.request.urlopen',return_value=Response(envelope)):
                with self.assertRaises(ai.AnalysisError) as caught:
                    ai.request_json(self.keys[0],{},dict(type='object'),'Review',500)
                self.assertNotIn('private data',str(caught.exception))

    def test_provider_key_redaction_is_preserved(self):
        envelope = dict(error=dict(code=400,message='Invalid '+self.keys[0]+' sk-or-other-secret'))
        with patch('news_ai.urllib.request.urlopen',return_value=Response(envelope)):
            with self.assertRaises(ai.AnalysisError) as caught:
                ai.request_json(self.keys[0],{},dict(type='object'),'Review',500)
        self.assertNotIn(self.keys[0],str(caught.exception))
        self.assertNotIn('sk-or-other-secret',str(caught.exception))


if __name__ == '__main__': unittest.main()
