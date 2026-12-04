"""AutoGuard Tracker: reads MT5 (Python API), keeps per-account history, serves the dashboard.
Run hidden with pythonw (Start_Tracker.bat) or visible with:  py -3 tracker.py --console"""
import os, sys, json, time, threading, subprocess, logging, webbrowser, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import math
import copy
from contextvars import ContextVar
from contextlib import contextmanager
from account_identity import account_id, valid_id
from news_context import verified_broker_offset
import analytics, sheets_sync, research, sizing, journal

try:
    import MetaTrader5 as mt5
except ImportError:
    mt5 = None

HERE = os.path.dirname(os.path.abspath(__file__))
DATA, WEB = os.path.join(HERE, 'data'), os.path.join(HERE, 'dashboard')
os.makedirs(DATA, exist_ok=True)
CFG = {'port': 8765, 'poll_seconds': 3, 'terminal_path': '', 'auto_open': True, 'open_as_app': True, 'sheets_url': '', 'sheets_token': '', 'browser_path': ''}
try:
    with open(os.path.join(HERE, 'config.json'), encoding='utf-8-sig') as config_file:
        CFG.update(json.load(config_file))
except Exception:
    pass
URL = 'http://127.0.0.1:%d/' % CFG['port']
if os.environ.get('AUTOGUARD_TERMINAL_PATH'):
    CFG['terminal_path'] = os.environ['AUTOGUARD_TERMINAL_PATH']
LOG = os.path.join(HERE, 'tracker.log')


def request_dashboard():
    request = urllib.request.Request(URL + 'api/open', headers={'X-AutoGuard': '1'})
    with urllib.request.urlopen(request, timeout=3) as response:
        response.read()


if __name__ == '__main__':
    import runtime_guard
    RUNTIME_LOCK = runtime_guard.acquire(DATA, CFG['port'])
    if RUNTIME_LOCK is None:
        if '--open' in sys.argv:
            try:
                request_dashboard()
            except urllib.error.HTTPError as exc:
                exc.close()
            except Exception:
                pass
        sys.exit(0)
    try:
        if os.path.getsize(LOG) > 1_000_000:
            os.remove(LOG)
    except OSError:
        pass
sys.stdout = sys.stdout or open(os.devnull, 'w')
sys.stderr = sys.stderr or open(os.devnull, 'w')
logging.basicConfig(filename=LOG, level=logging.INFO, format='%(asctime)s %(message)s')
if '--console' in sys.argv:
    logging.getLogger().addHandler(logging.StreamHandler())

S = {'ui': 0, 'running': False, 'connected': False, 'login': None, 'live': None, 'sync': '', 'algo': None, 'error': '' if mt5 else 'MetaTrader5 package missing. Install it from AutoGuard settings, or use CSV / sample data in Indicator Lab.'}
ACC, DIRTY = {}, set()                                   # canonical server/login identity -> small summary for the account switcher
STATE_LOCK = threading.Lock()
MT5_LOCK = threading.RLock()
LAB = research.Research(os.path.join(DATA, 'research'), mt5, S, MT5_LOCK)
TEST_LOCK = threading.Lock()
import lab_replay
from sr_scanner import MajorSRScanner
from strategy_maker.service import StrategyMaker
STRATEGY_MAKER = StrategyMaker(LAB)
SR_SCANNER = MajorSRScanner(mt5, S, MT5_LOCK)
def replay_terminal():
    if CFG['terminal_path']:return os.path.dirname(CFG['terminal_path'])
    with MT5_LOCK:
        info=mt5.terminal_info() if mt5 and S.get('connected') else None
        return getattr(info,'path','')
REPLAY = lab_replay.Manager(LAB, replay_terminal)
FROM, TO = datetime(2000, 1, 1), lambda: datetime.now() + timedelta(days=3)


def jload(p, d):
    try:
        with open(p, encoding='utf-8-sig') as f: return json.load(f)
    except Exception:
        return d


SAVE_LOCK = threading.Lock()


def jsave(p, o):
    with SAVE_LOCK:
        _jsave(p, o)


def _jsave(p, o):
    import tempfile
    fd, temporary = tempfile.mkstemp(prefix=os.path.basename(p) + '.', suffix='.tmp', dir=os.path.dirname(p))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f: json.dump(o, f)
        os.replace(temporary, p)
    finally:
        if os.path.exists(temporary): os.remove(temporary)


fpath = lambda l: os.path.join(DATA, 'float_%s.json' % l)


def track_float(login, ai, fl, persist=True):
    """Worst floating loss seen while the tracker ran (balance - equity). Closed-trade drawdown cannot see this."""
    changed = 'since' not in fl
    fl.setdefault('since', time.time())
    loss = ai.balance - ai.equity
    if loss > fl.get('amt', 0):
        fl.update(amt=round(loss, 2), pct=round(loss / ai.balance * 100, 2) if ai.balance > 0 else None, ts=time.time())
        changed = True
    if changed and persist: jsave(fpath(login), fl)


