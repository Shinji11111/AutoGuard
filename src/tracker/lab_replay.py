"""Serialized candle replay clock independent of browser visibility. No broker orders."""
import json
import os
import threading
import time
import uuid
from pathlib import Path
import execution
from lab_signals import Proposals
from paper_wallet import Wallet

LIMITATIONS = [
    'OHLC candle replay, not real-tick Strategy Tester results. Intrabar price order is unknown.',
    'At open only the opening quote is revealed. At close the completed range is revealed; no artificial tick path is drawn.',
    'Gaps fill at liquidation-side open. Existing SL wins when SL and TP are both touched. Management becomes effective next candle.',
    'Research ATR/structure entries and exit settings differ from live manual entries and live 25%/50% protection.',
    'Saved spread and contract values, assumed slippage and commission are used. Swap, variable intrabar spreads and historical currency conversion are not reproduced.',
    'One fixed configuration is chosen before replay. No future parameter search or out-of-sample claim.'
]


class NativeBridge:
    def __init__(self,common,terminal):
        self.common=Path(common);self.terminal=os.path.normcase(os.path.normpath(terminal))
        choices=[]
        for path in (self.common/'AutoGuardSidebar').glob('chart-*.ini'):
            try:
                if time.time()-path.stat().st_mtime>15:continue
                fields=dict(line.split('=',1) for line in path.read_text(encoding='utf-8-sig').splitlines() if '=' in line)
                if fields.get('lab_replay')!='3' or os.path.normcase(os.path.normpath(fields.get('terminal_path','')))!=self.terminal:continue
                if not fields.get('chart','').isdigit() or not fields.get('session'):continue
                choices.append((path.stat().st_mtime,fields,path))
            except (OSError,ValueError):continue
        if not choices:raise ValueError('Waiting for the updated AutoGuard EA in the selected MT5 session. Open MT5 and keep an AutoGuard chart attached.')
        _,self.fields,self.heartbeat=max(choices,key=lambda x:x[0])
        self.folder=self.common/'AutoGuardLab';self.folder.mkdir(exist_ok=True)
        self.path=self.folder/('chart-'+self.fields['chart']+'.frame')
        self.last_command=''
        self.last_lease=0
        self.last_frame=None

    def keepalive(self,run):
        now=time.monotonic()
        if now-self.last_lease<1:return
        path=self.path.with_suffix('.lease');temp=self.path.with_suffix('.lease.tmp')
        temp.write_text(f'{run}\t{self.fields["session"]}\t{time.monotonic_ns()}\n',encoding='utf-8')
        try:os.replace(temp,path)
        except PermissionError:return # Retry next worker tick; retain the complete lease.
        self.last_lease=now

    def command(self,run):
        path=self.path.with_suffix('.control')
        try:
            if time.time()-path.stat().st_mtime>15:return None
            fields=path.read_text(encoding='utf-8-sig').strip().split('\t')
            if len(fields)!=4 or fields[0]!=run or fields[1]==self.last_command:return None
            self.last_command=fields[1]
            if fields[2] not in ('play','pause','step','stop','speed'):return None
            return dict(action=fields[2],interval_ms=int(fields[3]))
        except (OSError,ValueError):return None

    def ready(self,run,revision):
        try:
            if time.time()-self.heartbeat.stat().st_mtime>15:return False
            fields=dict(line.split('=',1) for line in self.heartbeat.read_text(encoding='utf-8-sig').splitlines() if '=' in line)
            if fields.get('session')!=self.fields['session']:raise ValueError('MT5 EA restarted. Stop this replay and start a new one.')
            parts=self.path.with_suffix('.ack').read_text(encoding='utf-8-sig').strip().split('\t')
            if parts[:2]!=[run,str(revision)]:return False
            if len(parts)<3 or parts[2]!='OK':raise ValueError('MT5 replay chart: '+(parts[2] if len(parts)>2 else 'invalid acknowledgement'))
            return True
        except OSError:return False

    def publish(self,snapshot,settings):
        # Only observed bars and observed trades cross into MT5. No dataset path
        # or source file is passed to the EA, and no execution command is emitted.
        self.keepalive(snapshot['id'])
        key=(snapshot['id'],snapshot['revision'])
        if self.last_frame==key:return
        meta=snapshot['dataset'];spec=settings['broker'];bars=snapshot['bars']
        lines=['\t'.join(map(str,[snapshot['id'],snapshot['revision'],self.fields['session'],
                                 int(time.time())+120,snapshot['phase'],execution.FRAMES[snapshot['execution_timeframe']],
                                 spec['point'],spec['tick_size'],len(bars)]))]
        for b in bars:lines.append('\t'.join(str(b[k]) for k in ('time','open','high','low','close')))
        trades=snapshot.get('journal',[])+([snapshot['open_position']] if snapshot.get('open_position') else [])
        now=bars[-1]['time']+(execution.FRAMES[snapshot['execution_timeframe']] if snapshot['phase']!='open' else 0)
        segments=[]
        for t in trades:
            end=t.get('exit_time',now)
            if end<bars[0]['time']:continue
            history=t.get('stop_history',[dict(time=t['entry_time'],sl=t['sl'])])
            for j,h in enumerate(history):
                right=min(end,history[j+1]['time'] if j+1<len(history) else end)
                if h['time']<=now and right>=max(h['time'],bars[0]['time']):segments.append((max(h['time'],bars[0]['time']),right,h['sl'],'SL'))
            segments.extend([(t['entry_time'],end,t['entry'],'BUY' if t['sign']==1 else 'SELL'),
                             (t['entry_time'],end,t['tp'],'TP')])
            if 'exit' in t:segments.append((end,end,t['exit'],'EXIT'))
        lines.append(str(len(segments)))
        lines.extend('\t'.join(map(str,x)) for x in segments)
        title=f"{meta['symbol']} {meta['timeframe']} | {snapshot['phase']} | {snapshot['trades']} closed | OHLC estimates / SIMULATED"
        lines.append(title.replace('\n',' ').replace('\r',' ').replace('\t',' '))
        pos=snapshot.get('open_position')
        lines.append('\t'.join(str(pos[k]) for k in ('entry','sl','tp')) if pos else '0\t0\t0')
        state='stopped' if snapshot['phase'] in ('stopped','dispose') else 'complete' if snapshot.get('complete') else 'playing' if snapshot.get('playing') else 'paused'
        lines.append('\t'.join(map(str,[state,snapshot.get('interval_ms',500),snapshot['index']+1,snapshot['total'],snapshot.get('playback_error','').replace('\n',' ').replace('\t',' ')])))
        temp=self.path.with_suffix('.tmp');temp.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        # MT5 FileOpen does not grant Windows delete-sharing. Its short read
        # can overlap an atomic replacement; retain the previous complete frame
        # and retry, never fall back to truncating a frame the EA may be reading.
        for attempt in range(50):
            try:os.replace(temp,self.path);self.last_frame=key;break
            except PermissionError:
                if attempt==49:raise
                time.sleep(.01)


