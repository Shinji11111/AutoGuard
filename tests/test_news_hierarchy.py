"""Public-data hierarchy regression cases; mocked transport never places orders."""
import copy
import itertools
import math
import json
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import news_ai as ai
import news_advisor as advisor
import news_hierarchy as hierarchy
import news_intelligence as news
from test_news_advisor import result, response, send_stage, complete_row, NOW
from test_news import contract, story


class HierarchyTests(unittest.TestCase):
    def stages(self, r):
        row = complete_row(r)
        self.assertIn('verdict', row, row)
        return row['stages']

    def test_full_direction_and_gate_matrix(self):
        base = result()
        stages = self.stages(base)
        for view, gated, verdict, current, horizon in itertools.product(
                ('BUY', 'SELL', 'NEUTRAL'), ('BUY', 'SELL', 'NO TRADE'),
                ('BUY', 'SELL', 'NO_TRADE'), (True, False), ('24h', '4h', 'unknown')):
            with self.subTest(view=view, gated=gated, senior=verdict, current=current, horizon=horizon):
                r = copy.deepcopy(base)
                r['horizons']['day'].update(directional_view=view, decision=gated, blocker_codes=[])
                s = copy.deepcopy(stages)
                s['context']['output'].update(alignment=1 if view == 'BUY' else -1 if view == 'SELL' else 0)
                senior = json.loads(response(verdict=verdict, expected_horizon=horizon))
                d = hierarchy.final_gate(r, senior, s, current=current)
                permitted = current and view == gated == verdict and verdict in ('BUY', 'SELL') and horizon == '24h'
                self.assertEqual(d['final_verdict'], verdict if permitted else 'NO_TRADE')
                self.assertEqual(d['disagreement'], 'CRITICAL' if view in ('BUY', 'SELL') and verdict in ('BUY', 'SELL') and view != verdict else 'NONE')

    def test_valid_senior_opposition_is_preserved_and_vetoed(self):
        r = result()
        row = advisor.validate(response(verdict='SELL'), r, NOW)
        d = hierarchy.final_gate(r, row, self.stages(r))
        self.assertEqual(row['verdict'], 'SELL')
        self.assertEqual(d['disagreement'], 'CRITICAL')
        self.assertEqual(d['final_verdict'], 'NO_TRADE')

    def test_all_specialists_required_even_for_agreement(self):
        r = result()
        stages = self.stages(r)
        for role in stages:
            for status in ('failed', 'running', 'pending'):
                s = copy.deepcopy(stages)
                s[role]['status'] = status
                d = hierarchy.final_gate(r, json.loads(response()), s)
                self.assertEqual(d['final_verdict'], 'NO_TRADE')
                self.assertIn('STAGE_' + role.upper() + '_INCOMPLETE', [b['code'] for b in d['blockers']])

    def test_safety_and_confirmation_blockers_cannot_be_overridden(self):
        r = result()
        stages = self.stages(r)
        for code, kind in (('CALENDAR_EXCLUSION', 'safety'), ('MARKET_DATA_UNAVAILABLE', 'data'),
                ('HEADLINE_COVERAGE', 'data'), ('SOURCE_HEALTH', 'data'), ('SPREAD', 'safety'),
                ('PRICE_SHOCK', 'safety'), ('TREND_UNCONFIRMED', 'confirmation'), ('REACTION_UNCONFIRMED', 'confirmation')):
            r['horizons']['day']['blocker_codes'] = [dict(code=code, kind=kind, reason='Failed check')]
            d = hierarchy.final_gate(r, json.loads(response()), stages)
            self.assertEqual(d['final_verdict'], 'NO_TRADE')
            self.assertEqual(d['blockers'][0]['kind'], kind)

    def test_critic_omitted_unknown_malicious_and_duplicate_ids(self):
        r = result()
        wire = hierarchy.critic_input(r)
        content = json.loads(send_stage(None, wire, None, None, 0, role='critic')[0])
        variants = []
        x = copy.deepcopy(content); x['clusters'].pop(); variants.append(x)
        x = copy.deepcopy(content); x['clusters'][0]['id'] = '<script>alert(1)</script>'; variants.append(x)
        x = copy.deepcopy(content); x['clusters'][0]['cited_ids'] = ['unknown']; variants.append(x)
        x = copy.deepcopy(content); x['clusters'].append(x['clusters'][0]); variants.append(x)
        x = copy.deepcopy(content); x['clusters'][0]['reliability'] = 100; variants.append(x)
        x = copy.deepcopy(content); x['clusters'][0]['reasons'] = ['x' * 241]; variants.append(x)
        x = copy.deepcopy(content); x['clusters'][0]['cited_ids'] *= 2; variants.append(x)
        x = copy.deepcopy(content); x['clusters'][0]['external_verified'] = True; variants.append(x)
        for x in variants:
            with self.assertRaises(ValueError): hierarchy.validate_critic(json.dumps(x), wire)

    def test_context_unknown_ids_booleans_and_invented_numbers_rejected(self):
        r = result(); stages = self.stages(r)
        wire = hierarchy.context_input(r, stages['critic'])
        row = json.loads(send_stage(None, wire, None, None, 0, role='context')[0])
        for changes in (dict(cited_ids=['private:balance']), dict(alignment=True), dict(regime='profitable'),
                dict(reasons=['Price increased 987654.321%']), dict(against=[])):
            with self.assertRaises(ValueError): hierarchy.validate_context(json.dumps(dict(row, **changes)), wire)

    def test_critic_contested_insufficient_unknown_contradiction_all_veto(self):
        r = result(); stages = self.stages(r)
        for status, contradiction in (('contested', 'present'), ('insufficient', 'unknown'), ('supported', 'unknown')):
            s = copy.deepcopy(stages)
            s['critic']['output']['clusters'][0].update(status=status, contradiction=contradiction)
            self.assertEqual(hierarchy.final_gate(r, json.loads(response()), s)['final_verdict'], 'NO_TRADE')

    def test_forty_clusters_are_all_reviewed(self):
        r = result()
        r['hierarchy_evidence'] = [dict(id=str(i), sign=1, weight=i+1, reason='policy') for i in range(40)]
        r['hierarchy_records'] = {str(i): dict(id=str(i), title='Public source', published=NOW) for i in range(40)}
        wire = hierarchy.critic_input(r)
        self.assertEqual(len(wire['clusters']), 40)
        self.assertEqual(wire['coverage']['excluded_count'], 0)
        self.assertEqual(wire['coverage']['weight_coverage_pct'], 100)
        stages = self.stages(r)
        decision = hierarchy.final_gate(r, json.loads(response()), stages)
        self.assertNotIn('CRITIC_TRUNCATED_DIRECTIONAL', [b['code'] for b in decision['blockers']])
        self.assertNotIn('CRITIC_UNRESOLVED', [b['code'] for b in decision['blockers']])

    def test_critic_batches_never_exclude_directional_evidence(self):
        r = result()
        count = hierarchy.CRITIC_LIMIT + 5
        r['hierarchy_evidence'] = [dict(id=str(i), sign=1, weight=i+1, reason='policy') for i in range(count)]
        r['hierarchy_records'] = {str(i): dict(id=str(i), title='Public source', publisher_id='p', published=NOW) for i in range(count)}
        wire = hierarchy.critic_input(r)
        self.assertEqual(len(wire['clusters']), count)
        self.assertEqual(wire['coverage']['excluded_count'], 0)
        self.assertEqual(wire['coverage']['weight_coverage_pct'], 100)
        d = hierarchy.final_gate(r, json.loads(response()), {})
        self.assertNotIn('CRITIC_TRUNCATED_DIRECTIONAL', [b['code'] for b in d['blockers']])
        unresolved = [b for b in d['blockers'] if b['code'] == 'CRITIC_UNRESOLVED']
        self.assertEqual(len(unresolved), 1)
        self.assertEqual(len(unresolved[0]['cluster_ids']), count)

    def test_missing_exact_record_cannot_be_supported(self):
        r = result()
        wire = hierarchy.critic_input(r)
        row = json.loads(send_stage(None, wire, None, None, 0, role='critic')[0])
        wire['clusters'][0]['missing_ids'] = ['omitted-report']
        with self.assertRaises(ValueError): hierarchy.validate_critic(json.dumps(row), wire)

    def test_critic_ranking_includes_uncertain_and_contested_first(self):
        r = result()
        r['hierarchy_evidence'].append(dict(id='uncertain', sign=0, weight=.01))
        r['horizons']['day']['ai_readiness']['contested_ids'] = ['0']
        ids = [c['id'] for c in hierarchy.critic_input(r)['clusters']]
        self.assertEqual(set(ids[:2]), {'uncertain', '0'})

    def test_critical_hash_tracks_full_evidence_provenance_bars_and_checks(self):
        r = result(); original = hierarchy.identity(r)
        def changes(x):
            x['hierarchy_records']['0']['excerpt'] = 'Changed public excerpt'
        mutators = [changes,
            lambda x: x['hierarchy_records']['0'].update(publisher_id='other'),
            lambda x: x['price_analysis']['frames']['H1']['bars'][-1].update(close=2),
            lambda x: x['horizons']['day']['checklist'].update(calendar='fail'),
            lambda x: x['hierarchy_evidence'].append(dict(id='new', sign=1, weight=1, reason='New report')),
            lambda x: x['hierarchy_source_health'][0].update(fresh=False)]
        for mutate in mutators:
            x = copy.deepcopy(r); mutate(x)
            self.assertNotEqual(hierarchy.identity(x), original)

    def test_tick_noise_and_continuous_decay_keep_original_lifetime(self):
        r = result(); row = complete_row(r)
        r['price_analysis']['bid'] += .00001
        r['price_analysis']['spread_atr'] += .00001
        r['horizons']['day']['score'] -= .1
        self.assertTrue(advisor.current(row, r, NOW+10)['available'])
        self.assertFalse(advisor.current(row, r, NOW+60)['available'])
        self.assertEqual(row['valid_until'], NOW+60)

    def test_cached_stage_tampering_and_old_advisory_schema_fail_closed(self):
        r = result(); row = complete_row(r)
        for mutation in (lambda x: x.update(schema_version=0),
                lambda x: x['stages']['critic']['output']['clusters'][0].update(cited_ids=['unknown']),
                lambda x: x['stages']['critic'].update(input_hash='changed'),
                lambda x: x['stages']['context']['output'].update(alignment=True)):
            x = copy.deepcopy(row); mutation(x)
            current = advisor.current(x, r, NOW)
            self.assertFalse(current['available'])
            self.assertEqual(current['decision']['final_verdict'], 'NO_TRADE')

    def test_obsolete_failure_is_replaced_with_current_review_instructions(self):
        r = result()
        legacy = dict(schema_version=0, status='Review stale/cancelled',
            stages=dict(critic=dict(status='failed', error='Review stale/cancelled',
                coverage=dict(selected_ids=list(range(20)), total_count=40))))
        current = advisor.current(legacy, r, NOW)
        self.assertFalse(current['available'])
        self.assertIn('older backend', current['status'])
        self.assertNotIn('stages', current)
        self.assertEqual(current['decision']['final_verdict'], 'NO_TRADE')
        self.assertEqual(legacy['stages']['critic']['coverage']['total_count'], 40)

    def test_private_data_never_enters_role_inputs(self):
        r = result()
        r.update(account=dict(login=1234, balance=98765), positions=[dict(ticket=1234)], credentials='secret')
        stages = self.stages(r)
        wire = json.dumps(dict(critic=hierarchy.critic_input(r), context=hierarchy.context_input(r, stages['critic']), senior=advisor.digest(r)))
        for secret in ('login', 'balance', 'positions', 'credentials', 'secret', '98765'):
            self.assertNotIn(secret, wire)

    def test_cross_process_lock_failure_never_spends(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            handle = ai.acquire_archive_lock(store.path)
            try:
                with patch('news_ai.request_json') as send:
                    self.assertFalse(store.advisory(result(), analyze=True)['available'])
                    send.assert_not_called()
                self.assertEqual(store.requests_today, 0)
            finally: handle.close()

    def test_concurrent_same_symbol_reservation_and_reloaded_cache(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.REQUEST_INTERVAL', 0):
            first, second = ai.NewsAI(folder), ai.NewsAI(folder)
            entered, release = threading.Event(), threading.Event()
            r = result(); r['valid_until'] = __import__('time').time() + 60
            def send(*args, **kwargs):
                if kwargs['role'] == 'critic': entered.set(); release.wait(5)
                return send_stage(*args, **kwargs)
            with patch('news_ai.request_json', side_effect=send) as network:
                thread = threading.Thread(target=lambda: first.advisory(r, analyze=True)); thread.start()
                self.assertTrue(entered.wait(5))
                self.assertFalse(second.advisory(r, analyze=True)['available'])
                release.set(); thread.join(5)
                self.assertFalse(thread.is_alive())
                self.assertTrue(second.advisory(r, analyze=True)['available'])
                self.assertEqual(network.call_count, 3)
            self.assertEqual(ai.NewsAI(folder).requests_today, 3)

    def test_failed_each_stage_charges_only_explicit_attempts(self):
        for failed, expected in (('critic', 1), ('context', 2), ('senior', 3)):
            with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', return_value=NOW), patch('news_ai.REQUEST_INTERVAL', 0):
                store = ai.NewsAI(folder)
                def send(*args, **kwargs):
                    durable = ai.NewsAI(folder)
                    self.assertEqual(durable.requests_today, store.requests_today)
                    if kwargs['role'] == failed: raise TimeoutError('Provider failed')
                    return send_stage(*args, **kwargs)
                with patch('news_ai.request_json', side_effect=send):
                    row = store.advisory(result(), analyze=True)
                self.assertFalse(row['available'])
                self.assertEqual(store.requests_today, expected)
                self.assertEqual(sum(ai.NewsAI(folder).role_requests.values()), expected)
                cached = store.advisory(result())
                self.assertEqual(cached['stages'][failed]['status'], 'failed')

    def test_daily_budget_cooldown_utc_reset_and_three_attempt_reservation(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', return_value=NOW), patch('news_ai.REQUEST_INTERVAL', 0):
            store = ai.NewsAI(folder)
            store.day = datetime.fromtimestamp(NOW, timezone.utc).strftime('%Y-%m-%d')
            store.requests_today = 48; store.save()
            with patch('news_ai.request_json') as send:
                self.assertFalse(store.advisory(result(), analyze=True)['available']); send.assert_not_called()
            store.requests_today = 41; store.next_attempt = NOW+4; store.save()
            with patch('news_ai.request_json') as send:
                self.assertFalse(store.advisory(result(), analyze=True)['available']); send.assert_not_called()
            store.day = '2000-01-01'; store.requests_today = 50; store.next_attempt = 0; store.save()
            with patch('news_ai.request_json', side_effect=send_stage):
                self.assertTrue(store.advisory(result(), analyze=True)['available'])
            self.assertEqual(store.requests_today, 3)
            self.assertEqual((50-ai.URGENT_RESERVE, 50-ai.ADVISOR_RESERVE), (31, 41))

    def test_ordinary_polling_and_cache_hits_cost_zero(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', return_value=NOW), patch('news_ai.REQUEST_INTERVAL', 0):
            store = ai.NewsAI(folder)
            with patch('news_ai.request_json') as send:
                store.advisory(result()); send.assert_not_called()
            with patch('news_ai.request_json', side_effect=send_stage) as send:
                store.advisory(result(), analyze=True)
                for _ in range(5): store.advisory(result(), analyze=True)
                self.assertEqual(send.call_count, 3)

    def test_changed_state_between_stages_prevents_next_spend(self):
        r = result(); fresh = copy.deepcopy(r); fresh['horizons']['day']['checklist']['market'] = 'fail'
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', return_value=NOW), patch('news_ai.REQUEST_INTERVAL', 0):
            store = ai.NewsAI(folder)
            with patch('news_ai.request_json', side_effect=send_stage) as send:
                row = store.advisory(r, analyze=True, refresh=__import__('unittest').mock.Mock(side_effect=[r, fresh]))
            self.assertFalse(row['available']); self.assertEqual(send.call_count, 1)
            self.assertEqual(store.requests_today, 1)

    def test_delayed_response_never_extends_original_expiry(self):
        clock = [NOW]
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', side_effect=lambda: clock[0]), patch('news_ai.REQUEST_INTERVAL', 0):
            store = ai.NewsAI(folder)
            def send(*args, **kwargs):
                clock[0] += 61
                return send_stage(*args, **kwargs)
            with patch('news_ai.request_json', side_effect=send) as network:
                row = store.advisory(result(), analyze=True)
            self.assertFalse(row['available']); self.assertEqual(network.call_count, 1)
            self.assertEqual(store.advisories[result()['instrument']['symbol']]['valid_until'], NOW+60)

    def test_cancellation_spends_nothing(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'):
            store = ai.NewsAI(folder)
            with patch('news_ai.request_json') as send:
                store.advisory(result(), analyze=True, cancelled=lambda: True); send.assert_not_called()
            self.assertEqual(store.requests_today, 0)

    def test_each_stage_obeys_shared_request_interval(self):
        clock, starts = [NOW], []
        def wait(seconds): clock[0] += seconds
        def send(*args, **kwargs):
            starts.append(clock[0])
            return send_stage(*args, **kwargs)
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.load', return_value='test-key'), patch('news_ai.time.time', side_effect=lambda: clock[0]), patch('news_ai.time.sleep', side_effect=wait):
            store = ai.NewsAI(folder)
            with patch('news_ai.request_json', side_effect=send):
                self.assertTrue(store.advisory(result(), analyze=True)['available'])
            self.assertEqual(starts, [NOW, NOW+ai.REQUEST_INTERVAL, NOW+2*ai.REQUEST_INTERVAL])
            self.assertEqual(store.next_attempt, NOW+3*ai.REQUEST_INTERVAL)

    def test_short_window_decay_matches_exponential_rule(self):
        def mass(age):
            row = dict(story('ECB raises rates', 'Primary'), published=NOW-age)
            score = news.assess([row], contract(), [], NOW)['news_pressure']['15m']['score']
            self.assertGreater(score, 0)
            return -news.M0 * math.log(1-score/100)
        self.assertAlmostEqual(mass(451)/mass(1), math.exp(-1), delta=.005)

    def test_short_window_boundaries_decay_and_empty_coverage(self):
        for label, seconds in (('15m', 900), ('1h', 3600), ('4h', 14400)):
            rows = [dict(story('ECB raises rates', 'Primary'), published=NOW-seconds),
                    dict(story('ECB cuts rates', 'Other'), published=NOW-seconds-1),
                    dict(story('ECB raises rates sharply', 'Undated'), published=None)]
            assessed = news.assess(rows, contract(), [], NOW)
            w = assessed['news_pressure'][label]
            self.assertEqual(w['count'], 1)
            self.assertEqual(w['decay_tau_seconds'], seconds/2)
            self.assertEqual(w['undated_records'], 1)
            self.assertEqual(set(assessed['horizons']), {'day', 'week'})
        empty = news.assess([], contract(), [], NOW)
        self.assertFalse(empty['news_pressure']['15m']['available'])
        self.assertEqual(empty['news_pressure']['15m']['score'], 0)

    def test_short_windows_do_not_change_day_week_or_calibration(self):
        rows = [dict(story('ECB raises rates', 'Primary'), published=NOW-100)]
        a = news.assess(rows, contract(), [], NOW)
        b = news.assess(rows, contract(), [], NOW)
        self.assertEqual(a['horizons'], b['horizons'])
        import news_calibration
        self.assertEqual(news_calibration.HORIZON_SECONDS, dict(day=86400, week=604800))


if __name__ == '__main__': unittest.main()
