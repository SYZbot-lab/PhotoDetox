"""One private browser session. Cloud operations run on the original sign-in thread."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import secrets
from threading import Lock
from time import monotonic
import webbrowser

from cleanup import execute, targets, require


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(8)

    def reply(self, status, data=b'', kind='application/json'):
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Security-Policy',"frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def valid(self):
        s = self.server
        return self.headers.get_all('Host') == [s.host] and self.path.startswith(s.prefix)

    def do_GET(self):
        s = self.server
        if not self.valid():
            return self.reply(404)
        path = self.path[len(s.prefix):]
        if not path:
            return self.reply(200,s.html,'text/html; charset=utf-8')
        if path == 'status' and self.headers.get('X-PhotoDetox') == s.key:
            with s.lock:
                if s.status['state']=='ready' and monotonic()-s.last_active > 3600:
                    s.status.update(state='expired')
                elif self.headers.get('X-Active') == '1':
                    s.last_active = monotonic()
                body = json.dumps(s.status).encode()
            return self.reply(200,body)
        if re.fullmatch(r'previews/[PS][0-9]{5,9}\.jpg',path):
            file = s.folder/path
            if file.is_file() and not file.is_symlink():
                return self.reply(200,file.read_bytes(),'image/jpeg')
        self.reply(404)

    def trusted(self, route):
        s = self.server
        return (self.valid() and self.path == s.prefix+route
                and self.headers.get_all('Origin') == ['http://'+s.host]
                and self.headers.get_all('X-PhotoDetox') == [s.key]
                and self.headers.get('Content-Type') == 'application/json'
                and not self.headers.get('Transfer-Encoding'))

    def do_POST(self):
        s = self.server
        if not self.trusted('confirm') or not s.manifest:
            return self.reply(403)
        try:
            length = int(self.headers['Content-Length'])
            require(0 < length <= 32_000_000)
            plan = json.loads(self.rfile.read(length))
            require(plan['report'] == s.folder.name)
            account, names = targets(s.manifest,plan)
        except Exception:
            return self.reply(400)
        with s.lock:
            if s.status['state'] != 'ready' or monotonic()-s.last_active > 3600:
                return self.reply(409)
            s.job = (account, names, plan['mode'])
            s.status.update(state='running',total=len(names),mode=plan['mode'])
        self.reply(202,b'{}')


class Review(ThreadingHTTPServer):
    def __init__(self, report=None, manifest=None, handler=Handler):
        self.folder = None
        self.manifest = None
        self.prefix = '/' + secrets.token_urlsafe(32) + '/'
        self.key = secrets.token_urlsafe(32)
        self.status = dict(state='ready',moved=0,purged=0)
        self.last_active = monotonic()
        self.lock = Lock()
        self.job = None
        if report:
            self.attach(report, manifest)
        super().__init__(('127.0.0.1',0), handler)
        self.host = '127.0.0.1:'+str(self.server_port)

    def attach(self, report, manifest):
        self.folder = report.parent
        self.manifest = manifest
        self.html = self.render_page(report.read_text())

    def render_page(self, page):
        page = page.replace("connect-src 'none'", "connect-src 'self'",1)
        return page.replace('const liveKey=null;', 'const liveKey='+json.dumps(self.key)+';').encode()

    def handle_error(self, request, client_address):
        pass  # An interrupted image load should not expose a private URL.

    def progress(self, moved, purged):
        with self.lock:
            self.status.update(moved=moved,purged=purged)

    def start(self):
        # Serve status and thumbnails concurrently, but never run two writes.
        from threading import Thread
        worker = Thread(target=self.serve_forever,daemon=True)
        worker.start()

    def run(self, api, result_lifetime=20):
        self.start()
        try:
            self.wait_for_cleanup(api, result_lifetime)
        finally:
            self.shutdown()

    def wait_for_cleanup(self, api, result_lifetime=20):
        from time import sleep
        while True:
            with self.lock:
                if self.job:
                    break
                if self.status['state']=='expired' or monotonic()-self.last_active > 3600:
                    self.status.update(state='expired')
                    return
            sleep(.2)
        try:
            execute(api,*self.job,self.folder,lambda:True,self.progress)
            state = 'done'
        except Exception:
            state = 'uncertain' if (self.folder/'cleanup.log').exists() else 'blocked'
            print('核对未通过或执行中断，请检查 iCloud。')
        with self.lock:
            self.status.update(state=state)
        sleep(result_lifetime)



def serve(api, report, manifest):
    with Review(report,manifest) as server:
        url = 'http://'+server.host+server.prefix
        print('选片时请保持此窗口打开。闲置一小时后会退出登录。按 Ctrl+C 结束。',flush=True)
        try:
            try:
                opened = webbrowser.open(url)
            except (OSError,webbrowser.Error):
                opened = False
            if not opened:
                print('请在本机浏览器打开（勿分享）',url)
            server.run(api)
        except KeyboardInterrupt:
            print('已停止。若已确认删除，请先在 iCloud 核实结果。')