apath = lambda l: os.path.join(DATA, 'account_%s.json' % l)
rpath = lambda l: os.path.join(DATA, 'risk_%s.json' % l)


_observation = ContextVar('broker_observation', default=None)


@contextmanager
def observation(expected):
    verify_observation(expected)
    terminal=mt5.terminal_info()
    if terminal is None: raise RuntimeError('Terminal session unavailable')
    token=_observation.set((expected, getattr(terminal,'path',None), getattr(terminal,'data_path',None)))
    try:
        yield
        verify_observation(expected)
    finally:
        _observation.reset(token)


def broker_call(name,*args,**kwargs):
    observation_state=_observation.get()
    if observation_state: verify_observation(observation_state[0])
    result=getattr(mt5,name)(*args,**kwargs)
    if observation_state:
        verify_observation(observation_state[0])
        terminal=mt5.terminal_info()
        if terminal is None or (getattr(terminal,'path',None),getattr(terminal,'data_path',None))!=observation_state[1:]:
            raise RuntimeError('Terminal session changed during observation')
    return result


def verify_observation(expected):
    current=mt5.account_info()
    if current is None or (current.login,current.server)!=(expected.login,expected.server):
        raise RuntimeError('Account changed during observation; staged data discarded')


def load_accounts():
    # Metadata validates the legacy archive's identity. Unscoped sidecars are
    # preserved for manual recovery: a login-only risk/note file may be mixed.
    for name in sorted(os.listdir(DATA)):
        if not name.startswith('account_') or not name.endswith('.json'): continue
        source=os.path.join(DATA,name)
        data=jload(source,None)
        try:
            meta=data['meta']; identity=account_id(meta['login'],meta['server'])
            filename=name[len('account_'):-5]
            if valid_id(filename) and filename!=identity: continue
            if not valid_id(filename) and filename!=str(meta['login']): continue
            meta['id']=identity
            target=apath(identity)
            if source!=target:
                if not os.path.exists(target): jsave(target,data)
                data=jload(target,None)
                if not data or account_id(data['meta']['login'],data['meta']['server'])!=identity: continue
                meta=dict(data['meta'],id=identity)
            with STATE_LOCK:
                ACC[identity]=dict(meta,balance=data.get('balance'),updated=data.get('updated'))
        except (ValueError,KeyError,TypeError):
            logging.warning('Preserved ambiguous account archive: %s',name)


def mt5_running():
    try:
        if CFG['terminal_path']:
            # An unrelated terminal must not cause initialize(path=...) to launch ours.
            requested = os.path.normcase(os.path.abspath(CFG['terminal_path']))
            script = "Get-CimInstance Win32_Process -Filter \"Name='terminal64.exe'\" | Select-Object -ExpandProperty ExecutablePath | ConvertTo-Json -Compress"
            r = subprocess.run(['powershell', '-NoProfile', '-Command', script], capture_output=True, text=True,
                               timeout=10, creationflags=0x08000000)
            paths = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []
            if isinstance(paths, str): paths = [paths]
            return any(isinstance(p, str) and os.path.normcase(os.path.abspath(p)) == requested for p in paths or [])
        r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq terminal64.exe', '/NH'], capture_output=True, text=True, creationflags=0x08000000)
        return 'terminal64.exe' in r.stdout.lower()
    except Exception:
        return False


def find_window():
    """Windows only. Returns (hwnd or None, reliable). hwnd = the already-open dashboard window (Brave/Chrome app window or tab titled 'AutoGuard Tracker')."""
    try:
        import ctypes
        from ctypes import wintypes
        u, found = ctypes.windll.user32, []
        EP = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.EnumWindows.argtypes = [EP, wintypes.LPARAM]

        def cb(h, _):
            try:
                if u.IsWindowVisible(h):
                    n = u.GetWindowTextLengthW(h)
                    if n:
                        b, c = ctypes.create_unicode_buffer(n + 1), ctypes.create_unicode_buffer(256)
                        u.GetWindowTextW(h, b, n + 1); u.GetClassNameW(h, c, 256)
                        if 'AutoGuard Tracker' in b.value and c.value.startswith('Chrome_WidgetWin'): found.append(h)
            except Exception:
                pass
            return True
        u.EnumWindows(EP(cb), 0)
        return (found[0] if found else None), True
    except Exception:
        return None, False


def raise_window(h):
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        for f, at in ((u.IsIconic, [wintypes.HWND]), (u.ShowWindow, [wintypes.HWND, ctypes.c_int]),
                      (u.SetForegroundWindow, [wintypes.HWND]), (u.BringWindowToTop, [wintypes.HWND])):
            f.argtypes = at
        if u.IsIconic(h): u.ShowWindow(h, 9)                       # restore if minimized
        u.keybd_event(0x12, 0, 0, 0); u.SetForegroundWindow(h); u.keybd_event(0x12, 0, 2, 0)   # Alt-tap lets Windows allow the focus switch
        u.BringWindowToTop(h)
    except Exception:
        logging.exception('raise_window')


