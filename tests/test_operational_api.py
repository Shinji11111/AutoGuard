import io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/tracker'))
import tracker


class OperationalApiTests(unittest.TestCase):
    def request(self,path,payload=None,origin=None):
        handler=tracker.H.__new__(tracker.H)
        handler.path=path
        handler.headers={'Host':'127.0.0.1:'+str(tracker.CFG['port']),'X-AutoGuard':'1'}
        if origin:handler.headers['Origin']=origin
        result=[]
        handler.json=lambda data,status=200:result.append((status,data))
        handler.send_error=lambda status:result.append((status,{}))
        if payload is None:handler.do_GET()
        else:
            body=json.dumps(payload).encode()
            handler.headers['Content-Length']=str(len(body));handler.rfile=io.BytesIO(body)
            handler.do_POST()
        return result[0]

    def test_rule_replay_structure_routes_and_origin_guard(self):
        status,spec=self.request('/api/live-rules')
        self.assertEqual(status,200);self.assertEqual(spec['protocol_version'],'3')
        fixtures=Path(__file__).with_name('fixtures')
        for route,name in [('live-replay','live-rule-events'),('structure-outcomes','structure-outcomes')]:
            payload=json.loads((fixtures/(name+'.json')).read_text())
            status,result=self.request('/api/'+route,payload)
            self.assertEqual(status,200,result)
        self.assertEqual(self.request('/api/live-replay',{'events':[]},'https://untrusted.example')[0],403)

    def test_privacy_save_preserves_configuration_and_preview_hides_token(self):
        with (tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'build-output') as directory,patch.object(tracker,'HERE',directory),patch.object(tracker,'CFG',dict(port=8765,sheets_token='private-key')),
             patch.object(tracker,'ACC',{'123':{}}),patch.object(tracker,'DIRTY',set())):
            path=Path(directory)/'config.json';path.write_text(json.dumps({'terminal_path':'preserved','sheets_token':'private-key'}))
            prefs=dict(sheets_redact_fields=['comment'],sheets_export_fields={'trades':['net']},sheets_pseudonymize_account=True)
            self.assertEqual(self.request('/api/sheets-privacy',prefs)[0],200)
            saved=json.loads(path.read_text());self.assertEqual(saved['terminal_path'],'preserved')
            self.assertEqual(saved['sheets_token'],'private-key');self.assertEqual(tracker.DIRTY,{'123'})
            report=dict(meta=dict(login=123,server='Demo'),trades=[dict(net=2,comment='private')])
            with patch.object(tracker,'analysis',return_value=report):status,result=self.request('/api/sheets-preview',dict(account_id='012345678901234567890123'))
            self.assertEqual(status,200);self.assertNotIn('token',result)
            self.assertTrue(result['acct']['login'].startswith('AG-'));self.assertEqual(result['trades'],[{'net':2}])
            self.assertEqual(self.request('/api/sheets-privacy',dict(sheets_url='https://example.com'))[0],400)


if __name__=='__main__':unittest.main()
