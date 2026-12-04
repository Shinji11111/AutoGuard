import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import news_ai as ai


def story(key='one'):
    return dict(id=key, title='Fed holds rates steady', summary='Policy unchanged. Record '+key,
                source='Federal Reserve', url='https://example.com/news', first_seen=1)


def output(records):
    return json.dumps(dict(items=[dict(id=x['id'], summary='No reported policy change.',
        evidence=x['title'], uncertainty='Headline only; expectations unknown.', relevance=90,
        impact=40, confidence=60, event_type='policy', expected_horizon='24h', effects=[dict(asset='USD', direction=0,
        reason='No policy change; expectations missing.')]) for x in records]))


def structured_output(records):
    rows = json.loads(output(records))['items']
    return json.dumps(dict(records={'r'+str(i): {k:v for k,v in row.items() if k != 'id'} for i,row in enumerate(rows)}))


class AITests(unittest.TestCase):
    def test_queued_senior_prevents_starting_another_background_batch(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            store.review_requested = True
            with patch('news_ai.request') as send:
                store.refresh([story()], single_batch=True)
            send.assert_not_called()

    def test_selected_evidence_precedes_background_and_worker_yields(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            records = [story(str(n)) for n in range(ai.BATCH_SIZE+5)]
            store.prioritize([records[-1]['id']])
            def respond(key, batch, **kwargs):
                return ai.validate(output(batch), batch), {}, 'generation'
            with patch('news_ai.request', side_effect=respond) as send:
                store.refresh(records, single_batch=True)
            self.assertEqual(send.call_count, 1)
            self.assertEqual(send.call_args.args[1][0]['id'], records[-1]['id'])
            self.assertEqual(len(store.pending(records)), 5)

    def test_expiry_preserves_usage_and_outcomes_and_cached_reads(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ai.NewsAI(folder)
            store.entries = {'expired': {}, 'retained': {}}
            store.failed_records = {'expired': 1}
            store.requests_today, store.total_requests = 7, 99
            store.save()
            outcome = Path(folder, 'calibration.jsonl')
            outcome.write_text('preserve outcomes')
            store.expire({'retained'})
            restored = ai.NewsAI(folder)
            self.assertEqual(set(restored.entries), {'retained'})
            self.assertEqual(restored.entries['retained']['schema_version'], ai.CARD_VERSION)
            self.assertEqual(restored.failed_records, {})
            self.assertEqual((restored.requests_today, restored.total_requests), (7, 99))
            self.assertEqual(outcome.read_text(), 'preserve outcomes')
            with patch('news_ai.json.load') as load:
                restored.restore()
                load.assert_not_called()

    def test_exact_duplicates_share_review_and_survive_restart(self):
        records = [dict(story(), id=str(n)) for n in range(3000)]
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            def respond(key, batch, **kwargs):
                return ai.validate(output(batch), batch), {}, 'generation'
            with patch('news_ai.request', side_effect=respond) as send, patch('news_ai.REQUEST_INTERVAL', 0):
                store.refresh(records)
            self.assertEqual(send.call_count, 1)
            self.assertEqual(len(send.call_args.args[1]), 1)
            report = ai.NewsAI(folder).snapshot(records)
            self.assertEqual(report['validated'], 3000)
            self.assertEqual(report['reused'], 2999)
            self.assertEqual(report['total_requests'], 1)

    def test_reuse_never_crosses_text_publisher_or_event_time(self):
        base = dict(story(), published=100)
        changes = [dict(base, id='text', summary='Fed cuts rates.'),
                   dict(base, id='source', source='Another publisher'),
                   dict(base, id='time', published=101),
                   dict(base, id='values', actual='4.0')]
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            store.entries[base['id']] = dict(ai.validate(output([base]), [base])[base['id']],
                fingerprint=ai.fingerprint(base), content_key=ai.content_key(base))
            self.assertEqual(store.reuse_exact(changes), 0)
            self.assertEqual(len(store.pending(changes)), 4)
            duplicate = dict(base, id='mirror', url='https://example.com/mirror', first_seen=999)
            self.assertEqual(store.reuse_exact([duplicate]), 1)

    def test_length_failure_shrinks_persisted_batch_then_recovers(self):
        records = [story(str(n)) for n in range(ai.BATCH_SIZE+1)]
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            with patch('news_ai.request', side_effect=ai.AnalysisError('AI response was incomplete (length)')):
                store.refresh(records)
            restored = ai.NewsAI(folder)
            self.assertEqual(restored.batch_size, ai.BATCH_SIZE//2)
            restored.next_attempt = 0
            restored.save()
            def respond(key, batch, **kwargs):
                return ai.validate(output(batch), batch), {}, 'generation'
            with patch('news_ai.request', side_effect=respond) as send, patch('news_ai.REQUEST_INTERVAL', 0):
                restored.refresh(records)
            self.assertEqual(len(send.call_args_list[0].args[1]), ai.BATCH_SIZE//2)
            self.assertEqual(restored.snapshot(records)['pending'], 0)

    def test_reserved_budget_only_spends_on_fresh_urgent_news(self):
        now = ai.time.time()
        background = dict(story('background'), title='Company market recap', published=now)
        old = dict(story('old'), title='US CPI surprise', published=now-86401)
        urgent = dict(story('urgent'), title='US CPI surprise', published=now)
        calendar = dict(story('calendar'), record_type='calendar', calendar_impact='High', scheduled=now+600)
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            store.day = ai.datetime.now(ai.timezone.utc).strftime('%Y-%m-%d')
            store.requests_today = ai.DAILY_BUDGET-ai.URGENT_RESERVE
            store.save()
            def respond(key, batch, **kwargs):
                return ai.validate(output(batch), batch), {}, 'generation'
            with patch('news_ai.request', side_effect=respond) as send, patch('news_ai.REQUEST_INTERVAL', 0):
                store.refresh([background, old, urgent, calendar])
            self.assertEqual({r['id'] for r in send.call_args.args[1]}, {'urgent','calendar'})
            self.assertEqual(store.snapshot([background, old, urgent, calendar])['status'], 'Budget reserved for urgent news or selected evidence')
            self.assertEqual({r['id'] for r in store.pending([background, old, urgent, calendar])}, {'background','old'})

    def test_complete_archive_reports_complete_even_when_daily_budget_used(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load',return_value='test-key'):
            store=ai.NewsAI(folder)
            store.entries['one']=dict(fingerprint=ai.fingerprint(story()))
            store.day=ai.datetime.now(ai.timezone.utc).strftime('%Y-%m-%d')
            store.requests_today=ai.DAILY_BUDGET
            store.save()
            self.assertEqual(store.snapshot([story()])['status'],'Complete')

    def test_completion_filter_rotates_models_and_preserves_pending_records(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            with patch('news_ai.request', side_effect=ai.AnalysisError('AI response was incomplete (content_filter)')):
                store.refresh([story()])
            self.assertEqual(store.snapshot([story()])['validated'], 0)
            self.assertTrue(ai.NewsAI(folder).prefer_fallback)
            store.next_attempt=0
            store.save()
            with patch('news_ai.request', return_value=(ai.validate(output([story()]), [story()]), {'resolved_model':ai.FALLBACK_MODEL}, 'ok')) as send, patch('news_ai.REQUEST_INTERVAL',0):
                store.refresh([story()])
            self.assertTrue(send.call_args.kwargs['fallback_first'])
            self.assertTrue(store.prefer_fallback)
            self.assertEqual(store.snapshot([story()])['pending'],0)

    def test_schema_binds_ids_and_quotes_without_private_fields(self):
        records = [dict(story('long-original-id'), api_key='secret'), story('second')]
        wire, schema, ids = ai.structured_input(records)
        self.assertEqual(ids, {'r0': 'long-original-id', 'r1': 'second'})
        self.assertNotIn('api_key', wire['r0'])
        self.assertNotIn('id', wire['r0'])
        self.assertEqual(schema['properties']['records']['required'], ['r0', 'r1'])
        decoded = ai.decode_structured(structured_output(records), ids)
        self.assertEqual(len(ai.validate(decoded, records)), 2)
        with self.assertRaises(ai.AnalysisError):
            ai.decode_structured(structured_output(records[:1]), ids)

    def test_coverage_unknown_duplicate_and_missing_ids_rejected(self):
        records = [story('one'), story('two')]
        self.assertEqual(len(ai.validate(output(records), records)), 2)
        for bad in ([story('one')], [story('one'), story('one')], [story('one'), story('other')]):
            with self.assertRaises(ValueError):
                ai.validate(output(bad), records)

    def test_fabricated_quote_and_nonfinite_scores_rejected(self):
        for key, value in (('evidence', 'Fed cuts rates'), ('impact', float('nan')),
                           ('confidence', True), ('relevance', 101)):
            obj = json.loads(output([story()]))
            obj['items'][0][key] = value
            with self.assertRaises(ValueError):
                ai.validate(json.dumps(obj), [story()])

    def test_private_fields_excluded_and_changed_content_requeued(self):
        s = story()
        before = ai.fingerprint(s)
        s.update(account=123, positions=[1], api_key='secret', last_seen=999)
        self.assertEqual(ai.fingerprint(s), before)
        self.assertNotIn('api_key', ai.public_record(s))
        s['summary'] = 'New reported release values'
        self.assertNotEqual(ai.fingerprint(s), before)

    def test_free_only_payload_and_no_partial_response_accepted(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, n):
                return json.dumps(dict(model=ai.MODEL, id='generation', usage=dict(cost=0, total_tokens=12),
                    choices=[dict(finish_reason='stop', message=dict(content=structured_output([story()])))])).encode()
        with patch('news_ai.urllib.request.urlopen', return_value=Response()) as send:
            rows, usage, generation = ai.request('test-key', [story()])
        payload = json.loads(send.call_args.args[0].data)
        self.assertEqual(payload['models'], [ai.MODEL, ai.FALLBACK_MODEL])
        self.assertEqual(payload['provider']['max_price'], dict(prompt=0, completion=0, request=0))
        self.assertTrue(payload['provider']['allow_fallbacks'])
        self.assertTrue(payload['provider']['require_parameters'])
        self.assertEqual(payload['response_format']['type'], 'json_schema')
        self.assertTrue(payload['response_format']['json_schema']['strict'])
        self.assertEqual(payload['reasoning'], {'enabled': False})
        self.assertEqual(rows['one']['confidence'], 60)

    def test_free_fallback_records_actual_model(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, n):
                return json.dumps(dict(model=ai.FALLBACK_MODEL, usage=dict(cost=0),
                    choices=[dict(finish_reason='stop', message=dict(content=structured_output([story()])))] )).encode()
        with patch('news_ai.urllib.request.urlopen', return_value=Response()):
            rows, usage, generation = ai.request('test-key', [story()])
        self.assertEqual(usage['resolved_model'], ai.FALLBACK_MODEL)
        self.assertEqual(len(rows), 1)

    def test_senior_uses_only_free_models_with_strict_schema(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, n):
                return json.dumps(dict(model=ai.SENIOR_MODEL, usage=dict(cost=0),
                    choices=[dict(finish_reason='stop', message=dict(content='{}'))])).encode()
        with patch('news_ai.urllib.request.urlopen', return_value=Response()) as send:
            _, usage, _ = ai.request_json('test-key', {}, {'type': 'object'}, 'Review', 1800, senior=True)
        payload = json.loads(send.call_args.args[0].data)
        self.assertEqual(payload['models'], [ai.SENIOR_MODEL, ai.FALLBACK_MODEL])
        self.assertTrue(all(model.endswith(':free') for model in payload['models']))
        self.assertTrue(payload['response_format']['json_schema']['strict'])
        self.assertEqual(payload['provider']['sort'], 'latency')
        self.assertEqual(payload['provider']['max_price'], dict(prompt=0, completion=0, request=0))
        self.assertEqual(usage['resolved_model'], ai.SENIOR_MODEL)
        with patch('news_ai.urllib.request.urlopen', return_value=Response()):
            with self.assertRaises(ai.AnalysisError):
                ai.request('test-key', [story()])

    def test_bad_evidence_does_not_discard_grounded_rows(self):
        records = [story('good'), story('bad')]
        obj = json.loads(output(records))
        obj['items'][1]['evidence'] = 'invented quote'
        accepted, rejected = ai.validate_batch(json.dumps(obj), records)
        self.assertEqual(list(accepted), ['good'])
        self.assertEqual(rejected, ['bad'])
        obj['items'][1]['id'] = 'good'
        with self.assertRaises(ai.AnalysisError):
            ai.validate_batch(json.dumps(obj), records)

    def test_partial_batch_is_saved_and_bad_record_remains_pending(self):
        records = [story('good'), story('bad')]
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            rows = ai.validate(output([records[0]]), [records[0]])
            with patch('news_ai.request', return_value=(rows, {'rejected_ids': ['bad']}, 'generation')) as send:
                store.refresh(records)
            self.assertEqual(send.call_count, 1)
            self.assertFalse(send.call_args.kwargs['fallback_first'])
            restored = ai.NewsAI(folder)
            self.assertEqual(restored.snapshot(records)['validated'], 1)
            self.assertEqual([x['id'] for x in restored.pending(records)], ['bad'])
            self.assertEqual(restored.failed_records, {'bad': 1})
            self.assertGreater(restored.next_attempt, ai.time.time())
            with patch('news_ai.request', return_value=(ai.validate(output([records[1]]), [records[1]]), {}, 'retry')):
                restored.next_attempt = 0
                restored.save()
                with patch('news_ai.REQUEST_INTERVAL', 0):
                    restored.refresh(records)
            self.assertEqual(restored.snapshot(records)['validated'], 2)
            self.assertEqual(restored.error, '')

    def test_keepalive_response_has_deadline(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, n): raise AssertionError('Must use bounded chunks')
            def read1(self, n): return b' '
        with patch('news_ai.urllib.request.urlopen', return_value=Response()), patch('news_ai.time.monotonic', side_effect=[0, 1, 181]):
            with self.assertRaises(TimeoutError):
                ai.request('test-key', [story()])

    def test_queue_cache_restart_and_invalidation(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, OPENROUTER_API_KEY='test-key'):
            store = ai.NewsAI(folder)
            records = [story(str(n)) for n in range(ai.BATCH_SIZE * 2 + 3)]
            def respond(key, batch, **kwargs):
                return ai.validate(output(batch), batch), dict(total_tokens=24, cost=0), 'generation'
            with patch('news_ai.request', side_effect=respond) as send, patch('news_ai.REQUEST_INTERVAL', 0):
                store.refresh(records)
                self.assertEqual([len(c.args[1]) for c in send.call_args_list], [ai.BATCH_SIZE, ai.BATCH_SIZE, 3])
            report = store.snapshot(records)
            self.assertEqual(report['validated'], len(records))
            self.assertEqual(report['pending'], 0)
            self.assertEqual(ai.NewsAI(folder).snapshot(records)['coverage_pct'], 100)
            records[0]['summary'] = 'Corrected report'
            self.assertEqual(store.snapshot(records)['pending'], 1)

    def test_overload_keeps_batches_and_success_clears_stale_errors(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            records = [story(str(n)) for n in range(ai.BATCH_SIZE + 2)]
            with patch('news_ai.request', side_effect=ai.AnalysisError('overloaded', code=503)) as send:
                store.refresh(records)
                self.assertEqual(len(send.call_args.args[1]), ai.BATCH_SIZE)
            self.assertGreater(store.next_attempt, ai.time.time())
            self.assertLessEqual(store.next_attempt - ai.time.time(), 15)
            self.assertEqual(store.snapshot(records)['validated'], 0)
            store.next_attempt = 0
            store.save()
            def respond(key, batch, **kwargs):
                return ai.validate(output(batch), batch), {}, 'generation'
            with patch('news_ai.request', side_effect=respond) as send, patch('news_ai.REQUEST_INTERVAL', 0):
                store.refresh(records)
                self.assertEqual(len(send.call_args_list[0].args[1]), ai.BATCH_SIZE)
                self.assertTrue(send.call_args_list[0].kwargs['fallback_first'])
            self.assertEqual(store.snapshot(records)['pending'], 0)
            self.assertEqual(store.error, '')
            self.assertEqual(store.failed_records, {})

    def test_new_arrivals_join_next_batch(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            records = [story(str(n)) for n in range(ai.BATCH_SIZE)]
            def respond(key, batch, **kwargs):
                if len(records) == ai.BATCH_SIZE:
                    records.append(story('new-arrival'))
                return ai.validate(output(batch), batch), {}, 'generation'
            with patch('news_ai.request', side_effect=respond) as send, patch('news_ai.REQUEST_INTERVAL', 0):
                store.refresh(lambda: list(records))
            self.assertEqual([len(c.args[1]) for c in send.call_args_list], [ai.BATCH_SIZE, 1])
            self.assertEqual(store.snapshot(records)['pending'], 0)

    def test_selected_instrument_evidence_uses_urgent_reserve_but_keeps_advisor_reserve(self):
        from datetime import datetime, timezone
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            selected, unrelated = story('selected'), story('unrelated')
            store.day = datetime.now(timezone.utc).strftime('%Y-%m-%d')
            store.requests_today = ai.DAILY_BUDGET - ai.URGENT_RESERVE
            store.prioritize([selected['id']])
            store.save()
            def respond(key, batch, **kwargs):
                return ai.validate(output(batch), batch), {}, 'generation'
            with patch('news_ai.priority', return_value=1), patch('news_ai.request', side_effect=respond) as send:
                store.refresh([selected, unrelated])
            self.assertEqual(send.call_count, 1)
            self.assertEqual([r['id'] for r in send.call_args.args[1]], [selected['id']])
            store.requests_today = ai.DAILY_BUDGET - ai.ADVISOR_RESERVE
            store.next_attempt = 0
            store.prioritize([unrelated['id']])
            store.save()
            with patch('news_ai.request') as send:
                store.refresh([selected, unrelated])
                send.assert_not_called()

    def test_wrong_model_nonzero_cost_and_truncated_output_are_rejected(self):
        base = dict(model=ai.MODEL, usage=dict(cost=0), choices=[dict(finish_reason='stop',
            message=dict(content=structured_output([story()])))])
        cases = [dict(base, model='paid-model'), dict(base, model='untested/model:free'), dict(base, usage=dict(cost=.01)),
                 dict(base, choices=[dict(finish_reason='length', message=dict(content=structured_output([story()])))])]
        for result in cases:
            class Response:
                def __enter__(self): return self
                def __exit__(self, *args): pass
                def read(self, n): return json.dumps(result).encode()
            with patch('news_ai.urllib.request.urlopen', return_value=Response()), self.assertRaises(ValueError):
                ai.request('test-key', [story()])

    def test_failure_never_counts_as_processed_and_budget_survives_restart(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, OPENROUTER_API_KEY='test-key'):
            store = ai.NewsAI(folder)
            with patch('news_ai.request', side_effect=ValueError('secret must not appear')):
                store.refresh([story()])
            report = store.snapshot([story()])
            self.assertEqual(report['validated'], 0)
            self.assertEqual(report['pending'], 1)
            self.assertNotIn('secret', report['status'])
            restored = ai.NewsAI(folder)
            self.assertEqual(restored.requests_today, 1)
            restored.requests_today, restored.next_attempt = ai.DAILY_BUDGET, 0
            restored.save()
            with patch('news_ai.request') as send:
                restored.refresh([story()])
            send.assert_not_called()

    def test_missing_key_and_corrupt_audit_do_not_send(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value=''), patch('openrouter_key.load_all', return_value=[]):
            store = ai.NewsAI(folder)
            with patch('news_ai.request') as send:
                store.refresh([story()])
            send.assert_not_called()
            self.assertEqual(store.snapshot([story()])['status'], 'API key required')
            Path(store.path).write_text('{invalid', encoding='utf-8')
            with patch('openrouter_key.load', return_value='test-key'), patch('news_ai.request') as send:
                ai.NewsAI(folder).refresh([story()])
            send.assert_not_called()

    def test_multiple_workers_share_persisted_budget_and_cache(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, OPENROUTER_API_KEY='test-key'):
            first, second = ai.NewsAI(folder), ai.NewsAI(folder)
            with patch('news_ai.request', return_value=(ai.validate(output([story()]), [story()]), {}, 'generation')) as send:
                first.refresh([story()])
                second.refresh([story()])
            self.assertEqual(send.call_count, 1)
            self.assertEqual(second.snapshot([story()])['validated'], 1)

    def test_provider_schema_compatibility_preserves_local_duplicate_validation(self):
        import news_hierarchy
        original = json.dumps(news_hierarchy.CRITIC_SCHEMA, sort_keys=True)
        schema = ai.provider_schema(news_hierarchy.CRITIC_SCHEMA)
        self.assertNotIn('uniqueItems', json.dumps(schema))
        self.assertEqual(json.dumps(news_hierarchy.CRITIC_SCHEMA, sort_keys=True), original)
        self.assertTrue(news_hierarchy.IDS['uniqueItems'])
        with self.assertRaises(ValueError):
            news_hierarchy.validate_schema(['record', 'record'], news_hierarchy.IDS)

    def test_critic_wire_caps_reasoning_and_omits_unsupported_keyword(self):
        import news_hierarchy
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, n):
                return json.dumps(dict(model=ai.FALLBACK_MODEL, usage=dict(cost=0),
                    choices=[dict(finish_reason='stop', message=dict(content='{}'))])).encode()
        with patch('news_ai.urllib.request.urlopen', return_value=Response()) as send:
            ai.request_json('test-key', {}, news_hierarchy.CRITIC_SCHEMA, 'Review', 26000, role='critic')
        payload = json.loads(send.call_args.args[0].data)
        self.assertEqual(payload['reasoning'], dict(enabled=True, max_tokens=1024))
        self.assertEqual(payload['max_tokens'], 26000)
        self.assertNotIn('uniqueItems', json.dumps(payload['response_format']))
        self.assertEqual(payload['provider']['max_price'], dict(prompt=0, completion=0, request=0))

    def test_provider_error_is_reported_without_the_key(self):
        secret = 'sk-or-test-secret'
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, n):
                return json.dumps(dict(error=dict(code=502, message='Upstream failed '+secret))).encode()
        with patch('news_ai.urllib.request.urlopen', return_value=Response()), self.assertRaises(ai.AnalysisError) as caught:
            ai.request(secret, [story()])
        self.assertIn('502', str(caught.exception))
        self.assertNotIn(secret, str(caught.exception))


if __name__ == '__main__':
    unittest.main()