def close_window():
    """AutoGuard.exe asks for the dashboard window to be closed (e.g. MT5 closed and that rule is on)."""
    h, _ = find_window()
    if not h: return False
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.PostMessageW(h, 0x0010, 0, 0)                            # WM_CLOSE
        # A terminal restart can reopen immediately; do not treat the closed
        # dashboard's startup stamp or last heartbeat as a still-opening window.
        S['ui'] = 0
        try: os.remove(STAMP)
        except FileNotFoundError: pass
        return True
    except Exception:
        logging.exception('close_window')
        return False


STAMP, OPEN_LOCK = os.path.join(DATA, 'last_open.stamp'), threading.Lock()


def launched_recently(sec=12):                                     # the browser needs a few seconds before its window is visible
    try: return time.time() - os.path.getmtime(STAMP) < sec
    except OSError: return False


def open_dashboard(force=False):
    """Opens the dashboard ONCE. If it is already open (or just being opened), an explicit request (force) only brings it to the front."""
    if not (force or CFG['auto_open']): return
    with OPEN_LOCK:                                                # startup fires several triggers at once: only one may launch
        h, reliable = find_window()
        age = time.time() - S['ui']
        blind = (not reliable) or (not CFG['open_as_app'])         # tabs / non-Windows: cannot see the window, trust the page's polling instead
        if h or (blind and age < 90) or launched_recently():
            logging.info('dashboard already open or opening (window=%s, page polled %.0fs ago) - not opening another', bool(h), age)
            if h and force: raise_window(h)
            return
        logging.info('opening dashboard')
        try: open(STAMP, 'w').close()
        except OSError: pass
        if CFG['open_as_app']:
            for e in ([CFG['browser_path']] if CFG['browser_path'] else []) + [
                    r'%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe',
                    r'%ProgramFiles(x86)%\BraveSoftware\Brave-Browser\Application\brave.exe',
                    r'%LocalAppData%\BraveSoftware\Brave-Browser\Application\brave.exe',
                    r'%ProgramFiles%\Google\Chrome\Application\chrome.exe',
                    r'%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe']:
                e = os.path.expandvars(e)
                if os.path.exists(e):
                    logging.info('launching %s', e)
                    subprocess.Popen([e, '--app=' + URL, '--start-maximized']); return
            logging.info('Brave/Chrome not found - opening in the default browser')
        webbrowser.open(URL)


# ---------- risk / reward: remember the FIRST stop-loss & take-profit each position ever had ----------
def rmoney(side, sym, vol, a, b, *, loss):
    v = broker_call('order_calc_profit',mt5.ORDER_TYPE_BUY if side == 'buy' else mt5.ORDER_TYPE_SELL, sym, vol, a, b)
    if v is None:
        return None
    if loss:
        return -v if v < 0 else None
    return v if v > 0 else None


def snap_positions(poss, risk, server, login=None):
    changed = False
    for p in poss:
        side, r = ('buy' if p.type == 0 else 'sell'), risk.setdefault(str(p.identifier), {})
        terminal=broker_call('terminal_info',)
        if terminal:
            ea=journal.read_ea(os.path.join(terminal.data_path,'MQL5','Files'),login if login is not None else S['login'],p.identifier,server)
            if ea:
                fields = dict(ea, risk=ea['initial_risk'])
                if any(r.get(k) != v for k, v in fields.items()):
                    r.update(fields); changed=True
        stop_distance = p.price_open - p.sl if side == 'buy' else p.sl - p.price_open
        if p.sl>0 and stop_distance>0 and not r.get('original_entry'):
            r.update(schema=4, original_entry=p.price_open, original_stop=p.sl, original_target=p.tp or None,
                     risk_distance=stop_distance, initial_volume=p.volume,
                     plan_source='first tracker observation; commission/spread unknown', exit_mode='unknown')
            changed=True
        if p.sl > 0 and not r.get('risk'):
            stop_risk = rmoney(side, p.symbol, p.volume, p.price_open, p.sl, loss=True)
            if stop_risk is not None:
                r['risk'] = stop_risk
                changed = True
        if p.tp > 0 and not r.get('reward'):
            target_reward = rmoney(side, p.symbol, p.volume, p.price_open, p.tp, loss=False)
            if target_reward is not None:
                r['reward'] = target_reward
                changed = True
    return changed