class Replay:
    def __init__(self,lab,request,bridge=None,prepared=None):
        if request.get('automatic'):raise ValueError('Choose a fixed strategy before live replay; automatic search belongs to batch validation.')
        if request.get('execution_model','autoguard')!='autoguard':raise ValueError('Live replay requires the Lab OHLC execution model')
        if prepared:
            self.data,self.signal_data,self.settings,self.account,self.basis=(prepared[k] for k in ('data','signal_data','settings','account','basis'))
        else:
            self.data,self.signal_data,self.settings,self.account,self.basis=lab.prepare_dataset(request)
        self.bars=self.data['bars'];self.id=uuid.uuid4().hex;self.revision=0;self.bridge=bridge
        self.p,self.spec=execution.config(self.settings)
        configs=self.settings.get('indicators') or [self.settings]
        for cfg in configs:
            if cfg.get('indicator')=='vwap' and not any(b.get(cfg.get('volume_source','tick_volume'),0)>0 for b in self.signal_data['bars']):
                raise ValueError('VWAP selected volume source is unavailable')
        execution.validate_candles(self.bars,self.settings['timeframe'])
        execution.validate_candles(self.signal_data['bars'],self.settings['signal_timeframe'],'signal')
        self.settings['broker']=self.spec
        # Synthetic samples have fictional contract values, denominated here in
        # fictional USD. Never relabel an actual broker/CSV currency this way.
        if self.signal_data['meta']['source']=='sample' and self.spec['currency']=='DEMO':self.spec['currency']='USD'
        if self.spec['currency']!='USD':raise ValueError('The simulated wallet is USD. Supply contract tick values, margin and costs in USD; currency conversion is never assumed.')
        self.account=dict(balance=self.settings['capital'],currency='USD',simulated=True)
        self.basis='Tracker simulated USD wallet; balance at entry, independent of broker funds'
        proposals=Proposals(self.bars,self.signal_data['bars'],execution.FRAMES[self.settings['signal_timeframe']],self.settings)
        self.stream=execution.simulate_steps(self.bars,proposals,1,len(self.bars),self.settings['capital'],self.p,self.spec,
                                            execution.Context(self.bars,self.p,self.spec),self.settings.get('calendar_archive'))
        self.last=time.monotonic();self.finished=False;self.result=None;self.snapshot=None
        self.playing=request.get('autoplay',False)
        if not isinstance(self.playing,bool):raise ValueError('Autoplay must be true or false')
        self.interval_ms=execution.bounded(request.get('interval_ms',500),150,5000,'phase interval',True)
        self.next_due=self.last+self.interval_ms/1000;self.waiting_since=None;self.playback_error='';self.pending_step=False
        self.advance()

    def sync(self):
        self.snapshot.update(playing=self.playing,interval_ms=self.interval_ms,playback_error=self.playback_error)

    def publish_state(self):
        self.revision+=1;self.snapshot['revision']=self.revision;self.sync()
        if self.bridge:self.bridge.publish(self.snapshot,self.settings)

    def advance(self,publish=True):
        if self.finished:return
        try:
            frame=next(self.stream)
            observed=self.bars[max(0,frame['index']-239):frame['index']]+[frame['bar']]
        except StopIteration as done:
            self.finished=True;self.playing=False;self.result=done.value
            frame=dict(self.snapshot,phase='complete',open_position=None,journal=self.result['journal'][-200:],
                       cash=self.settings['capital']+self.result['net'],equity=self.settings['capital']+self.result['net'],trades=self.result['trades'])
            observed=self.snapshot['bars']
        self.revision+=1
        self.snapshot=dict(frame,id=self.id,revision=self.revision,bars=observed,dataset=self.signal_data['meta'],
                           total=len(self.bars),execution_timeframe=self.data['meta']['timeframe'],
                           account=self.account,balance_basis=self.basis,
                           warnings=LIMITATIONS,complete=self.finished,native=self.bridge is not None)
        if self.signal_data['meta']['source']=='sample':self.snapshot['warnings']=['Artificial demo data; not broker history.']+LIMITATIONS
        self.sync()
        if self.bridge and publish:self.bridge.publish(self.snapshot,self.settings)

    def response(self):
        from copy import deepcopy
        self.sync();out=deepcopy(self.snapshot)
        try:
            out['native_ready']=self.bridge.ready(self.id,self.revision) if self.bridge else True
            if self.bridge and not out['native_ready']:self.bridge.publish(self.snapshot,self.settings)
        except ValueError as exc:out.update(native_ready=False,native_error=str(exc))
        return out


