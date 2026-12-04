"""Isolated offline test server: no MT5, launcher, accounts or news workers."""
import sys, json, threading, tempfile
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'/'tracker'))
import research
import lab_replay
folder=tempfile.TemporaryDirectory(dir=ROOT/'build-output'/'lab-test-temp')
lab=research.Research(folder.name,None,{'connected':False},threading.RLock())
replay=lab_replay.Manager(lab)
if '--strategy-fixture' in sys.argv:
    from test_strategy_maker import AI, fixture
    from strategy_maker.service import StrategyMaker
    from strategy_maker.ai.interpret import parse
    from test_strategy_rules import rules
    maker = StrategyMaker(fixture())
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(ROOT/'src'/'tracker'/'dashboard'),**kwargs)
    def log_message(self,*args):pass
    def reply(self,p,status=200):
        body=json.dumps(p).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_GET(self):
        path=urlparse(self.path)
        if path.path=='/api/research/datasets':return self.reply(lab.datasets())
        if path.path=='/api/research/review':return self.reply(lab.review(parse_qs(path.query)['id'][0]))
        if path.path=='/api/state':return self.reply(dict(accounts=[],connected=False,live=None,running=False,login=None,error='',sync=''))
        if path.path=='/api/research/symbols':
            instruments=[dict(symbol=n,description=d,category=c,path=c) for n,d,c in [('EURUSD.a','Euro / US Dollar','Forex'),('XAUUSD.a','Gold spot','Commodities'),('US500.cash','S&P 500 index','Indices'),('AAPL','Apple shares','Stocks'),('BTCUSD','Bitcoin CFD','Other'),('ESZ6','Index future','Futures')]]
            return self.reply(dict(symbols=[x['symbol'] for x in instruments],instruments=instruments,broker='ISOLATED TEST FIXTURE'))
        if path.path.startswith('/api/'):return self.reply(dict(error='Not available in isolated research fixture'),404)
        super().do_GET()
    def do_POST(self):
        try:
            p=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if '--strategy-fixture' in sys.argv and self.path.startswith('/api/research/strategy/'):
                action = self.path.rsplit('/',1)[-1]
                if action=='interpret':
                    result = dict(parse(json.dumps(dict(AI,rules=rules()))),mode=p['mode'],model='isolated fixture')
                    with maker.lock: maker.jobs[p['id']]['ai']=result
                    return self.reply(result)
                return self.reply(maker.call(action,p))
            if self.path=='/fixture/saved-broker-data':
                # Offline saved MT5 histories from two different accounts; no M1 cache.
                demo=lab.load(dict(source='sample'));data=lab.dataset(demo['id'])
                for key,symbol,login in [('a','OFFLINE-GOLD',111),('b','OFFLINE-EURO',222)]:
                    bars=[dict(b,time=1704067200+i*3600) for i,b in enumerate(data['bars'][:160])]
                    meta=dict(data['meta'],id=key*32,source='mt5',timeframe='H1',symbol=symbol,
                              login=login,server='Former-'+str(login),count=len(bars),first=bars[0]['time'],
                              last=bars[-1]['time'],coverage_days=160/24,warning='Synthetic saved-account fixture')
                    lab.write_history(meta['id'],dict(meta=meta,bars=bars))
                return self.reply(dict(ok=True))
            if self.path=='/api/research/load':return self.reply(lab.load(p))
            if self.path=='/api/research/run':return self.reply(lab.run_dataset(p))
            if self.path.startswith('/api/research/replay/'):return self.reply(replay.call(self.path.rsplit('/',1)[-1],p))
            self.reply(dict(error='No live commands in fixture'),404)
        except Exception as e:self.reply(dict(error=str(e)),400)
server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
print(server.server_address[1],flush=True)
server.serve_forever()
