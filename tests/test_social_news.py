import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import social_news
import news_intelligence as news
import news_transport
from test_news_context import NOW, assessment, prices
import news_context


class SocialTests(unittest.TestCase):
    def test_domain_owned_author_only_no_reposts(self):
        post = dict(uri='at://did:plc:ft/app.bsky.feed.post/123', author={'handle':'financialtimes.com'},
                    record={'text':'Dollar rises after Fed hawkish policy', 'createdAt':'2026-10-05T10:00:00Z'})
        data = {'feed':[{'post':post}, {'post':post,'reason':{'$type':'repost'}},
                        {'post':dict(post,author={'handle':'imposter.bsky.social'})}]}
        rows = social_news.parse(data,'Financial Times · Bluesky',NOW)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['publisher'],'Financial Times')
        self.assertEqual(news.publisher(rows[0]['source']),'Financial Times')

    def test_x_allowlist_and_incomplete_results(self):
        data = {'includes':{'users':[{'id':'1','username':'Reuters'},{'id':'2','username':'fake'}]},
                'data':[{'id':'10','author_id':'1','text':'Euro rises', 'created_at':'2026-10-05T10:00:00Z'},
                        {'id':'11','author_id':'2','text':'Euro rises', 'created_at':'2026-10-05T10:00:00Z'}]}
        self.assertEqual(len(social_news.parse(data,'Reuters · X',NOW)),1)
        with self.assertRaises(ValueError): social_news.parse(dict(data, errors=[{}]),'Reuters · X',NOW)
        self.assertEqual(news.publisher('CNBC · X'),news.publisher('CNBC Markets'))
        self.assertEqual(news.publisher('FXStreet · X'),news.publisher('FXStreet'))

    def test_missing_token_is_explicit(self):
        with patch.dict('os.environ',{'AUTOGUARD_X_BEARER_TOKEN':''}):
            with self.assertRaisesRegex(ValueError,'Not configured'):social_news.fetch('Reuters · X',NOW)

    def test_retry_after_and_cached_data(self):
        error=urllib.error.HTTPError('https://example.org',429,'limited',{'Retry-After':'600'},None)
        self.assertEqual(news_transport.retry_delay(error,NOW,1),600)
        with tempfile.TemporaryDirectory() as folder, patch('news_intelligence.time.time',return_value=NOW):
            store=news.NewsStore(folder)
            with patch('news_transport.read',side_effect=error):
                label,items,error_text=store.fetch(('FXStreet','Forex','https://example.org'))
            self.assertEqual(store.retry[label],NOW+600)
            self.assertIn('429',error_text)
            with patch.object(store,'fetch',return_value=('unused',[],'')) as fetch:
                store.refresh()
                self.assertNotIn('FXStreet',[c.args[0][0] for c in fetch.call_args_list])

    def test_reaction_needs_post_news_move_and_no_reversal(self):
        sources=[dict(source=news_context.FF_SOURCE,last_success=NOW,error='')]
        self.assertEqual(news_context.conclusions(assessment(),[],sources,NOW,prices())['horizons']['day']['decision'],'BUY')
        for mode in ('opposite','not_yet','reversed','flat'):
            p=prices()
            if mode=='opposite':p['frames']['H1']['bars'][-1]['close']=1.18
            if mode=='not_yet':p['frames']['H1']['bars']=p['frames']['H1']['bars'][:1]
            if mode=='reversed':p['bid']=p['ask']=1.18
            if mode=='flat':p['market_state']='SIDEWAYS'
            h=news_context.conclusions(assessment(),[],sources,NOW,p)['horizons']['day']
            self.assertEqual(h['decision'],'NO TRADE',mode)
            self.assertFalse(h['action_allowed'])

    def test_social_posts_reach_shared_archive_and_assessor(self):
        label='Financial Times · Bluesky'
        post=dict(uri='at://did:plc:ft/app.bsky.feed.post/123',author={'handle':'financialtimes.com'},
                  record={'text':'ECB signals hawkish policy', 'createdAt':'2026-10-05T10:00:00Z'})
        with tempfile.TemporaryDirectory() as folder, patch('news_intelligence.time.time',return_value=NOW):
            store=news.NewsStore(folder)
            with patch('news_transport.read',return_value=json.dumps({'feed':[{'post':post}]}).encode()):
                fetched=store.fetch((label,'Macro',''))
            with patch.object(store,'fetch',side_effect=lambda f:fetched if f[0]==label else (f[0],[],'offline')):
                store.refresh()
            restored=news.NewsStore(folder)
            snapshot=restored.snapshot(limit=None)
            self.assertEqual(snapshot['items'][0]['platform'],'bluesky')
            ins=assessment()['instrument']
            h=news.assess(snapshot['items'],ins,[{'source':label,'last_success':NOW,'error':''}],NOW)['horizons']['day']
            self.assertGreater(h['score'],0)
            self.assertTrue(0<h['evidence_rating_pct']<=100)

if __name__ == '__main__':unittest.main()
