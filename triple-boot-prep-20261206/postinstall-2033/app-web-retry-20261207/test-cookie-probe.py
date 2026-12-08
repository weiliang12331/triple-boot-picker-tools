"""Exercise the installer's actual HTTP probe against a cookie/redirect protocol fixture."""
from pathlib import Path
import ast, http.cookiejar, http.server, json, re, runpy, threading, urllib.error, urllib.parse, urllib.request
ROOT = Path(__file__).resolve().parent
installer = ROOT / 'corrected/installer.py'
ns = runpy.run_path(str(installer))
tree = ast.parse(installer.read_text('utf-8'))
smoke = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'smoke_web')
web_if = next(node for node in ast.walk(smoke) if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == 'found')
# Preserve the corrected executable statements from jar creation through return.
start = next(i for i, node in enumerate(web_if.body) if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'jar' for t in node.targets))
probe = ast.FunctionDef(name='actual_probe', args=ast.arguments(posonlyargs=[], args=[ast.arg(arg='url')], kwonlyargs=[], kw_defaults=[], defaults=[]), body=web_if.body[start:], decorator_list=[])
module = ast.fix_missing_locations(ast.Module(body=[probe], type_ignores=[]))
ns['log'] = Path('protocol-fixture.log')
exec(compile(module, str(installer), 'exec'), ns)

class Handler(http.server.BaseHTTPRequestHandler):
    mode = 'good'
    requests = []
    def log_message(self, *_args):
        pass
    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        self.requests.append(parsed.path)
        if parsed.query == 'token=fixture-launch':
            self.send_response(303)
            self.send_header('Location', './')
            self.send_header('Set-Cookie', 'dsh-fixture=accepted; Path=/; HttpOnly; SameSite=Strict')
            self.end_headers()
            return
        if self.headers.get('Cookie') != 'dsh-fixture=accepted':
            self.send_response(401); self.end_headers(); self.wfile.write(b'authentication required'); return
        if parsed.path == '/':
            if self.mode == 'bad-home':
                body = b'<html><title>Other page</title><body>wrong service</body></html>'
            else:
                body = b'<html><head><title>DeepSeek Harness</title><script src="/assets/app.js"></script><link href="/assets/app.css" rel="stylesheet"></head><body><div id="root"></div></body></html>'
            self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers(); self.wfile.write(body); return
        if parsed.path == '/assets/app.js':
            if self.mode == 'missing-js':
                self.send_response(404); self.end_headers(); return
            if self.mode == 'html-js':
                self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers(); self.wfile.write(b'<html>fallback</html>'); return
            self.send_response(200); self.send_header('Content-Type', 'application/javascript'); self.end_headers(); self.wfile.write(b'console.log("fixture");'); return
        if parsed.path == '/assets/app.css':
            self.send_response(200); self.send_header('Content-Type', 'text/css'); self.end_headers(); self.wfile.write(b'body { color: black; }'); return
        self.send_response(404); self.end_headers()

server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
url = f'http://127.0.0.1:{server.server_port}/?token=fixture-launch'
results = {}
try:
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=5)
    except urllib.error.HTTPError as error:
        assert error.code == 401
        results['oldStatelessProbeReproduces401'] = True
    else:
        raise AssertionError('Expected old probe to fail on cookie-bearing redirect')
    Handler.requests = []
    actual = ns['actual_probe'](url)
    assert actual['ok'] and actual['http_status'] == 200 and actual['frontend_assets'] == 2
    assert {'/assets/app.js', '/assets/app.css'}.issubset(Handler.requests)
    results['actualCorrectedProbeFollowsCookieRedirectAndFetchesAssets'] = True
    for mode in ['bad-home', 'missing-js', 'html-js']:
        Handler.mode = mode
        try:
            ns['actual_probe'](url)
        except (ns['Failure'], urllib.error.HTTPError):
            results[f'rejects-{mode}'] = True
        else:
            raise AssertionError('Invalid frontend was accepted: ' + mode)
finally:
    server.shutdown(); server.server_close(); thread.join(timeout=5)
assert not thread.is_alive()
results['fixtureStopped'] = True
results['realUbuntuAcceptanceStillRequired'] = True
report = ROOT / 'cookie-probe-regression.json'
assert not report.exists()
report.write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
print(json.dumps(results, indent=2))
