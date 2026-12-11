"""Opt-in authenticated loopback bridge for the JobSpy browser extension."""
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import re
import secrets
import threading

from jobspy_planning import checked_text, checked_date
from jobspy_services import canonical_url

DEFAULT_PORT = 52731
MAX_BODY = 512 * 1024


def validate_capture(payload):
    if not isinstance(payload, dict):
        raise ValueError('Expected a job object.')
    fields = {name: checked_text(payload.get(name, ''), label, limit, required) for name, label, limit, required in (
        ('title', 'Job title', 500, True), ('company', 'Company', 500, True), ('location', 'Location', 1000, False),
        ('url', 'Posting URL', 4000, True), ('description', 'Description', 100000, False), ('job_type', 'Job type', 100, False),
        ('deadline', 'Deadline', 10, False))}
    if not canonical_url(fields['url']):
        raise ValueError('Use a complete http:// or https:// posting URL.')
    fields['deadline'] = checked_date(fields['deadline'])
    return fields


def connection_token(store):
    token = store.get('capture_token', '')
    if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', token):
        token = secrets.token_urlsafe(32)
        store.set('capture_token', token)
    return token


class CaptureServer:
    def __init__(self, store, port=DEFAULT_PORT, token=None):
        self.store, self.token = store, token or connection_token(store)
        self.changed = threading.Event()
        self.last_key = None
        self.closed = False
        self.mutation_lock = threading.Lock()
        bridge = self
        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                super().setup()
                self.connection.settimeout(4)

            def log_message(self, *_):
                pass  # Never log the pairing key or page contents.

            def origin(self):
                return self.headers.get('Origin', '')

            def permitted_origin(self):
                return not self.origin() or bool(re.fullmatch(r'chrome-extension://[a-p]{32}', self.origin()))

            def reply(self, status, payload):
                data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
                self.send_response(status)
                if self.origin() and self.permitted_origin():
                    self.send_header('Access-Control-Allow-Origin', self.origin())
                    self.send_header('Vary', 'Origin')
                self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
                self.send_header('Access-Control-Allow-Headers', 'Authorization, Content-Type')
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(data)

            def gate(self, auth=True):
                if self.headers.get('Host') != f'127.0.0.1:{bridge.port}' or not self.permitted_origin():
                    self.reply(403, {'error': 'Connection not allowed.'})
                    return False
                supplied = self.headers.get('Authorization', '')
                if auth and not hmac.compare_digest(supplied.encode('utf-8'), ('Bearer ' + bridge.token).encode('utf-8')):
                    self.reply(401, {'error': 'Check the connection key in Studio.'})
                    return False
                return True

            def do_OPTIONS(self):
                if self.gate(False):
                    self.reply(200, {'ok': True})

            def do_GET(self):
                if not self.gate():
                    return
                if self.path != '/status':
                    self.reply(404, {'error': 'Unknown endpoint.'})
                    return
                self.reply(200, {'ok': True, 'language': bridge.store.get('language', 'en'), 'version': '1.3.1'})

            def do_POST(self):
                if not self.gate():
                    return
                if self.path != '/capture':
                    self.reply(404, {'error': 'Unknown endpoint.'})
                    return
                try:
                    if self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json' or self.headers.get('Transfer-Encoding'):
                        self.reply(415, {'error': 'Send a JSON job object.'})
                        return
                    try:
                        size = int(self.headers.get('Content-Length', '0'))
                    except ValueError:
                        size = 0
                    if not 0 < size <= MAX_BODY:
                        self.reply(413, {'error': 'Job capture is too large or empty.'})
                        return
                    fields = validate_capture(json.loads(self.rfile.read(size).decode('utf-8')))
                    with bridge.mutation_lock:
                        if bridge.closed:
                            self.reply(503, {'error': 'Browser capture is disabled.'})
                            return
                        key = bridge.store.add_manual_job(**fields)
                        with bridge.store.connect() as db:
                            row = db.execute('SELECT data FROM jobs WHERE key=?', (key,)).fetchone()
                            data = json.loads(row['data'])
                            data.update(captured_at=datetime.now(timezone.utc).isoformat(), capture_description=fields['description'])
                            db.execute('UPDATE jobs SET data=? WHERE key=?', (json.dumps(data, ensure_ascii=False), key))
                        bridge.last_key = key
                        bridge.changed.set()
                    self.reply(200, {'ok': True, 'key': key, 'language': bridge.store.get('language', 'en')})
                except (ValueError, UnicodeError) as exc:
                    self.reply(400, {'error': str(exc)})
                except OSError:
                    # Disconnected clients must not terminate the server.
                    return
                except Exception:
                    self.reply(500, {'error': 'Studio could not save this posting. Try again.'})

        self.server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
        self.server.daemon_threads = True
        self.server.block_on_close = False
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=.1), daemon=True)
        self.thread.start()

    def close(self):
        with self.mutation_lock:
            self.closed = True
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=1)
