"""Exercise the browser flow on loopback with a fake library, no Apple requests."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from web_start import Browser


class FakeAccount:
    requires_2fa=True
    requires_2sa=False

    def __init__(self,account, password, **kwargs):
        if account!='sample@example.invalid' or password!='testing-only':
            raise ValueError('testing-only')

    def request_2fa_code(self):
        return True

    def validate_2fa_code(self,code):
        return code=='000000'

    def logout(self,**kwargs):
        return {'remote_logout_confirmed':True}


@contextmanager
def simulated(empty_first=False,errors=()):
    failures=list(errors)
    def build(stream,dest,*args,progress,**kwargs):
        nonlocal empty_first
        if failures:raise failures.pop(0)
        if empty_first:
            from photodetox import EmptyPeriod
            empty_first=False
            raise EmptyPeriod()
        progress('scan',7,1)
        sleep(.9)
        progress('group',11,1)
        sleep(.8)
        progress('quality',11,1,completed=4,total=9)
        sleep(.85)
        progress('report',11,1)
        sleep(.15)
        return Path(__file__).with_name('demo')/'index.html'
    with patch('requests.sessions.Session.send',side_effect=AssertionError), \
         patch('cloud.AutoRegionService',FakeAccount), \
         patch('photodetox.build',build), Browser() as server:
        server.start()
        thread=Thread(target=server.process,daemon=True)
        thread.start()
        try:
            yield server
        finally:
            with server.condition:
                server.stop=True
                server.last_active=0
                server.condition.notify_all()
            server.shutdown()
            thread.join(timeout=3)


class Flow(unittest.TestCase):
    def test_scan_retry_reuses_login(self):
        from requests.exceptions import Timeout
        from pyicloud.services.photos.client import PhotosRateLimited, PhotosAuthError
        errors=[Timeout('secret'),ValueError('secret'),PhotosRateLimited('secret',retry_after=95),
                PhotosAuthError('secret')]
        with patch.object(FakeAccount,'validate_2fa_code',return_value=True) as verify, \
             patch.object(FakeAccount,'logout',return_value={'remote_logout_confirmed':True}) as logout, \
             simulated(errors=errors) as server:
            def wait(step):
                end=monotonic()+4
                while monotonic()<end:
                    with server.lock:
                        flow=dict(server.flow)
                    if flow['step']==step:
                        self.assertNotIn('secret',str(flow))
                        return flow
                    sleep(.02)
                self.fail(step)
            login=wait('login')
            self.assertEqual(server.respond(dict(ticket=login['ticket'],scope='3m',
                account='sample@example.invalid',password='testing-only')),200)
            self.assertEqual(server.respond(dict(ticket=wait('verify')['ticket'],code='000000')),200)
            for i in range(3):
                f=wait('range')
                self.assertEqual(f['selection'],dict(scope='3m'))
                logout.assert_not_called()
                if i==2:
                    self.assertGreater(server.retry_at-monotonic(),90)
                    self.assertEqual(server.respond(dict(ticket=f['ticket'],scope='3m')),429)
                    server.retry_at=0
                self.assertEqual(server.respond(dict(ticket=f['ticket'],scope='3m')),200)
            self.assertIn('验证失败',wait('error')['message'])
            verify.assert_called_once()
            logout.assert_called_once()

    def test_safe_scan_errors(self):
        import cloud
        from pyicloud.services.photos.client import PhotosRateLimited, PhotosApiError
        class FakeUI:
            def prompt(self,step):
                return dict(account='sample@example.invalid',password='testing-only',code='000000')
        for exc,expected in [(PhotosRateLimited('secret',retry_after=10),'限制请求频率'),
                             (PhotosApiError('secret',payload={},status=403),'403'),
                             (cloud.PreviewLimit(),'限制请求频率'),
                             (RuntimeError('这段时间没有找到照片，请换个日期范围。'),'换个日期范围'),
                             (KeyError('secret'),'KeyError')]:
            with patch('cloud.AutoRegionService',FakeAccount), self.assertRaisesRegex(RuntimeError,expected) as result:
                with cloud.session(ui=FakeUI()):
                    raise exc
            self.assertNotIn('secret',str(result.exception))

    def test_synthetic(self):
        with simulated(empty_first=True) as server:
            def request(route='flow', payload=None, origin=None):
                conn = HTTPConnection(server.host,timeout=4)
                headers={'Origin':origin or 'http://'+server.host,'X-PhotoDetox':server.key,
                         'Content-Type':'application/json'}
                conn.request('POST' if payload else 'GET',server.prefix+route,
                             json.dumps(payload) if payload else None,headers)
                response=conn.getresponse()
                body=response.read()
                conn.close()
                self.assertNotIn(b'testing-only',body)
                self.assertNotIn(b'sample@example.invalid',body)
                return response.status,body
            def wait(step):
                start=monotonic()
                while monotonic()-start<6:
                    f=json.loads(request()[1])
                    if f['step']==step:return f
                    sleep(.025)
                self.fail(step)
            self.assertIn('连接 iCloud'.encode(),request('')[1])
            data=dict(ticket=wait('login')['ticket'],account='sample@example.invalid',password='wrong')
            self.assertEqual(request('respond',data,'https://example.invalid')[0],403)
            self.assertEqual(request('respond',data)[0],200)
            self.assertEqual(request('respond',data)[0],409)
            self.assertEqual(request('respond',dict(ticket=wait('error')['ticket'],action='retry'))[0],200)
            data.update(ticket=wait('login')['ticket'],password='testing-only',scope='custom')
            self.assertEqual(request('respond',data)[0],400)
            data.update(start='2024-01-01',end='2024-01-31')
            self.assertEqual(request('respond',data)[0],200)
            otp=dict(ticket=wait('verify')['ticket'],code='000000')
            self.assertEqual(request('respond',otp)[0],200)
            retry=wait('range')
            self.assertIn('目录',retry['message'])
            self.assertEqual(request('respond',dict(ticket=retry['ticket'],scope='3m',password='wrong'))[0],400)
            self.assertEqual(request('respond',dict(ticket=retry['ticket'],scope='custom',
                                                     start='2024-01-01',end='2024-01-31'))[0],200)
            current=wait('scan')
            self.assertEqual(current['recent'],'2024-01-01 至 2024-01-31')
            self.assertEqual(current['count'],7)
            self.assertEqual(wait('group')['count'],11)
            self.assertEqual(wait('quality')['completed'],4)
            self.assertEqual(wait('report')['count'],11)
            wait('ready')
            self.assertEqual(json.loads(request('catalog')[1])['groups'][0]['id'],'G0001')
            self.assertIn('勾选想保留的照片'.encode(),request('')[1])
            self.assertEqual(request('respond',otp)[0],409)

    def test_cancel(self):
        with simulated() as s:
            self.assertEqual(s.respond({'action':'cancel'}),200)
            self.assertTrue(s.stop)
            self.assertIsNone(s.answer)


if __name__=='__main__':
    unittest.main()
