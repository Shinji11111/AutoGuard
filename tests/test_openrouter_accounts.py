import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/tracker'))
import news_ai as ai
import openrouter_key as credentials
from test_news_advisor import result, send_stage, NOW
from test_news_ai import story, output


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.keys=['sk-or-test-primary','sk-or-test-secondary']
        self.pool=patch('openrouter_key.load_all',return_value=self.keys)
        self.pool.start()
        self.addCleanup(self.pool.stop)

    def test_exhausted_primary_selects_secondary_without_global_limit(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_ai.time.time',return_value=NOW):
            store=ai.NewsAI(folder)
            for key,remaining in zip(self.keys,[0,43]):
                store.account_capacity[store.account_id(key)]=dict(status='verified',checked_at=NOW,
                    account_attempts_at_check=0,free_requests=dict(used=50-remaining,limit=50,remaining=remaining))
            self.assertEqual(store.choose_key(),self.keys[1])
            self.assertFalse(store.limit_state()['reached'])
            store.requests_today=50
            store.day=__import__('datetime').datetime.fromtimestamp(NOW,__import__('datetime').timezone.utc).strftime('%Y-%m-%d')
            self.assertTrue(store.limit_state()['reached'])

    def test_daily_exhaustion_continues_same_critic_input_on_secondary(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_ai.time.time',return_value=NOW), patch('news_ai.REQUEST_INTERVAL',0):
            store=ai.NewsAI(folder)
            seen=[]
            def send(key,*args,**kwargs):
                seen.append((key,args[0],kwargs['role']))
                if key==self.keys[0]: raise ai.AnalysisError('Daily quota',code=429,daily_limit=True)
                self.assertEqual(ai.NewsAI(folder).requests_today,store.requests_today)
                return send_stage(key,*args,**kwargs)
            with patch('news_ai.request_json',side_effect=send): row=store.advisory(result(),analyze=True)
            self.assertTrue(row['available'],row)
            self.assertEqual(store.requests_today,4)
            self.assertEqual(seen[0][1],seen[1][1])
            self.assertEqual([s[2] for s in seen],['critic','critic','context','senior'])
            self.assertEqual([s[0] for s in seen],[self.keys[0]]+[self.keys[1]]*3)
            self.assertEqual(len(ai.NewsAI(folder).account_blocks),1)

    def test_bulk_failover_retains_records_and_charges_both_requests(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_ai.REQUEST_INTERVAL',0):
            store=ai.NewsAI(folder)
            seen=[]
            def send(key,records,**kwargs):
                seen.append((key,records))
                if key==self.keys[0]: raise ai.AnalysisError('Invalid credential',code=401)
                return ai.validate(output(records),records),{},'test'
            with patch('news_ai.request',side_effect=send): store.refresh([story()],single_batch=True)
            self.assertEqual(store.requests_today,2)
            self.assertEqual(store.pending([story()]),[])
            self.assertEqual(seen[0][1],seen[1][1])
            self.assertEqual(store.account_attempts[store.account_id(self.keys[0])],1)
            self.assertEqual(store.account_attempts[store.account_id(self.keys[1])],1)

    def test_temporary_throttle_honors_cooldown_without_rotating(self):
        with tempfile.TemporaryDirectory() as folder:
            store=ai.NewsAI(folder)
            with patch('news_ai.request',side_effect=ai.AnalysisError('Temporary throttle',code=429)) as send:
                store.refresh([story()],single_batch=True)
            self.assertEqual(send.call_count,1)
            self.assertFalse(store.account_blocks)
            self.assertGreater(store.next_attempt,ai.time.time())

    def test_both_accounts_depleted_stops_without_network_and_resets_at_midnight(self):
        clock=[NOW]
        with tempfile.TemporaryDirectory() as folder, patch('news_ai.time.time',side_effect=lambda:clock[0]):
            store=ai.NewsAI(folder)
            until=(int(NOW//86400)+1)*86400
            store.account_blocks={store.account_id(k):dict(until=until) for k in self.keys}
            self.assertTrue(store.limit_state()['reached'])
            with patch('news_ai.request_json') as send: row=store.advisory(result(),analyze=True)
            send.assert_not_called()
            self.assertFalse(row['available'])
            clock[0]=until
            self.assertFalse(store.limit_state()['reached'])

    def test_quota_projection_counts_only_attempts_on_its_account(self):
        with tempfile.TemporaryDirectory() as folder, patch('news_ai.time.time',return_value=NOW):
            store=ai.NewsAI(folder)
            for key in self.keys:
                store.account_capacity[store.account_id(key)]=dict(status='verified',checked_at=NOW,
                    account_attempts_at_check=0,free_requests=dict(used=0,limit=50,remaining=50))
            store.account_attempts[store.account_id(self.keys[0])]=10
            _,rows=store.accounts()
            self.assertEqual([r['remaining'] for r in rows],[40,50])
            self.assertNotIn(self.keys[0],json.dumps(store.snapshot([])))


class CredentialTests(unittest.TestCase):
    def test_add_preserves_primary_encrypts_secondary_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as folder, patch('openrouter_key.credential_path',return_value=Path(folder)/'primary.dpapi'),patch('openrouter_key.load',return_value='sk-or-primary'),patch('openrouter_key.os.name','nt'),patch('openrouter_key.crypt',side_effect=lambda data,decrypt=False: data[4:] if decrypt else b'ENC:'+data):
            self.assertFalse(credentials.add('sk-or-primary'))
            self.assertTrue(credentials.add('sk-or-secondary'))
            self.assertEqual(credentials.load_all(),['sk-or-primary','sk-or-secondary'])
            self.assertFalse(credentials.add('sk-or-secondary'))
            self.assertTrue(credentials.additional_path().read_bytes().startswith(b'ENC:'))


if __name__=='__main__': unittest.main()