def attach_risk(t, risk):
    r = risk.get(str(t['id']), {})
    if not r.get('risk') and t.get('entry'):                      # fallback: order history (trades from before the tracker ran)
        try:
            o = sorted(broker_call('history_orders_get',position=t['id']) or [], key=lambda x: x.time_setup)
            sl, tp = next((x.sl for x in o if x.sl > 0), 0), next((x.tp for x in o if x.tp > 0), 0)
            if sl: r = {'risk': rmoney(t['side'], t['symbol'], t['vol'], t['entry'], sl, loss=True),
                        'reward': rmoney(t['side'], t['symbol'], t['vol'], t['entry'], tp, loss=False) if tp else None}
        except RuntimeError:
            raise
        except Exception:
            pass
    t['risk'] = r.get('risk')
    t['planned_rr'] = round(r['reward'] / r['risk'], 2) if r.get('reward') and r.get('risk') else None
    t['checked'] = True


def refresh_history(ai, open_ids, risk, persist=True):
    with observation(ai):
        return _refresh_history(ai,open_ids,risk,persist)


def _refresh_history(ai, open_ids, risk, persist=True):
    identity=account_id(ai.login, ai.server)
    verify_observation(ai)
    raw = broker_call('history_deals_get',FROM, TO())
    if raw is None:
        raise RuntimeError('Broker history unavailable: %s' % (mt5.last_error(),))
    keys = ('ticket', 'time', 'type', 'entry', 'position_id', 'volume', 'price', 'commission', 'swap', 'profit', 'fee', 'symbol', 'reason', 'comment')
    deals = [{k: getattr(d, k, '' if k in ('comment', 'symbol') else 0) for k in keys} for d in raw]
    trades, cash, adj, orl = analytics.build(deals, open_ids)
    previous = jload(apath(identity), {})
    old = {t['id']: t for t in previous.get('trades', [])}
    notes=jload(os.path.join(DATA,'journal_%s.json'%identity),{})
    terminal=broker_call('terminal_info',)
    retryable_excursion_sources = (None, '', 'unavailable: historical M1 candles missing')
    for i,t in enumerate(trades):
        o=old.get(t['id'],{})
        for k in journal.FIELDS+journal.EXCURSIONS+('risk','planned_rr','checked','missing_excursion_minutes','rules_version','excursion_tick_count','excursion_coverage','excursion_max_gap_ms'):
            if k in o and k not in t: t[k]=o[k]
        if not t.get('checked'): attach_risk(t,risk)
        observed=risk.get(str(t['id']),{})
        ea=journal.read_ea(os.path.join(terminal.data_path,'MQL5','Files'),ai.login,t['id'],ai.server) if terminal else {}
        for k,v in dict(observed,**ea).items():
            if k not in ('id','symbol','open') and v is not None: t[k]=v
        if t.get('initial_risk'): t['risk']=t['initial_risk']
        if t.get('excursion_source') in retryable_excursion_sources and t.get('entry') and t['close']-t['open']<=86400:
            try:
                ticks=broker_call('copy_ticks_range',t['symbol'],datetime.fromtimestamp(t['open'],timezone.utc),datetime.fromtimestamp(t['close'],timezone.utc),mt5.COPY_TICKS_INFO)
                if ticks is not None and 0<len(ticks)<=250000:
                    values=[{k:float(tick[k]) for k in ('time','time_msc','bid','ask')} for tick in ticks]
                    order=mt5.ORDER_TYPE_BUY if t['side']=='buy' else mt5.ORDER_TYPE_SELL
                    t.update(journal.reconstruct_ticks(t,values,lambda v,e,x:broker_call('order_calc_profit',order,t['symbol'],v,e,x)))
            except RuntimeError: raise
            except Exception: logging.debug('Tick excursion unavailable; use labeled M1 reconstruction',exc_info=True)
        if t.get('excursion_source') in retryable_excursion_sources and t.get('entry'):
            raw=broker_call('copy_rates_range',t['symbol'],mt5.TIMEFRAME_M1,datetime.fromtimestamp(t['open'],timezone.utc),datetime.fromtimestamp(t['close'],timezone.utc))
            info=broker_call('symbol_info',t['symbol'])
            if raw is not None and info:
                bars=[{k:float(b[k]) for k in ('time','high','low','spread')} for b in raw]
                order=mt5.ORDER_TYPE_BUY if t['side']=='buy' else mt5.ORDER_TYPE_SELL
                t.update(journal.reconstruct(t,bars,info.point,lambda v,e,x:broker_call('order_calc_profit',order,t['symbol'],v,e,x)))
            else: t['excursion_source']='unavailable: historical M1 candles missing'
        t.update(notes.get(str(t['id']),{}))
        if t.get('lifecycle_warning'):
            t['original_plan_initial_risk']=t.get('initial_risk') or t.get('risk')
            t['risk']=None; t['initial_risk']=None; t['planned_rr']=None
        trades[i]=journal.migrate(t)
    meta = dict(id=identity, login=ai.login, name=ai.name, server=ai.server, company=ai.company, currency=ai.currency,
                leverage=ai.leverage, real=ai.trade_mode == 2)
    now = time.time()
    try:
        broker_offset = verified_broker_offset(mt5, now)
    except (OSError, KeyError, ValueError):
        broker_offset = previous.get('broker_utc_offset')
    verify_observation(ai)
    staged=dict(meta=meta, trades=trades, cash=cash, adj=adj, open_real=orl, balance=ai.balance, updated=now,
                broker_utc_offset=broker_offset)
    if persist: publish_history(identity, staged)
    return staged


