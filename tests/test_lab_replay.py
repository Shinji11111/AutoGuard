import copy
import json
import math
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from test_execution import bars, options, FixedContext
import execution
import research
from lab_signals import Indicator, Proposals
from lab_replay import Manager, NativeBridge


class SignalTests(unittest.TestCase):
    def data(self):
        data=bars(600)
        for i,b in enumerate(data):
            price=100+3*math.sin(i/7)+math.cos(i/31)
            b.update(open=price,close=price,low=price-.3,high=price+.3,tick_volume=i%11,real_volume=i%7)
        return data

    def test_all_indicators_and_combinations_match_batch(self):
        data=self.data()
        configs=research.candidates()+[dict(indicator='vwap',volume_source='real_volume')]
        configs+=[dict(indicators=[configs[0],dict(indicator='rsi'),dict(indicator='donchian')],combine=m) for m in ('all','majority')]
        for p in configs:
            with self.subTest(p=p):
                indicator=Indicator(p)
                self.assertEqual([indicator.append(b) for b in data],research.signals(data,p)[0])

    def test_prefix_and_unseen_suffix_cannot_repaint_signal(self):
        data=self.data()
        for p in research.candidates():
            with self.subTest(p=p):
                prefix=Indicator(p);expected=[prefix.append(b) for b in data[:180]]
                self.assertEqual(expected,research.signals(data[:180],p)[0])
                altered=copy.deepcopy(data)
                for b in altered[180:]:b.update(open=1000,high=1001,low=999,close=1000)
                self.assertEqual(research.signals(altered,p)[0][:180],expected)

    def test_higher_timeframe_waits_for_close_and_missing_execution_quotes_drop_old_signals(self):
        data=self.data();higher=[dict(data[i],time=data[0]['time']+i*60) for i in range(0,600,5)]
        settings=dict(indicator='ema',fast=2,slow=3)
        sequence=Proposals(data,higher,300,settings)
        from bisect import bisect_left
        mapped=[0]*len(data)
        for b,sig in zip(higher,research.signals(higher,settings)[0]):
            j=bisect_left([b['time'] for b in data],b['time']+300)-1
            if 0<=j<len(data)-1:mapped[j]=sig
        for i in range(599):
            if i%17!=0:self.assertEqual(sequence[i],mapped[i])


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'build-output'/'lab-test-temp');self.addCleanup(self.temp.cleanup)
        self.lab=research.Research(self.temp.name,None,{'connected':False},threading.RLock())
        self.manager=Manager(self.lab)
        self.addCleanup(self.manager.close)

    def start(self,frame='M1'):
        b=bars(110)
        for i,row in enumerate(b):row.update(time=1704067200+i*execution.FRAMES[frame],tick_volume=100,close=100+i*.001)
        meta=dict(id='a'*32,source='csv',symbol='TEST',timeframe=frame,count=len(b),first=b[0]['time'],last=b[-1]['time'],broker=options()['broker'],spread_units='points')
        self.lab.write_history(meta['id'],dict(meta=meta,bars=b))
        p=options();p.update(dataset=meta['id'],native=False,timeframe=frame)
        return self.manager.call('start',p),p

    def test_open_trade_precedes_current_candle_range_and_stream_equals_batch(self):
        data=bars(67);sig=[0]*67;sig[64]=1
        data[65].update(high=110,low=90,close=105)
        p,spec=execution.config(options())
        stream=execution.simulate_steps(data,sig,65,67,10000,p,spec,FixedContext())
        opened=next(stream)
        self.assertEqual(opened['phase'],'open');self.assertTrue(opened['open_position']);self.assertEqual(opened['journal'],[])
        self.assertEqual({opened['bar'][k] for k in ('open','high','low','close')},{100.})
        stop=opened['open_position']['sl'];closed=next(stream)
        self.assertEqual(closed['journal'][0]['exit'],stop)
        self.assertEqual(closed['journal'][0]['reason'],'Stop loss')
        self.assertTrue(opened['open_position']);self.assertEqual(opened['journal'],[]) # immutable snapshots
        while True:
            try:next(stream)
            except StopIteration as done:result=done.value;break
        self.assertEqual(result,execution.simulate(data,sig,65,67,10000,p,spec,FixedContext()))

    def test_future_candle_mutation_cannot_change_current_entry(self):
        p,spec=execution.config(options());data=bars(70);sig=[1]*70
        first=next(execution.simulate_steps(data,sig,65,70,10000,p,spec,FixedContext()))
        changed=copy.deepcopy(data);changed[65].update(high=1000,low=1,close=500)
        for b in changed[66:]:b.update(open=300,high=900,low=2,close=600)
        second=next(execution.simulate_steps(changed,sig,65,70,10000,p,spec,FixedContext()))
        self.assertEqual(first,second)

    def test_manager_retry_stop_stale_and_no_future_payload(self):
        f,_=self.start();self.assertEqual(len(f['bars']),2);self.assertEqual(f['index'],1)
        p=dict(id=f['id'],revision=f['revision']);closed=self.manager.call('step',p)
        self.assertEqual(closed['phase'],'close');self.assertEqual(self.manager.call('step',p),closed)
        with self.assertRaisesRegex(ValueError,'Report'):self.manager.call('report',p)
        with self.assertRaisesRegex(ValueError,'Stop'):self.manager.call('start',options())
        self.manager.call('stop',p)
        with self.assertRaisesRegex(ValueError,'expired'):self.manager.call('step',p)

    def test_native_binding_rejects_other_terminal_and_display_has_no_order_actions(self):
        common=Path(self.temp.name)/'common';folder=common/'AutoGuardSidebar';folder.mkdir(parents=True)
        (folder/'chart-123.ini').write_text('lab_replay=3\nterminal_path=C:/Other\nchart=123\nsession=abc\n')
        with self.assertRaisesRegex(ValueError,'Waiting'):NativeBridge(common,'C:/Selected')
        source=(Path(__file__).resolve().parents[1]/'src'/'ea'/'LabReplay.mqh').read_text()
        self.assertNotRegex(source,r'OrderSend|PositionModify|PositionClose|AccountInfo|CTrade')
        self.assertIn('SYMBOL_TRADE_MODE_DISABLED',source)

    def test_no_volume_vwap_fails_instead_of_silently_testing(self):
        f,settings=self.start();self.manager.call('stop',dict(id=f['id']))
        data=self.lab.dataset(settings['dataset'])
        for b in data['bars']:b['tick_volume']=0
        self.lab.write_history(settings['dataset'],data)
        settings['indicator']='vwap'
        with self.assertRaisesRegex(ValueError,'volume source'):self.manager.call('start',settings)

    def test_native_ack_required_no_advance_and_session_restart(self):
        f,_=self.start();r=self.manager.current
        common=Path(self.temp.name)/'common';folder=common/'AutoGuardSidebar';folder.mkdir(parents=True)
        heartbeat=folder/'chart-123.ini';heartbeat.write_text('lab_replay=3\nterminal_path=C:/MT5\nchart=123\nsession=abc\n')
        bridge=NativeBridge(common,'C:/MT5');r.bridge=bridge
        import os
        real_replace=os.replace;attempts=[]
        def contend(source,target):
            attempts.append(1)
            if len(attempts)<3:raise PermissionError('MT5 short read holds delete sharing')
            return real_replace(source,target)
        with patch('lab_replay.os.replace',side_effect=contend),patch('lab_replay.time.sleep'):
            bridge.publish(f,r.settings)
        self.assertEqual(len(attempts),3)
        before=r.revision
        response=self.manager.call('step',dict(id=r.id,revision=before))
        self.assertEqual(response['revision'],before);self.assertFalse(response['native_ready'])
        bridge.path.with_suffix('.ack').write_text(f'{r.id}\t{before}\tOK\n')
        response=self.manager.call('step',dict(id=r.id,revision=before));self.assertEqual(response['revision'],before+1)
        self.assertFalse(r.pending_step,'Successful retried step must consume the queued step')
        heartbeat.write_text('lab_replay=3\nterminal_path=C:/MT5\nchart=123\nsession=new\n')
        with self.assertRaisesRegex(ValueError,'restarted'):self.manager.call('step',dict(id=r.id,revision=r.revision))
        payload=bridge.path.read_text();self.assertNotIn(str(r.bars[-1]['time']),payload)

    def test_tracker_clock_advances_without_requests_and_pause_step_stop_are_serialized(self):
        import time
        f,_=self.start()
        self.manager.call('speed',dict(id=f['id'],interval_ms=150))
        advanced = threading.Event()
        advance = self.manager.advance
        def observe(replay):
            advance(replay)
            if replay.snapshot['index'] > f['index']:
                advanced.set()
        # Wait for background work, without a status request that could drive replay.
        with patch.object(self.manager, 'advance', side_effect=observe):
            playing=self.manager.call('play',dict(id=f['id']))
            self.assertTrue(advanced.wait(5), 'Background replay did not advance')
            paused=self.manager.call('pause',dict(id=f['id']))
        self.assertGreater(paused['index'],playing['index']);self.assertFalse(paused['playing'])
        time.sleep(.25)
        self.assertEqual(self.manager.call('status',dict(id=f['id']))['revision'],paused['revision'])
        stepped=self.manager.call('step',dict(id=f['id'],revision=paused['revision']))
        self.assertEqual(stepped['revision'],paused['revision']+1)
        self.assertEqual(self.manager.call('step',dict(id=f['id'],revision=paused['revision'])),stepped)
        self.manager.call('stop',dict(id=f['id']))
        self.assertEqual(self.manager.call('current',{}),dict(active=False))

    def test_native_controls_are_run_scoped_and_consumed_once(self):
        common=Path(self.temp.name)/'common';folder=common/'AutoGuardSidebar';folder.mkdir(parents=True)
        (folder/'chart-123.ini').write_text('lab_replay=3\nterminal_path=C:/MT5\nchart=123\nsession=abc\n')
        bridge=NativeBridge(common,'C:/MT5');control=bridge.path.with_suffix('.control')
        control.write_text('old-run\t1\tplay\t500\n');self.assertIsNone(bridge.command('new-run'))
        control.write_text('new-run\t2\tplay\t500\n');self.assertEqual(bridge.command('new-run'),dict(action='play',interval_ms=500))
        self.assertIsNone(bridge.command('new-run'))
        control.write_text('new-run\t3\tspeed\t150\n');self.assertEqual(bridge.command('new-run'),dict(action='speed',interval_ms=150))
        control.write_text('new-run\t4\tplace_order\t150\n');self.assertIsNone(bridge.command('new-run'))

    def attach_native(self):
        common=Path(self.temp.name)/'native';folder=common/'AutoGuardSidebar';folder.mkdir(parents=True)
        (folder/'chart-123.ini').write_text('lab_replay=3\nterminal_path=C:/MT5\nchart=123\nsession=abc\n')
        bridge=NativeBridge(common,'C:/MT5');self.manager.current.bridge=bridge
        return bridge

    def test_stop_always_disposes_without_processing_or_liquidating_another_phase(self):
        f,_=self.start();r=self.manager.current;bridge=self.attach_native()
        result=self.manager.call('stop',dict(id=f['id'],close_chart=False))
        self.assertTrue(result['stopped']);self.assertEqual(r.result['net'],0)
        self.assertEqual(r.snapshot['index'],f['index']);self.assertEqual(r.snapshot['journal'],f['journal'])
        self.assertEqual(bridge.path.read_text().splitlines()[0].split('\t')[4],'dispose')
        self.assertEqual(self.manager.call('current',{}),dict(active=False))

    def test_tracker_shutdown_disposes_and_transport_failure_still_stops(self):
        f,_=self.start();bridge=self.attach_native();self.manager.close()
        self.assertEqual(bridge.path.read_text().splitlines()[0].split('\t')[4],'dispose')
        self.manager=Manager(self.lab);self.addCleanup(self.manager.close)
        resumed=self.manager.call('current',{});self.assertEqual(resumed['id'],f['id']);self.assertFalse(resumed['playing'])
        self.manager.call('stop',dict(id=f['id']))
        f,_=self.start();r=self.manager.current
        with patch.object(bridge,'publish',side_effect=PermissionError('locked')):
            r.bridge=bridge;result=self.manager.call('stop',dict(id=f['id']))
        self.assertTrue(result['stopped']);self.assertIn('watchdog',result['warning']);self.assertIsNone(self.manager.current)

    def test_completion_publishes_terminal_frame_and_preserves_report(self):
        f,_=self.start();bridge=self.attach_native()
        with patch.object(bridge,'ready',return_value=True),patch('execution.Context.get',return_value=FixedContext().get(1)):
            while not f['complete']:f=self.manager.call('step',dict(id=f['id'],revision=f['revision']))
        self.assertEqual(bridge.path.read_text().splitlines()[0].split('\t')[4],'complete')
        self.assertIn('full',self.manager.call('report',dict(id=f['id'])))

    def test_lease_keeps_paused_replay_alive_without_republishing_candles(self):
        f,_=self.start();bridge=self.attach_native();bridge.publish(f,self.manager.current.settings)
        lease=bridge.path.with_suffix('.lease');before=lease.read_text();frame=bridge.path.read_bytes()
        bridge.last_lease=0;bridge.keepalive(f['id'])
        self.assertNotEqual(before,lease.read_text());self.assertEqual(frame,bridge.path.read_bytes())
        self.assertTrue(lease.read_text().startswith(f['id']+'\tabc\t'))
        with patch('lab_replay.os.replace') as replace:
            for _ in range(20):bridge.publish(f,self.manager.current.settings)
            replace.assert_not_called() # Polling an unacknowledged revision does no frame rewrites.

    def test_native_fast_stop_and_tombstone_precede_candle_rendering(self):
        source=(Path(__file__).resolve().parents[1]/'src'/'ea'/'LabReplay.mqh').read_text()
        stop=source.split('if(i==5)',1)[1].split('return;',1)[0]
        self.assertIn('labClosedRun=labRun',stop);self.assertIn('CloseLabReplay()',stop)
        self.assertLess(source.index('run==labClosedRun'),source.index('MqlRates rates[]'))
        self.assertIn('CheckLabLease();',source)
        self.assertIn('selected && labReturnChart!=0',source)

    def test_fatal_engine_stop_closes_native_view_and_keeps_error_visible(self):
        import time
        f,_=self.start();r=self.manager.current;bridge=self.attach_native()
        with patch.object(bridge,'ready',return_value=True),patch.object(r,'advance',side_effect=ValueError('Simulation aborted')):
            self.manager.call('play',dict(id=f['id']))
            deadline=time.monotonic()+2
            while not r.snapshot.get('stopped') and time.monotonic()<deadline:time.sleep(.02)
        status=self.manager.call('status',dict(id=f['id']))
        self.assertTrue(status['stopped']);self.assertFalse(status['complete']);self.assertFalse(status['playing'])
        self.assertEqual(status['playback_error'],'Simulation aborted')
        self.assertEqual(bridge.path.read_text().splitlines()[0].split('\t')[4],'stopped')
        with self.assertRaisesRegex(ValueError,'Report'):self.manager.call('report',dict(id=f['id']))

    def test_complete_matches_same_settings_batch_for_all_timeframes(self):
        for frame in ('M1','M5','M15','H1','H4','D1','W1'):
            with self.subTest(frame=frame),patch('execution.Context.get',return_value=FixedContext().get(1)):
                f,settings=self.start(frame)
                while not f['complete']:f=self.manager.call('step',dict(id=f['id'],revision=f['revision']))
                report=self.manager.call('report',dict(id=f['id']))
                d,signal,opts,_,_=self.lab.prepare_dataset(dict(settings,capital=report['account']['balance'],balance_source='simulation'));p,spec=execution.config(opts)
                sig=research.signals(d['bars'],opts)[0]
                expected=execution.simulate(d['bars'],sig,1,len(d['bars']),opts['capital'],p,spec,execution.Context(d['bars'],p,spec))
                self.assertEqual(report['full'],expected)
                self.assertIsNone(f['open_position']);self.assertEqual(f['journal'],expected['journal'][-200:])
                self.assertNotIn('_signal_bars',report['settings'])
                self.manager.call('stop',dict(id=f['id']))

    def test_context_ignores_future_at_entry_including_incomplete_higher_frames(self):
        data=SignalTests().data();opts=options();opts['execution'].update(zone_seconds=300,trend_seconds=300,trend_period=3)
        p,spec=execution.config(opts);before=execution.Context(data,p,spec).get(425)
        for b in data[425:]:b.update(open=900,high=999,low=1,close=950)
        self.assertEqual(before,execution.Context(data,p,spec).get(425))


if __name__=='__main__':unittest.main()
