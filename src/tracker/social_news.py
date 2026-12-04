"""Allowlisted publisher posts, normalized into the shared news data gatherer."""
import hashlib
import json
import os
from datetime import datetime
from urllib.parse import urlencode
import news_transport

# Domain-owned Bluesky handles and established publisher X accounts only.
ACCOUNTS = {
    'Financial Times · Bluesky': ('bluesky', 'financialtimes.com', 'Financial Times'),
    'Bloomberg · Bluesky': ('bluesky', 'bloomberg.com', 'Bloomberg'),
    'Reuters · X': ('x', 'Reuters', 'Reuters'),
    'Federal Reserve · X': ('x', 'federalreserve', 'Federal Reserve'),
    'FXStreet · X': ('x', 'FXStreetNews', 'FXStreet'),
    'CNBC · X': ('x', 'CNBC', 'CNBC'),
}
FEEDS = tuple((label, 'Macro', '') for label in ACCOUNTS)
INTERVAL = 120


def parse(data, label, now):
    from news_intelligence import valid_url

    platform, account, publisher = ACCOUNTS[label]
    if not isinstance(data, dict):
        raise ValueError('Invalid social feed')
    out = []
    if platform == 'x':
        if data.get('errors'):
            raise ValueError('X returned incomplete data; collection not verified')
        includes = data.get('includes')
        users = includes.get('users') if isinstance(includes, dict) else None
        authors = {}
        if isinstance(users, list):
            for user in users:
                if isinstance(user, dict) and isinstance(user.get('id'), str) and isinstance(user.get('username'), str):
                    authors[user['id']] = user['username']
        feed = data.get('data', [])
    else:
        feed = data.get('feed')
    if not isinstance(feed, list):
        raise ValueError('Invalid social feed entries')
    for item in feed:
        if not isinstance(item, dict):
            continue
        if platform == 'x':
            post = record = item
            author_id = post.get('author_id')
            author = authors.get(author_id) if isinstance(author_id, str) else None
        else:
            post = item.get('post')
            if item.get('reason') or not isinstance(post, dict):
                continue
            profile = post.get('author')
            author = profile.get('handle') if isinstance(profile, dict) else None
            record = post.get('record')
        if not isinstance(author, str) or author.lower() != account.lower() or not isinstance(record, dict):
            continue
        if record.get('reply') or post.get('referenced_tweets'):
            continue
        text = record.get('text')
        created = record.get('createdAt') or record.get('created_at')
        if not isinstance(text, str) or not isinstance(created, str):
            continue
        text = text.strip()
        try:
            date = datetime.fromisoformat(created.replace('Z', '+00:00'))
            if date.tzinfo is None:
                continue
            stamp = date.timestamp()
        except (ValueError, TypeError, OverflowError):
            continue
        if not text or not 0 < stamp <= now + 300:
            continue
        key = post.get('uri') if platform == 'bluesky' else post.get('id')
        if not isinstance(key, str) or not key or any(c.isspace() for c in key):
            continue
        post_id = key.rsplit('/', 1)[-1] if platform == 'bluesky' else key
        if not post_id:
            continue
        url = ('https://bsky.app/profile/%s/post/%s' % (account, post_id)
               if platform == 'bluesky' else 'https://x.com/%s/status/%s' % (account, post_id))
        if not valid_url(url):
            continue
        out.append(dict(id=hashlib.sha256((label + key).encode()).hexdigest(),
            title=text[:1000], summary=text[1000:3500], url=url, source=label,
            publisher=publisher, platform=platform, account=account, category='Macro',
            published=stamp, first_seen=now, last_seen=now))
    return out


def fetch(label, now):
    platform, account, _ = ACCOUNTS[label]
    headers = {}
    if platform == 'x':
        token = os.environ.get('AUTOGUARD_X_BEARER_TOKEN', '').strip()
        if not token:
            raise ValueError('Not configured: set AUTOGUARD_X_BEARER_TOKEN for official X API access')
        headers['Authorization'] = 'Bearer ' + token
        params = {'query': 'from:%s -is:retweet -is:reply' % account,
                  'max_results': 100, 'tweet.fields': 'created_at,author_id,referenced_tweets',
                  'expansions': 'author_id', 'user.fields': 'username'}
        url = 'https://api.x.com/2/tweets/search/recent?' + urlencode(params)
    else:
        url = 'https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?' + urlencode(
            {'actor': account, 'limit': 100, 'filter': 'posts_no_replies'})
    return parse(json.loads(news_transport.read(url, headers)), label, now)