def publish_history(identity, staged):
    jsave(apath(identity), staged)
    with STATE_LOCK:
        ACC[identity]=dict(staged['meta'], balance=staged['balance'], updated=staged['updated'])
        DIRTY.add(identity)                            # queue for Google Sheets


def select_terminal(path):
    if not isinstance(path, str) or not os.path.isabs(path) or os.path.basename(path).lower() != 'terminal64.exe' or not os.path.isfile(path):
        raise ValueError('Choose an existing terminal64.exe.')
    with MT5_LOCK:
        if os.path.normcase(CFG['terminal_path']) != os.path.normcase(path):
            if mt5: mt5.shutdown()
            CFG['terminal_path'] = path
            S.update(connected=False, running=False, login=None, server=None, account_id=None, live=None, algo=None, error='')
    return {'ok': True}


def connection_arguments(path):
    kw = {'path': path} if path else {}
    managed = os.path.join(os.environ.get('APPDATA', ''), 'AutoGuard', 'terminals')
    if path and os.path.normcase(os.path.abspath(path)).startswith(os.path.normcase(os.path.abspath(managed)) + os.sep):
        kw['portable'] = True
    return kw


def poll_loop():
    was, login, last_total, last_full, risk, fl = False, None, None, 0, {}, {}
    retry = False
    while mt5:
        if retry:
            time.sleep(5)
            retry = False
        with MT5_LOCK:
            try:
                if not S['connected']:
                    S['running'] = mt5_running()
                    if not S['running']:                       # never call initialize() while MT5 is closed: it would launch it
                        was = False
                        retry = True
                        continue
                    kw = connection_arguments(CFG['terminal_path'])
                    if not mt5.initialize(timeout=15000, **kw):
                        S['error'] = str(mt5.last_error())
                        retry = True
                        continue
                    S['connected'], S['error'] = True, ''
                ai = mt5.account_info()
                if ai is None or not ai.login:
                    mt5.shutdown()
                    S.update(connected=False, live=None, algo=None)
                    retry = True
                    continue
                with observation(ai):
                    poss = broker_call('positions_get')
                    if poss is None:
                        raise RuntimeError('Broker positions unavailable')
                    verify_observation(ai)
                    identity=account_id(ai.login, ai.server)
                    if identity != login:
                        login, last_total, last_full = identity, None, 0
                        risk, fl = jload(rpath(identity), {}), jload(fpath(identity), {})
                    staged_risk, staged_float = copy.deepcopy(risk), copy.deepcopy(fl)
                    snap_positions(poss, staged_risk, ai.server, ai.login)
                    verify_observation(ai)
                    track_float(identity, ai, staged_float, persist=False)
                    total = broker_call('history_deals_total',FROM,TO())
                    if total is None:
                        raise RuntimeError('Broker history count unavailable')
                    verify_observation(ai)
                    staged_history=None
                    if total != last_total or time.time() - last_full > 120:
                        staged_history=refresh_history(ai, {p.identifier for p in poss}, staged_risk, persist=False)
                    live = dict(id=identity, login=ai.login, server=ai.server, balance=ai.balance, equity=ai.equity, profit=ai.profit, margin=ai.margin,
                                margin_free=ai.margin_free, margin_level=ai.margin_level, currency=ai.currency, ts=time.time(),
                                positions=[dict(id=p.identifier, symbol=p.symbol, side='buy' if p.type == 0 else 'sell', vol=p.volume,
                                                open=p.price_open, price=p.price_current, sl=p.sl, tp=p.tp, profit=p.profit + p.swap, time=p.time,
                                                initial_rr=(round(staged_risk[str(p.identifier)]['reward'] / staged_risk[str(p.identifier)]['risk'], 2)
                                                            if staged_risk.get(str(p.identifier), {}).get('risk') and staged_risk.get(str(p.identifier), {}).get('reward') else None)) for p in poss])
                    verify_observation(ai)
                    if staged_history is not None:
                        publish_history(identity, staged_history)
                        last_total, last_full = total, time.time()
                    if staged_risk!=risk: jsave(rpath(identity),staged_risk)
                    if staged_float!=fl: jsave(fpath(identity),staged_float)
                    risk, fl = staged_risk, staged_float
                    S.update(login=ai.login, server=ai.server, account_id=identity, live=live)
                try: S['algo'] = bool(mt5.terminal_info().trade_allowed)      # Algo Trading button state
                except Exception: pass
                if not was:
                    was = True; open_dashboard()               # MT5 just came up -> open the dashboard once
            except Exception:
                logging.exception('poll error')
                try: mt5.shutdown()
                except Exception: pass
                S.update(connected=False, live=None, algo=None, error='MT5 polling failed; reconnecting. Check tracker.log.')
        time.sleep(CFG['poll_seconds'])


