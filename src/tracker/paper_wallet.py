"""Local USD paper ledger. Atomic checkpoints; no broker/account API access."""
import copy
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class Wallet:
    def __init__(self, folder):
        self.path = Path(folder) / 'paper-wallet.sqlite3'
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS wallet (id INTEGER PRIMARY KEY CHECK(id=1),
                    initial REAL NOT NULL, balance REAL NOT NULL, active TEXT);
                INSERT OR IGNORE INTO wallet VALUES(1,5000,5000,NULL);
                CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, inputs TEXT NOT NULL,
                    snapshot TEXT NOT NULL, result TEXT, status TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS trades (run TEXT, ordinal INTEGER, payload TEXT NOT NULL,
                    PRIMARY KEY(run,ordinal));
            ''')

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            db.execute('PRAGMA busy_timeout=10000')
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('PRAGMA synchronous=FULL')
            if write:
                db.execute('BEGIN IMMEDIATE')
            try:
                yield db
            except Exception:
                if write and db.in_transaction:
                    db.execute('ROLLBACK')
                raise
            else:
                if write and db.in_transaction:
                    db.execute('COMMIT')
        finally:
            db.close()

    def summary(self):
        with self.connect() as db:
            initial, balance, active = db.execute('SELECT initial,balance,active FROM wallet').fetchone()
            row = db.execute('SELECT snapshot FROM runs WHERE id=?', (active,)).fetchone() if active else None
            f = json.loads(row[0]) if row else {}
            count = db.execute('SELECT count(*) FROM trades').fetchone()[0]
            last = db.execute('SELECT id FROM runs ORDER BY rowid DESC LIMIT 1').fetchone()
        return dict(initial_balance=initial, balance=f.get('cash', balance), equity=f.get('equity', balance),
                    currency='USD', active_run=active, closed_trades=count,
                    floating=f.get('equity', balance)-f.get('cash', balance), simulated=True,
                    last_run=last[0] if last else None)

    def active(self):
        with self.connect() as db:
            row = db.execute('SELECT r.inputs,r.snapshot FROM runs r JOIN wallet w ON r.id=w.active').fetchone()
        return (json.loads(row[0]), json.loads(row[1])) if row else None

    def begin(self, replay):
        # Freeze the exact deployed inputs/candles so refreshes cannot rewrite a
        # running strategy or change its reconstruction after a tracker restart.
        inputs = dict(data=replay.data, signal_data=replay.signal_data,
                      settings=replay.settings, account=replay.account, basis=replay.basis)
        inputs['settings'] = {k:v for k,v in replay.settings.items() if k!='_signal_bars'}
        with self.connect(write=True) as db:
            if db.execute('SELECT active FROM wallet').fetchone()[0]:
                raise ValueError('Resume or stop the existing simulated strategy first')
            db.execute('INSERT INTO runs VALUES(?,?,?,NULL,?)',
                       (replay.id, json.dumps(inputs, allow_nan=False), json.dumps(replay.snapshot, allow_nan=False), 'active'))
            db.execute('UPDATE wallet SET active=?', (replay.id,))
            self._write_checkpoint(db, replay)

    def _write_checkpoint(self, db, replay):
        f = replay.snapshot
        if db.execute('SELECT active FROM wallet').fetchone()[0] != replay.id:
            return  # Completed/old callbacks cannot credit the wallet twice.
        for ordinal, trade in enumerate(f['journal'], f['trades']-len(f['journal'])):
            db.execute('INSERT OR REPLACE INTO trades VALUES(?,?,?)',
                       (replay.id, ordinal, json.dumps(trade, allow_nan=False)))
        settled = replay.result is not None
        db.execute('UPDATE runs SET snapshot=?,result=?,status=? WHERE id=?',
                   (json.dumps(f, allow_nan=False), json.dumps(replay.result, allow_nan=False) if settled else None,
                    'settled' if settled else 'active', replay.id))
        if settled:
            db.execute('UPDATE wallet SET balance=?,active=NULL', (f['cash'],))

    def checkpoint(self, replay):
        with self.connect(write=True) as db:
            self._write_checkpoint(db, replay)

    def settle(self, replay):
        """Stop at the last revealed Bid/Ask, never read the next candle."""
        if replay.result is not None:
            self.checkpoint(replay)
            return
        f = copy.deepcopy(replay.snapshot)
        pos = f.get('open_position')
        if pos:
            spec, p, bar = replay.spec, replay.p, f['bar']
            price = bar['close'] + (bar['spread']*spec['point'] if pos['sign']==-1 else 0)
            price -= pos['sign']*p['slippage_points']*spec['point']
            d = pos['sign']*(price-pos['entry'])
            pos['mae_price'] = max(pos['mae_price'], -d)
            pos['mfe_price'] = max(pos['mfe_price'], d)
            factor = spec['tick_value']/spec['tick_size']
            volume = pos['remaining']
            net = pos['sign']*(price-pos['entry'])*factor*volume-p['commission']*volume/2
            ts = bar['time'] + (p['bar_seconds'] if f['phase']=='close' else 0)
            pos['net'] += net
            pos['exits'].append(dict(time=ts, price=price, volume=volume, net=net, reason='Replay stopped'))
            mae_money = pos['mae_price']*factor*pos['lots']
            mfe_money = pos['mfe_price']*factor*pos['lots']
            pos.update(remaining=0, exit=price, exit_time=ts, close=ts, reason='Replay stopped', exit_reason='Replay stopped',
                       mae_money=mae_money, mfe_money=mfe_money,
                       mae_r=mae_money/pos['risk'], mfe_r=mfe_money/pos['risk'], r=pos['net']/pos['risk'])
            f['cash'] += net
            f['trades'] += 1
            f['journal'] = (f['journal']+[pos])[-200:]
        f.update(equity=f['cash'], open_position=None, playing=False, stopped=True, phase='stopped')
        replay.snapshot = f
        replay.result = dict(net=f['cash']-replay.settings['capital'], trades=f['trades'], stopped=True)
        self.checkpoint(replay)

    def report(self, run):
        with self.connect() as db:
            row = db.execute('SELECT inputs,snapshot,result,status FROM runs WHERE id=?', (run,)).fetchone()
            if not row: raise ValueError('Unknown simulated run')
            inputs, snapshot, result, status = row
            journal = [json.loads(r[0]) for r in db.execute('SELECT payload FROM trades WHERE run=? ORDER BY ordinal', (run,))]
        inputs = json.loads(inputs)
        return dict(id=run, status=status, snapshot=json.loads(snapshot), full=dict(json.loads(result or '{}'), journal=journal),
                    settings=inputs['settings'], account=inputs['account'], balance_basis=inputs['basis'],
                    dataset=inputs['signal_data'].get('meta'),execution_dataset=inputs['data'].get('meta'))
