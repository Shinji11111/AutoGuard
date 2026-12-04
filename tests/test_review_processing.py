import copy
import json
import tempfile
import unittest
from unittest.mock import patch

from test_news_advisor import NOW, result, send_stage
import news_ai as ai
import news_hierarchy as h


class ReviewProcessingTests(unittest.TestCase):
    def wire(self):
        r = result()
        wire = h.critic_input(r)
        critic = dict(coverage=wire['coverage'], output=json.loads(send_stage(None, wire, None, None, 0, role='critic')[0]))
        return h.context_input(r, critic)

    def test_equivalent_numeric_spelling_and_real_hallucination(self):
        wire = self.wire()
        wire['market']['frames']['H1']['close'] = 4100.0
        output = json.loads(send_stage(None, wire, None, None, 0, role='context')[0])
        for spelling in ('4100', '4100.00', '4,100'):
            output['reasons'] = ['Completed close is '+spelling]
            h.validate_context(json.dumps(output), wire)
        output['reasons'] = ['Completed close is 999999.99']
        with self.assertRaisesRegex(ValueError, 'invented numeric'):
            h.validate_context(json.dumps(output), wire)

    def test_context_can_cite_validated_record_but_not_unknown_record(self):
        r = result()
        wire = h.critic_input(r)
        critic = dict(coverage=wire['coverage'], output=json.loads(send_stage(None, wire, None, None, 0, role='critic')[0]))
        critic['output']['clusters'][0]['cited_ids'] = ['exact-record-id']
        context = h.context_input(r, critic)
        output = json.loads(send_stage(None, context, None, None, 0, role='context')[0])
        output['cited_ids'] = ['exact-record-id']
        h.validate_context(json.dumps(output), context)
        output['cited_ids'] = ['unsupplied-record']
        with self.assertRaisesRegex(ValueError, 'unsupplied'):
            h.validate_context(json.dumps(output), context)

    def test_incomplete_senior_is_not_a_veto_or_exploratory_horizon(self):
        decision = h.final_gate(result(), {'assessed_at': NOW}, {}, current=False)
        codes = {b['code'] for b in decision['blockers']}
        self.assertNotIn('SENIOR_VETO', codes)
        self.assertNotIn('HORIZON_EXPLORATORY', codes)
        self.assertIn('SENIOR_MISSING', codes)
        self.assertFalse(decision['senior_available'])

    def test_slow_critic_prepares_then_refreshes_market_once(self):
        clock = [NOW]
        initial = result()
        def refresh():
            fresh = copy.deepcopy(initial)
            fresh['valid_until'] = clock[0]+60
            return fresh
        def send(*args, **kwargs):
            if kwargs.get('role') == 'critic': clock[0] += 85
            return send_stage(*args, **kwargs)
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', side_effect=lambda: clock[0]), patch('news_ai.REQUEST_INTERVAL', 0):
            store = ai.NewsAI(folder)
            with patch('news_ai.request_json', side_effect=send) as network:
                review = store.advisory(initial, analyze=True, refresh=refresh)
            self.assertTrue(review['available'], review.get('status'))
            self.assertEqual(network.call_count, 3)
            self.assertEqual(review['valid_until'], NOW+85+60)
            self.assertEqual(store.requests_today, 3)

    def test_slow_context_still_expires_without_market_lifetime_extension(self):
        clock = [NOW]
        initial = result()
        def refresh():
            fresh = copy.deepcopy(initial)
            fresh['valid_until'] = clock[0]+60
            return fresh
        def send(*args, **kwargs):
            if kwargs.get('role') == 'context': clock[0] += 61
            return send_stage(*args, **kwargs)
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', side_effect=lambda: clock[0]), patch('news_ai.REQUEST_INTERVAL', 0):
            store = ai.NewsAI(folder)
            with patch('news_ai.request_json', side_effect=send) as network:
                review = store.advisory(initial, analyze=True, refresh=refresh)
            self.assertFalse(review['available'])
            self.assertEqual(network.call_count, 2)
            self.assertEqual(store.advisories[initial['instrument']['symbol']]['valid_until'], NOW+60)

    def test_validator_reason_survives_in_stage_status(self):
        def send(*args, **kwargs):
            if kwargs.get('role') == 'context': raise ValueError('Context cited unsupplied evidence')
            return send_stage(*args, **kwargs)
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', return_value=NOW), patch('news_ai.REQUEST_INTERVAL', 0):
            store = ai.NewsAI(folder)
            with patch('news_ai.request_json', side_effect=send):
                review = store.advisory(result(), analyze=True)
            self.assertIn('Context cited unsupplied evidence', review['status'])
            self.assertEqual(review['stages']['context']['error'], 'Context cited unsupplied evidence')

    def test_invalid_context_gets_one_charged_correction(self):
        calls = []
        def send(*args, **kwargs):
            calls.append(kwargs['role'])
            content, usage, generation = send_stage(*args, **kwargs)
            if kwargs['role'] == 'context' and calls.count('context') == 1:
                output = json.loads(content)
                output['cited_ids'] = ['invented-id']
                content = json.dumps(output)
            return content, usage, generation
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', return_value=NOW), patch('news_ai.REQUEST_INTERVAL', 0):
            store = ai.NewsAI(folder)
            with patch('news_ai.request_json', side_effect=send):
                review = store.advisory(result(), analyze=True)
            self.assertTrue(review['available'], review.get('status'))
            self.assertEqual(calls, ['critic', 'context', 'context', 'senior'])
            self.assertEqual(store.requests_today, 4)
            self.assertEqual(ai.NewsAI(folder).requests_today, 4)

    def test_context_correction_preserves_senior_budget_and_cannot_loop(self):
        for attempts, expected in ((47, 2), (0, 3)):
            def send(*args, **kwargs):
                content, usage, generation = send_stage(*args, **kwargs)
                if kwargs['role'] == 'context':
                    output = json.loads(content)
                    output['cited_ids'] = ['invented-id']
                    content = json.dumps(output)
                return content, usage, generation
            with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', return_value=NOW), patch('news_ai.REQUEST_INTERVAL', 0):
                store = ai.NewsAI(folder)
                from datetime import datetime, timezone
                store.day = datetime.fromtimestamp(NOW, timezone.utc).strftime('%Y-%m-%d')
                store.requests_today = attempts
                store.save()
                with patch('news_ai.request_json', side_effect=send) as network:
                    review = store.advisory(result(), analyze=True)
                self.assertFalse(review['available'])
                self.assertEqual(network.call_count, expected)
                self.assertEqual(store.requests_today, attempts+expected)
