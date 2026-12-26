"""Browser handoff on loopback. Never put account data in URLs, logs or files."""
from datetime import datetime
import errno
import json
import os
from pathlib import Path
import re
import secrets
import select
import subprocess
import sys
from threading import Condition
from time import monotonic
from math import ceil

import cloud
import photodetox
from cleanup import ROOT
from local_review import Handler, Review
from streaming import Snapshots

HERE = Path(__file__).resolve().parent


class Stopped(BaseException):
    pass


class StartHandler(Handler):
    def do_GET(self):
        s = self.server
        if not self.valid():
            return self.reply(404)
        path = self.path[len(s.prefix):]
        if path == 'flow' and self.headers.get_all('X-PhotoDetox') == [s.key]:
            with s.lock:
                flow = dict(s.flow)
                if flow['step']=='range':
                    flow['wait']=max(0,ceil(s.retry_at-monotonic()))
                if s.snapshots:
                    flow.update(run=s.snapshots.run,version=s.snapshots.version,candidates=s.snapshots.published)
                body = json.dumps(flow).encode()
            return self.reply(200,body)
        if path=='catalog' and self.headers.get_all('X-PhotoDetox')==[s.key]:
            with s.lock:
                ready=s.flow['step']=='ready'
                snap=s.snapshots
                html=s.html if ready else None
            if ready:
                # The final page embeds the exact catalog bound to the cleanup manifest.
                _,marker,tail=html.partition(b'<script type="application/json" id="data">')
                if not marker:return self.reply(404)
                body=tail.partition(b'</script>')[0]
            elif snap and snap.version:
                body=json.dumps(snap.catalog(),ensure_ascii=False,separators=(',',':')).encode()
            else:return self.reply(404)
            return self.reply(200,body)
        if path.startswith('art/') and re.fullmatch(r'art/P0000[1-9]\.jpg',path):
            return self.reply(200,(HERE/'demo'/'previews'/path[4:]).read_bytes(),'image/jpeg')
        snap=s.snapshots
        if snap and path.startswith('early/'+snap.run+'/'):
            name=path.split('/')[-1]
            if re.fullmatch(r'[PS][0-9]{5,6}\.jpg',name) and (snap.folder/name).is_file():
                return self.reply(200,(snap.folder/name).read_bytes(),'image/jpeg')
            return self.reply(404)
        if s.flow['step'] != 'ready':
            if not path and snap and snap.version:
                return self.reply(200,s.render_page(snap.render()),'text/html; charset=utf-8')
            if path:
                return self.reply(404)
            return self.reply(200,s.welcome,'text/html; charset=utf-8')
        super().do_GET()

    def do_POST(self):
        s = self.server
        if self.path == s.prefix+'confirm' and s.flow['step']=='ready':
            return super().do_POST()
        if not self.trusted('respond'):
            return self.reply(403)
        try:
            length = int(self.headers['Content-Length'])
            if not 0 < length <= 8192:
                return self.reply(400)
            data = json.loads(self.rfile.read(length))
            if not isinstance(data,dict) or not all(isinstance(v,str) for v in data.values()):
                return self.reply(400)
            result = s.respond(data)
        except (TypeError,ValueError,KeyError):
            return self.reply(400)
        self.reply(result,b'{}')