# ---------- web server ----------
SECS = {'24h': 86400, '7d': 7 * 86400, '30d': 30 * 86400, '90d': 90 * 86400}


class InvalidAccountLimit(ValueError):
    pass


def analysis(login, q):
    limits = q.get('limit', ['300'])
    raw_limit = limits[0] if len(limits) == 1 else ''
    try:
        limit = int(raw_limit) if raw_limit.isascii() and raw_limit.isdecimal() else 0
    except ValueError:
        limit = 0
    if not 1 <= limit <= 10_000:
        raise InvalidAccountLimit('Limit must be an integer from 1 to 10000.')
    if not valid_id(login): return None
    d = jload(apath(login), None)
    if not d: return None
    try:
        if account_id(d['meta']['login'],d['meta']['server'])!=login: return None
    except (KeyError,TypeError,ValueError): return None
    rng = q.get('range', ['all'])[0]
    broker_now = time.time() + (d.get('broker_utc_offset') or 0)
    a = analytics.analyze(d['trades'], d['cash'], d['adj'], d.get('open_real', 0), d.get('balance'),
                          broker_now - SECS[rng] if rng in SECS else None,
                          ccy=d['meta'].get('currency', ''), limit=limit, broker_now=broker_now)
    fl = jload(fpath(login), {})
    a['stats'].update(max_float=fl.get('amt'), max_float_pct=fl.get('pct'))
    a['meta'], a['updated'] = d['meta'], d['updated']
    return a


