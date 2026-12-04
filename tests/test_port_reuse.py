import http.client
import io
import json
import sys
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import news_transport
import sheets_sync
import tracker
import tradingview_calendar


class PortReuseTests(unittest.TestCase):
    def test_tracker_http11_keepalive_and_unread_body_close(self):
        server = tracker.ThreadingHTTPServer(('127.0.0.1', 0), tracker.H)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.dict(tracker.CFG, {'port': port}):
                conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
                try:
                    conn.request('GET', '/api/live-rules', headers={'Host': '127.0.0.1:%d' % port})
                    r1 = conn.getresponse()
                    b1 = json.loads(r1.read())
                    self.assertEqual(r1.status, 200)
                    self.assertEqual(b1['protocol_version'], '3')
                    fd1 = conn.sock.fileno()

                    conn.request('GET', '/api/sheets-privacy', headers={'Host': '127.0.0.1:%d' % port})
                    r2 = conn.getresponse()
                    r2.read()
                    self.assertEqual(r2.status, 200)
                    self.assertEqual(conn.sock.fileno(), fd1)

                    # Rejected POST with unread body must close the connection cleanly.
                    conn.request(
                        'POST',
                        '/api/live-replay',
                        body=b'{}',
                        headers={
                            'Host': '127.0.0.1:%d' % port,
                            'Origin': 'https://untrusted.example',
                            'X-AutoGuard': '1',
                            'Content-Length': '2',
                        },
                    )
                    r3 = conn.getresponse()
                    r3.read()
                    self.assertEqual(r3.status, 403)
                    self.assertEqual(r3.headers.get('Connection', '').lower(), 'close')
                finally:
                    conn.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_http_errors_close_underlying_response(self):
        class TrackedStream(io.BytesIO):
            def close(self):
                self.closed_flag = True
                super().close()

        err1 = urllib.error.HTTPError('https://example.com', 503, 'Busy', {}, TrackedStream(b'busy'))
        with patch('news_transport.urllib.request.urlopen', side_effect=err1):
            with self.assertRaises(urllib.error.HTTPError):
                news_transport.read('https://example.com')
        self.assertTrue(getattr(err1.fp, 'closed_flag', False))

        err2 = urllib.error.HTTPError('https://economic-calendar.tradingview.com/events', 429, 'Limit', {}, TrackedStream(b'limit'))
        with patch('news_transport.urllib.request.urlopen', side_effect=err2):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                tradingview_calendar.fetch(1791201600)
        self.assertEqual(ctx.exception.code, 429)
        self.assertTrue(getattr(err2.fp, 'closed_flag', False))

        err3 = urllib.error.HTTPError('https://script.google.com/macros/s/test/exec', 500, 'Err', {}, TrackedStream(b'err'))
        with patch('sheets_sync.urllib.request.urlopen', side_effect=err3):
            with self.assertRaises(urllib.error.HTTPError):
                sheets_sync.post('https://script.google.com/macros/s/test/exec', {'ok': True})
        self.assertTrue(getattr(err3.fp, 'closed_flag', False))


if __name__ == '__main__':
    unittest.main()
