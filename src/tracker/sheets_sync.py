"""Pushes each account's analysis to a Google Sheet through the Apps Script web app (google_sheet/Code.gs)."""
import json, time, hashlib, logging, os, urllib.error, urllib.request


def export_payload(payload, cfg):
    """Apply field selection/redaction before hashing AND before every network send."""
    import hmac
    selection=cfg.get('sheets_export_fields', {})
    redacted=set(cfg.get('sheets_redact_fields', ['comment']))
    pseudonymize=cfg.get('sheets_pseudonymize_account',False)
    if pseudonymize: redacted.add('login')
    if not isinstance(selection,dict) or any(not isinstance(v,list) for v in selection.values()):
        raise ValueError('sheets_export_fields must map section names to field lists')
    def clean(value):
        if isinstance(value,dict): return {k:clean(v) for k,v in value.items() if k not in redacted}
        if isinstance(value,list): return [clean(v) for v in value]
        return value
    result=clean(payload)
    # A prebuilt review can repeat values removed from the trade.
    if isinstance(result.get('trades'),list):
        for trade,original in zip(result['trades'],payload['trades']):
            if isinstance(trade,dict) and trade!=original:
                trade.pop('review',None)
    for section,fields in selection.items():
        if section in ('token','action'): raise ValueError('Cannot remove export transport fields')
        value=result.get(section)
        if isinstance(value,dict): result[section]={k:v for k,v in value.items() if k in fields}
        elif isinstance(value,list): result[section]=[{k:v for k,v in row.items() if k in fields} if isinstance(row,dict) else row for row in value] if fields else []
    acct=payload.get('acct',{})
    login=acct.get('login')
    if login is None: raise ValueError('Export account identity missing')
    if pseudonymize or 'login' in redacted:
        key=cfg.get('sheets_token','')
        if not key: raise ValueError('Pseudonymization needs configured Sheets token')
        login='AG-'+hmac.new(key.encode(),(str(acct.get('server',''))+'|'+str(login)).encode(),hashlib.sha256).hexdigest()[:20]
    result.setdefault('acct',{})['login']=login
    # Routing is always server-scoped, even when the visible login is retained.
    key=login if str(login).startswith('AG-') else hashlib.sha256((str(acct.get('server',''))+'\n'+str(login)).encode()).hexdigest()[:24]
    result['acct']['account_key']=key
    if str(login).startswith('AG-'):
        identity_fields=('id','name','server','company') if pseudonymize else ('id',)
        for section in ('acct','meta'):
            if isinstance(result.get(section),dict):
                for field in identity_fields:
                    result[section].pop(field,None)
    result['token']=payload['token'];result['action']=payload['action']
    # Receiver expects these sections, even when their contents are withheld.
    if payload['action']=='full':
        result.setdefault('stats',{})
        for name in ('trades','curve','daily','dows','hours','origins','closers','symbols','insights'):result.setdefault(name,[])
    return result


def post(url, obj):
    req = urllib.request.Request(url, json.dumps(obj).encode(), {'Content-Type': 'text/plain'})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:          # Apps Script answers via a redirect; urllib follows it
            res = json.loads(r.read().decode() or '{}')
    except urllib.error.HTTPError as exc:
        exc.close()
        raise
    if not res.get('ok'):
        raise RuntimeError(res.get('error', 'unknown error from Apps Script'))


def loop(CFG, S, ACC, DIRTY, STATE_LOCK, analysis, data_dir):
    sp = os.path.join(data_dir, 'sync_state.json')
    try:
        with open(sp) as f: done = json.load(f)
    except Exception: done = {}
    with STATE_LOCK:
        DIRTY.update(ACC)                  # on start: re-check every saved account (only changed ones are sent)
    last_live, wait = 0, 0
    while True:
        try:
            with STATE_LOCK:
                pending = list(DIRTY)
            for l in pending:
                # Claim before reading/sending: a concurrent new update stays queued.
                with STATE_LOCK:
                    DIRTY.discard(l)
                try:
                    a = analysis(l, {'limit': ['1000']})
                    if not a: continue
                    c = a['curve']
                    if len(c) > 1500: c = c[::len(c) // 1500 + 1] + [c[-1]]
                    with STATE_LOCK:
                        balance = ACC.get(l, {}).get('balance')
                    live = S['live'] or {}
                    acct = dict(a['meta'], balance=balance, equity=live.get('equity') if live.get('id') == l else None)
                    payload=export_payload(dict(a,token=CFG['sheets_token'],action='full',acct=acct,curve=c,algo=S.get('algo')),CFG)
                    h = hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
                    if done.get(l) != h:
                        post(CFG['sheets_url'], payload)
                        saved = dict(done, **{l: h})
                        with open(sp + '.tmp', 'w') as f: json.dump(saved, f)
                        os.replace(sp + '.tmp', sp)
                        done = saved
                except Exception:
                    with STATE_LOCK:
                        DIRTY.add(l)
                    raise
                S['sync'] = 'Sheets synced ' + time.strftime('%H:%M')
            lv = S['live']
            if lv and time.time() - last_live > 300:             # light balance/equity refresh every 5 min while MT5 is connected
                with STATE_LOCK:
                    server = lv.get('server') or ACC.get(lv['id'], {}).get('server', '')
                post(CFG['sheets_url'], export_payload(dict(token=CFG['sheets_token'], action='live',
                                             acct=dict(login=lv['login'],server=server, balance=lv['balance'], equity=lv['equity'], algo=S.get('algo'))),CFG))
                last_live = time.time()
            wait = 0
        except Exception as e:
            wait = min(300, (wait or 15) * 2)                     # offline / Google hiccup: keep the data, retry with backoff
            S['sync'] = 'Sheets sync failed (%s), retrying' % str(e)[:60]; logging.info('sheets sync: %s', e)
        time.sleep(wait or 20)