def sanitize_json(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: sanitize_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_json(item) for item in value]
    return value


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = 30

    def log_message(self, *a): pass

    def send(self, body, ctype, status=200, extra_headers=None):
        self.send_response(status); self.send_header('Content-Type', ctype); self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Length', str(len(body)))
        for key, value in (extra_headers or {}).items(): self.send_header(key, value)
        self.end_headers(); self.wfile.write(body)

    def json(self, data, status=200):
        body = json.dumps(sanitize_json(data), allow_nan=False).encode('utf-8')
        self.send(body, 'application/json; charset=utf-8', status)

    def do_POST(self):
        host = self.headers.get('Host', '')
        if host not in ('127.0.0.1:%d' % CFG['port'], 'localhost:%d' % CFG['port']):
            self.close_connection = True
            return self.send_error(403)
        if self.headers.get('Origin') not in (None, 'http://'+host) or self.headers.get('X-AutoGuard') != '1':
            self.close_connection = True
            return self.send_error(403)
        body_read = False
        try:
            if self.headers.get('Transfer-Encoding'):
                self.close_connection = True
                return self.json({'error': 'Chunked transfer encoding is not supported.'}, 400)
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 90_000_000:
                self.close_connection = True
                return self.json({'error':'Request exceeds 90 MB or is empty.'}, 413)
            raw = self.rfile.read(size)
            if len(raw) != size:
                self.close_connection = True
                raise ValueError('Incomplete request body.')
            body_read = True
            p = json.loads(raw)
            if not isinstance(p, dict): raise ValueError('Expected a JSON object.')
            path = urlparse(self.path).path
            if path == '/api/terminal':
                return self.json(select_terminal(p.get('terminal_path', '')))
            if path == '/api/live-replay':
                import live_replay
                return self.json(live_replay.replay(p))
            if path == '/api/structure-outcomes':
                import structure_metrics
                return self.json(structure_metrics.measure(p))
            if path == '/api/sheets-preview':
                login=p.get('account_id')
                if not valid_id(login): raise ValueError('Exact account identity required')
                report=analysis(login,{'limit':['1000']})
                if not report: raise ValueError('Account unavailable')
                preview=sheets_sync.export_payload(dict(report,acct=report['meta'],token=CFG.get('sheets_token',''),action='full'),dict(CFG,**p.get('privacy',{})))
                preview.pop('token',None)
                return self.json(preview)
            if path == '/api/sheets-privacy':
                keys=('sheets_export_fields','sheets_redact_fields','sheets_pseudonymize_account')
                if any(k not in keys for k in p):raise ValueError('Unknown privacy preference')
                if 'sheets_redact_fields' in p and (not isinstance(p['sheets_redact_fields'],list) or any(not isinstance(k,str) for k in p['sheets_redact_fields'])):raise ValueError('Redactions must be field names')
                if 'sheets_pseudonymize_account' in p and not isinstance(p['sheets_pseudonymize_account'],bool):raise ValueError('Account alias must be true or false')
                # Validate without sending or exposing the configured authentication token.
                sheets_sync.export_payload(dict(acct=dict(login='preview'),token='preview-key',action='full'),dict(CFG,**p,sheets_token='preview-key'))
                with MT5_LOCK:
                    config_path = os.path.join(HERE, 'config.json')
                    try:
                        with open(config_path, encoding='utf-8-sig') as config_file:
                            saved = json.load(config_file)
                    except FileNotFoundError:
                        if os.path.lexists(config_path):
                            raise
                        saved = {}
                    except (OSError, ValueError) as exc:
                        raise RuntimeError('Could not read tracker config.json') from exc
                    if not isinstance(saved, dict):
                        raise RuntimeError('Tracker config.json must contain a JSON object')
                    saved.update(p)
                    jsave(config_path, saved)
                    CFG.update(p)
                    with STATE_LOCK:
                        DIRTY.update(ACC)
                return self.json(dict(ok=True,privacy=p))
            if path == '/api/news/analyze': return self.json(LAB.news_assessment(p.get('symbol', ''), analyze=True))
            if path == '/api/sr-suggestions/refresh':
                return self.json(SR_SCANNER.request_refresh(force=bool(p.get('force'))))
            if path == '/api/journal':
                login=p.get('account_id'); pid=int(p['id'])
                with STATE_LOCK:
                    if not valid_id(login) or login not in ACC or pid<=0: raise ValueError('Invalid account or position')
                values=journal.annotate(p)
                with MT5_LOCK:
                    file=os.path.join(DATA,'journal_%s.json'%login)
                    notes=jload(file,{});notes[str(pid)]=values;jsave(file,notes)
                    history=jload(apath(login),None)
                    if history:
                        for trade in history['trades']:
                            if trade['id']==pid:trade.update(values)
                        history['updated']=time.time()
                        jsave(apath(login),history)
                    with STATE_LOCK:
                        if history and login in ACC:
                            ACC[login]['updated'] = history['updated']
                        DIRTY.add(login)
                return self.json(values)
            if path == '/api/research/load': return self.json(LAB.load(p))
            if path.startswith('/api/research/strategy/'):
                return self.json(STRATEGY_MAKER.call(path.rsplit('/',1)[-1],p))
            if path.startswith('/api/research/replay/'):
                return self.json(REPLAY.call(path.rsplit('/',1)[-1],p))
            if path == '/api/research/run':
                if not TEST_LOCK.acquire(blocking=False): return self.json({'error':'Another test is running. Try again shortly.'}, 409)
                try:
                    result = LAB.run_dataset(p)
                    return self.json(result)
                finally: TEST_LOCK.release()
            return self.json({'error':'Unknown endpoint.'}, 404)
        except (ValueError, TypeError, KeyError) as e:
            if not body_read: self.close_connection = True
            return self.json({'error':str(e)}, 400)
        except Exception:
            if not body_read: self.close_connection = True
            logging.exception('research request failed')
            return self.json({'error':'Request failed. Check tracker.log for details.'}, 500)

    def do_GET(self):
        try:
            return self.handle_get()
        except InvalidAccountLimit as exc:
            return self.json({'error': str(exc)}, 400)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception:
            logging.exception('GET request failed')
            return self.json({'error': 'Request failed. Check tracker.log for details.'}, 500)

    def handle_get(self):
        host = self.headers.get('Host', '')
        if host not in ('127.0.0.1:%d' % CFG['port'], 'localhost:%d' % CFG['port']):
            return self.send_error(403)
        u = urlparse(self.path)
        if u.path in ('/api/open', '/api/closewin', '/api/focus'):
            site = self.headers.get('Sec-Fetch-Site')
            origin = self.headers.get('Origin')
            authorized = self.headers.get('X-AutoGuard') == '1' or (u.path == '/api/focus' and site == 'same-origin')
            if not authorized or site not in (None, 'same-origin') or origin not in (None, 'http://' + host):
                return self.send_error(403)
        if u.path == '/api/live-rules':
            from live_rules import SPEC
            return self.json(SPEC)
        if u.path == '/api/sr-suggestions':
            return self.json(SR_SCANNER.snapshot())
        if u.path == '/api/sheets-privacy':
            return self.json({key:CFG.get(key,default) for key,default in (
                ('sheets_export_fields',{}),('sheets_redact_fields',['comment']),('sheets_pseudonymize_account',False))})
        if u.path == '/api/sizing':
            names = parse_qs(u.query).get('symbols', ['EURUSD,XAUUSD'])[0]
            symbols = list(dict.fromkeys(s.strip() for s in names.split(',') if s.strip()))
            if not 1 <= len(symbols) <= 10 or any(len(s) > 64 for s in symbols):
                return self.json({'error': 'Enter 1–10 broker symbol names'}, 400)
            with MT5_LOCK:
                if not S['connected']:
                    return self.json({'error': 'Connect MT5 to calculate lots from current broker data', 'rows': []})
                try:
                    commission=float(parse_qs(u.query).get('commission',[-1])[0])
                    timeframe=parse_qs(u.query).get('timeframe',['M1'])[0]
                    if timeframe not in ('M1','M5','M15','M30','H1','H4','D1'):
                        return self.json({'error':'Unsupported structure timeframe'},400)
                    regime=parse_qs(u.query).get('regime',['NORMAL'])[0]
                    reward_r=float(parse_qs(u.query).get('reward_r',[2])[0])
                    if regime not in ('REDUCED','NORMAL') or not math.isfinite(reward_r) or reward_r<=0:
                        return self.json({'error':'Use REDUCED/NORMAL and a positive reward ratio'},400)
                    return self.json(sizing.table(mt5, symbols,commission,timeframe,regime,reward_r))
                except Exception:
                    logging.exception('sizing error')
                    return self.json({'error': 'MT5 sizing data is unavailable', 'rows': []})
        if u.path.startswith('/api/research/') or u.path in ('/api/news', '/api/news/assessment', '/api/news/calibration', '/api/news/ai'):
            try:
                if u.path == '/api/research/symbols': return self.json(LAB.symbols())
                if u.path == '/api/research/datasets': return self.json(LAB.datasets())
                if u.path == '/api/research/review': return self.json(LAB.review(parse_qs(u.query).get('id', [''])[0]))
                if u.path == '/api/research/export':
                    key = parse_qs(u.query).get('id', [''])[0]
                    return self.send(LAB.export(key), 'text/csv; charset=utf-8', extra_headers={'Content-Disposition':'attachment; filename="AutoGuard_%s.csv"' % key})
                if u.path == '/api/news/assessment': return self.json(LAB.news_assessment(parse_qs(u.query).get('symbol', [''])[0]))
                if u.path == '/api/news/calibration': return self.json(LAB.news_calibration())
                if u.path == '/api/news': return self.json(LAB.news())
                if u.path == '/api/news/ai': return self.json(LAB.news_ai_audit())
                return self.json({'error':'Unknown endpoint.'}, 404)
            except ValueError as e: return self.json({'error':str(e)}, 400)
            except Exception:
                logging.exception('research read failed')
                return self.json({'error':'Could not read data. Check tracker.log.'}, 500)
        if u.path == '/api/open':                          # "open the dashboard" from another launch: reuse the existing window
            open_dashboard(force=True)
            return self.send(b'{"ok":true}', 'application/json')
        if u.path == '/api/closewin':
            return self.send(json.dumps(dict(ok=close_window())).encode(), 'application/json')
        if u.path == '/api/focus':                         # a duplicate page asks us to raise the original (after it closes itself)
            threading.Timer(0.7, lambda: (lambda r: r[0] and raise_window(r[0]))(find_window())).start()
            return self.send(b'{"ok":true}', 'application/json')
        if u.path == '/api/state':
            S['ui'] = time.time()
            with STATE_LOCK:
                accounts = [account.copy() for account in ACC.values()]
            return self.json(dict(running=S['running'], connected=S['connected'], login=S['login'], account_id=S.get('account_id'), server=S.get('server'), error=S['error'], sync=S['sync'], algo=S['algo'],
                                  live=S['live'], accounts=accounts))
        if u.path.startswith('/api/account/'):
            a = analysis(u.path.rsplit('/', 1)[1], parse_qs(u.query, keep_blank_values=True))
            return self.json(a) if a else self.send_error(404)
        p = os.path.normpath(os.path.join(WEB, 'index.html' if u.path == '/' else u.path.lstrip('/')))
        if not p.startswith(WEB + os.sep) or not os.path.isfile(p): return self.send_error(404)
        ctype = 'image/x-icon' if p.endswith('.ico') else 'text/html; charset=utf-8' if p.endswith('.html') else 'text/css; charset=utf-8' if p.endswith('.css') else 'application/javascript'
        with open(p, 'rb') as f:
            data = f.read()
        self.send(data, ctype)


if __name__ == '__main__':
    load_accounts()
    try:
        srv = ThreadingHTTPServer(('127.0.0.1', CFG['port']), H)
    except OSError:                                        # a tracker is already running
        try:
            request_dashboard()
        except urllib.error.HTTPError as exc:
            exc.close()
        except Exception:
            logging.warning('Dashboard port is occupied; existing processes were preserved')
        sys.exit(0)
    if '--open' in sys.argv: threading.Timer(1.0, open_dashboard, [True]).start()
    threading.Thread(target=poll_loop, daemon=True).start()
    threading.Thread(target=LAB.news_store.loop, daemon=True).start()
    threading.Thread(target=SR_SCANNER.loop, daemon=True).start()
    if CFG['sheets_url'] and CFG['sheets_token']:
        threading.Thread(target=sheets_sync.loop, args=(CFG, S, ACC, DIRTY, STATE_LOCK, analysis, DATA), daemon=True).start()
    logging.info('AutoGuard Tracker up at %s', URL)
    try:srv.serve_forever()
    finally:
        REPLAY.close()
        srv.server_close()