class Manager:
    def __init__(self,lab,terminal=lambda:'',common=None):
        self.lab=lab;self.terminal=terminal
        self.common=common or str(Path(os.environ.get('APPDATA',''))/'MetaQuotes'/'Terminal'/'Common'/'Files')
        self.lock=threading.Lock();self.current=None
        self.wallet=Wallet(lab.folder)
        self.worker=None;self.shutdown=threading.Event()

    def restore(self):
        if self.current:return
        saved=self.wallet.active()
        if not saved:return
        inputs,checkpoint=saved
        r=Replay(self.lab,dict(inputs['settings'],autoplay=False),prepared=inputs)
        # Replay only already observed phases against the frozen deployment.
        while (r.snapshot['index'],r.snapshot['phase'])!=(checkpoint['index'],checkpoint['phase']):
            if r.finished:raise ValueError('Saved simulated strategy could not be reconstructed; wallet retained')
            r.advance()
        for key in ('cash','equity','open_position','trades'):
            if json.dumps(r.snapshot[key],sort_keys=True)!=json.dumps(checkpoint[key],sort_keys=True):raise ValueError('Simulation engine changed since this checkpoint; saved wallet retained')
        r.id=checkpoint['id'];r.revision=checkpoint['revision']+1
        r.snapshot.update(id=r.id,revision=r.revision,native=False)
        r.playback_error='Recovered paused after tracker restart. Play continues from the saved phase in the tracker.'
        r.sync();self.current=r

    def advance(self,r):
        r.advance(publish=False)
        self.wallet.checkpoint(r)
        if r.bridge:r.bridge.publish(r.snapshot,r.settings)

    def close(self):
        self.shutdown.set()
        if self.worker:self.worker.join(timeout=5)
        with self.lock:
            if self.current:
                r=self.current;r.playing=False;r.sync()
                if r.snapshot['phase'] in ('open','close','complete'):self.wallet.checkpoint(r)
                if r.bridge:
                    frame=dict(r.snapshot,phase='dispose',revision=r.revision+1)
                    try:r.bridge.publish(frame,r.settings)
                    except OSError:pass
                r.stream.close();self.current=None

    def ensure_worker(self):
        if self.worker is None or not self.worker.is_alive():
            self.worker=threading.Thread(target=self.loop,name='AutoGuardLabReplay',daemon=True);self.worker.start()

    def change(self,r,action,p):
        r.last=time.monotonic();r.playback_error='';r.waiting_since=None
        if action=='speed':r.interval_ms=execution.bounded(p.get('interval_ms'),150,5000,'phase interval',True)
        elif action=='play':
            if r.finished:raise ValueError('Replay is complete. Start a new test.')
            r.playing=True
        elif action=='pause':r.playing=False;r.pending_step=False
        elif action=='step':r.playing=False;r.pending_step=True
        r.next_due=time.monotonic()+r.interval_ms/1000
        r.publish_state()

    def stop(self,r,p):
        warning=None;r.playing=False;r.pending_step=False
        self.wallet.settle(r)
        r.snapshot['phase']='dispose'
        try:r.publish_state()
        except OSError:warning='Replay stopped; MT5 will return to live charts when its replay watchdog expires.'
        r.stream.close();self.current=None
        return dict(stopped=True,warning=warning,wallet=self.wallet.summary(),run_id=r.id)

    def loop(self):
        while not self.shutdown.wait(.05):
            with self.lock:
                r=self.current
                if r is None or (r.finished and (r.playback_error or r.snapshot.get('stopped'))):self.worker=None;return
                try:
                    if r.bridge:r.bridge.keepalive(r.id)
                    command=r.bridge.command(r.id) if r.bridge else None
                    if command:
                        if command['action']=='stop':self.stop(r,{});continue
                        self.change(r,command['action'],command)
                    now=time.monotonic()
                    # Paused deployments retain their money/position until explicit Stop.
                    if not r.finished and (r.pending_step or r.playing and now>=r.next_due):
                        if r.bridge and not r.bridge.ready(r.id,r.revision):
                            if r.waiting_since is None:r.waiting_since=now
                            if now-r.waiting_since>10:raise ValueError('Replay stopped: MT5 did not acknowledge this frame. Check MT5 and start a new replay.')
                            r.bridge.publish(r.snapshot,r.settings)
                            continue
                        r.waiting_since=None;r.pending_step=False;r.last=now;self.advance(r)
                        r.next_due=time.monotonic()+r.interval_ms/1000
                except Exception as exc:
                    r.playing=False;r.pending_step=False;r.playback_error=str(exc);r.finished=True
                    try:self.wallet.settle(r)
                    except Exception as settle_exc:r.playback_error=f'{exc} (wallet settle failed: {settle_exc})'
                    r.snapshot.update(phase='stopped',stopped=True)
                    r.stream.close()
                    try:r.publish_state()
                    except OSError:pass
                    self.worker=None;return

    def call(self,action,p):
        with self.lock:
            if action=='wallet':return self.wallet.summary()
            if action=='wallet-report':return self.wallet.report(str(p.get('id','')))
            self.restore()
            if action=='current':return self.current.response() if self.current else dict(active=False)
            if action=='start':
                if self.current and not self.current.finished:raise ValueError('Stop the active replay before starting another.')
                if self.wallet.summary()['active_run']:raise ValueError('Resume or stop the existing simulated strategy first')
                if not isinstance(p.get('native',True),bool):raise ValueError('Native view must be true or false')
                bridge=NativeBridge(self.common,self.terminal()) if p.get('native',True) else None
                p=dict(p,capital=self.wallet.summary()['balance'],balance_source='simulation')
                execution.bounded(p['capital'],.01,1e12,'Simulated wallet balance')
                r=Replay(self.lab,p) # Commit the wallet before publishing a native chart.
                begun=False
                try:
                    self.wallet.begin(r);begun=True
                    self.current=r;r.bridge=bridge;r.snapshot['native']=bridge is not None
                    if bridge:bridge.publish(r.snapshot,r.settings)
                    if self.current.playing or bridge:self.ensure_worker()
                except Exception:
                    try:
                        if begun:self.wallet.settle(r)
                    finally:
                        r.stream.close()
                        if self.current is r:self.current=None
                    raise
                return self.current.response()
            r=self.current
            if r is None or p.get('id')!=r.id:raise ValueError('Replay expired or was replaced. Start a new replay.')
            r.last=time.monotonic()
            if action=='stop':
                return self.stop(r,p)
            if action in ('play','pause','speed'):
                self.change(r,action,p);self.ensure_worker();return r.response()
            if action=='step':
                revision=p.get('revision')
                if not isinstance(revision,int) or revision<1 or revision>r.revision:raise ValueError('Invalid replay revision')
                # A retried or delayed request cannot advance twice.
                if r.playing:raise ValueError('Pause playback before stepping')
                if revision==r.revision:
                    if not r.bridge or r.bridge.ready(r.id,r.revision):
                        r.pending_step=False;self.advance(r)
                    else:r.pending_step=True;self.ensure_worker()
            elif action=='report':
                if not r.finished or r.result is None or r.snapshot.get('stopped') or r.playback_error:
                    raise ValueError('Report is available only after the replay finishes')
                return dict(dataset=r.signal_data['meta'],execution_dataset=r.data['meta'],settings={k:v for k,v in r.settings.items() if k!='_signal_bars'},
                            account=r.account,balance_basis=r.basis,full=r.result,warnings=LIMITATIONS)
            elif action!='status':raise ValueError('Unknown replay action')
            return r.response()