class Browser(Review):
    def __init__(self):
        super().__init__(handler=StartHandler)
        self.condition = Condition(self.lock)
        self.flow = {'step':'starting'}
        self.answer = None
        self.snapshots = None
        self.stop = False
        self.retry_at=0
        self.period = None
        self.recent = ''
        page = (HERE/'welcome.html').read_text()
        nonce = secrets.token_urlsafe(24)
        self.welcome = page.replace('__NONCE__',nonce).replace('__KEY__',self.key).encode()

    def respond(self,data):
        with self.condition:
            step = self.flow['step']
            if step in ('ready','exit') or self.stop:
                return 409
            if data.get('action') == 'cancel':
                self.stop = True
                self.answer = None
                self.flow = {'step':'exit'}
            else:
                if not self.flow.get('ticket') or self.flow['ticket'] != data.pop('ticket',None):
                    return 409
                if step in ('login','range'):
                    if step=='range' and monotonic()<self.retry_at:return 429
                    if step=='range' and 'scope' not in data:return 400
                    scope=data.pop('scope','all')
                    period=cloud.scan_period(scope,data.pop('start',None),data.pop('end',None))
                    if step=='range':
                        if data:
                            return 400
                    elif set(data)!={'account','password'} or not data['account'].strip() or not data['password']:
                        return 400
                    self.selection=dict(scope=scope)
                    if scope=='custom':
                        self.selection.update(start=str(period[0]),end=str(period[1]))
                    self.period=period
                    self.recent=' 至 '.join(map(str,period)) if period else ''
                    if step=='login':data['account']=data['account'].strip()
                elif step == 'region':
                    if data not in ({'region':'cn'},{'region':'global'}):
                        return 400
                elif step == 'verify':
                    if set(data)!={'code'} or not re.fullmatch('[0-9]{6}', data['code']):
                        return 400
                elif step != 'error' or data != {'action':'retry'}:
                    return 409
                self.answer = data
                self.flow = {'step':'working'}
            self.condition.notify_all()
            return 200

    def prompt(self,step,**values):
        with self.condition:
            if self.stop:
                raise Stopped()
            self.flow = dict(step=step,ticket=secrets.token_urlsafe(24),**values)
            self.condition.wait_for(lambda:self.stop or self.answer is not None,timeout=3600 if step=="range" else 900)
            if self.stop or self.answer is None:
                raise Stopped()
            answer,self.answer = self.answer,None
            return answer

    def update(self,step,count,skipped,completed=0,total=0):
        with self.lock:
            if self.stop:
                raise Stopped()
            self.flow = dict(step=step,count=count,skipped=skipped,completed=completed,total=total,recent=self.recent)

    def process(self):
        try:
            self._process()
        finally:
            if self.snapshots:
                self.snapshots.close()
                self.snapshots=None

    def _process(self):
        while True:
            try:
                with cloud.session(ui=self) as api:
                    while True:
                        manifest,stats = {},{}
                        self.update('scan',0,0)
                        try:
                            self.snapshots=Snapshots(self.recent)
                            dest = ROOT/datetime.now().strftime('PhotoDetox-%Y%m%d-%H%M%S')
                            report = photodetox.build(cloud.scan(api,period=self.period,stats=stats),dest,True,
                                source='icloud',recent=self.recent,manifest=manifest,progress=self.update,
                                snapshots=self.snapshots)
                            with self.lock:
                                if self.stop:
                                    raise Stopped()
                                self.attach(report,manifest)
                                self.last_active = monotonic()
                                self.flow = {'step':'ready'}
                            break
                        except Exception as exc:
                            if cloud.needs_auth(exc):
                                raise
                            empty=isinstance(exc,photodetox.EmptyPeriod)
                            delay=cloud.retry_delay(exc)
                            if empty:
                                message=cloud.empty_message(self.period,stats)
                            elif isinstance(exc,OSError) and exc.errno in (errno.ENOSPC,errno.EDQUOT):
                                message='Mac 可用空间不足，请腾出空间后重试。'
                            elif type(exc) is RuntimeError and str(exc).startswith(('图像分析失败，','画质评估失败','没有找到可整理')):
                                message='这次没有读到可整理的照片。' if str(exc).startswith('没有找到') else '本机分析图片失败，请检查 Vision 支持。'
                            else:
                                message=cloud.failure_message(exc,'photos')
                        # Wait outside the exception handler, without retaining its traceback.
                        with self.lock:
                            snap,self.snapshots=self.snapshots,None
                        partial=bool(snap and snap.version)
                        if snap:snap.close()
                        manifest.clear()
                        self.retry_at=monotonic()+delay
                        self.prompt('range',message=message,empty=empty,selection=self.selection,partial=partial)
                    self.wait_for_cleanup(api)
                    return
            except Stopped:
                return
            except Exception as exc:
                if self.snapshots:
                    self.snapshots.close()
                    self.snapshots=None
                if self.flow['step']=='ready':
                    return
                message = '连接或扫描中断，请检查网络后重试。'
                if type(exc) is RuntimeError and str(exc).endswith(' 未修改图库。'):
                    message = str(exc)
                elif isinstance(exc,OSError) and exc.errno in (errno.ENOSPC,errno.EDQUOT):
                    message = 'Mac 可用空间不足，请腾出空间后重试。'
                try:
                    self.prompt('error',message=message)
                except Stopped:
                    return


def launch(pipe):
    with Browser() as server:
        server.start()
        try:
            address = 'http://'+server.host+server.prefix
            subprocess.run(['/usr/bin/open',address],check=True,timeout=15)
            os.write(pipe,b'1')
            os.close(pipe)
            server.process()
        finally:
            server.shutdown()


def background():
    r,w = os.pipe()
    with open(os.devnull,'r+b') as sink:
        child = subprocess.Popen([sys.executable,'-EsB',__file__,'--child',str(w)],
            start_new_session=True,pass_fds=(w,),stdin=sink,stdout=sink,stderr=sink)
        os.close(w)
        try:
            if not select.select([r],[],[],35)[0] or os.read(r,1)!=b'1':
                child.terminate()
                raise SystemExit('浏览器启动失败，请检查本机权限后重试。')
        finally:
            os.close(r)
    print('HANDOFF · 已请求打开本机浏览器。请用户自行登录，勿在聊天中提供密码或验证码。')


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--child':
        launch(int(sys.argv[2]))
    else:
        background()
