"""Synthetic records only. No Apple account or network."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import patch
import cleanup as c


class Client:
    def __init__(self):
        self.records = {}
        self.writes = []
        for name in ['keep','remove','draft','old']:
            self.records[name] = c.CKRecord(recordName=name, recordType='CPLAsset',
                recordChangeTag='v1',fields={'isDeleted':{'type':'INT64','value':int(name=='old')}})

    def lookup(self, record_names, **kwargs):
        return Obj(records=[self.records[k] for k in record_names])

    def modify(self, operations, zone_id, atomic):
        assert atomic and zone_id.zoneName == 'PrimarySync'
        changed = []
        for op in operations:
            record = op.model_dump(exclude_none=True)['record']
            name = record['recordName']
            current = self.records[name]
            assert current.recordChangeTag == record['recordChangeTag']
            self.writes.append((name, list(record['fields'])))
            raw = current.model_dump(exclude_none=True)
            raw['recordChangeTag'] += 'x'
            raw['fields'].update(record['fields'])
            self.records[name] = c.CKRecord(**raw)
            changed.append(self.records[name])
        return Obj(records=changed)


class Cleanup(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch('requests.sessions.Session.send', side_effect=AssertionError))
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(c, 'ROOT', root))
        self.folder = root/'PhotoDetox-20250101-000000'
        self.folder.mkdir()
        self.client = Client()
        self.api = Obj(data={'dsInfo':{'dsid':'123'}}, photos=Obj(private_client=self.client))
        self.account = c.identity(self.api)
        catalog = dict(groups=[dict(items=[dict(id='P1'),dict(id='P2')])],screens=[dict(id='S1')])
        refs = {k:[self.account,v,'v1'] for k,v in zip(['P1','P2','S1'],['keep','remove','draft'])}
        self.manifest = {}
        c.register(self.folder,catalog,refs,self.manifest)
        self.plan = dict(batch=catalog['batch'],mode='permanent',remove=['P2'],
                         pages=[dict(page='A001',reviewed=['P1','P2'],keep=['P1'])])

    def go(self, accept=True):
        account, names = c.targets(self.manifest,self.plan)
        return c.execute(self.api,account,names,self.plan['mode'],self.folder,lambda:accept)

    def test_browser(self):
        from http.client import HTTPConnection
        from threading import Thread
        from local_review import Review
        import time
        report = self.folder/'index.html'
        report.write_text(Path(__file__).with_name('review.html').read_text())
        server = self.enterContext(Review(report,self.manifest))
        thread = Thread(target=server.run,args=(self.api,1),daemon=True)
        thread.start()
        self.addCleanup(thread.join,3)
        def request(path, method='GET', **extra):
            conn = HTTPConnection(server.host, timeout=4)
            headers = {'Origin':'http://'+server.host,'X-PhotoDetox':server.key,
                       'Content-Type':'application/json',**extra}
            conn.request(method,server.prefix+path, json.dumps(self.plan) if method=='POST' else None,headers)
            response = conn.getresponse()
            data = response.read()
            conn.close()
            return response.status,data
        status,page = request('')
        self.assertEqual(status,200)
        self.assertIn(server.key.encode(),page)
        self.assertIn(b"connect-src 'self'",page)
        self.assertNotIn(server.key,report.read_text())
        self.assertEqual(request('private.json')[0],404)
        self.assertEqual(request('confirm','POST',Origin='https://example.org')[0],403)
        self.assertEqual(request('confirm','POST',**{'X-PhotoDetox':'invalid'})[0],403)
        self.assertEqual(request('confirm','POST',Host='example.org')[0],403)
        self.assertIsNone(server.job)
        self.plan['report']=self.folder.name
        self.assertEqual(request('confirm','POST')[0],202)
        self.assertEqual(request('confirm','POST')[0],409)
        for _ in range(30):
            result = json.loads(request('status')[1])
            if result['state'] != 'running':
                break
            time.sleep(.03)
        self.assertEqual(result['state'],'done')
        self.assertEqual(result['purged'],1)
        self.assertEqual(len(self.client.writes),2)

    def test_permanent(self):
        self.assertTrue(self.go())
        self.assertEqual(self.client.writes,[('remove',['isDeleted']),('remove',['isExpunged'])])

    def test_trash(self):
        self.plan['mode']='trash'
        self.assertTrue(self.go())
        self.assertEqual(self.client.writes,[('remove',['isDeleted'])])

    def test_no_confirmation(self):
        self.assertFalse(self.go(False))
        self.assertFalse(self.client.writes)

    def test_mismatch(self):
        for key, bad in [('remove',['P1']),('remove',['S1']),('mode','all'),('batch','old'),
                         ('pages',self.plan['pages']*2),('pages',[])]:
            with patch.dict(self.plan,{key:bad}),self.assertRaises(ValueError):
                self.go()
        self.assertFalse(self.client.writes)

    def test_wrong_account(self):
        self.api.data['dsInfo']['dsid']='999'
        with self.assertRaises(ValueError):self.go()
        self.assertFalse(self.client.writes)

    def test_stale(self):
        self.client.records['remove'].recordChangeTag='v2'
        with self.assertRaises(ValueError):self.go()
        self.assertFalse(self.client.writes)

    def test_uncertain(self):
        real = self.client.lookup
        def fail(**kw):
            if self.client.writes:raise TimeoutError()
            return real(**kw)
        self.client.lookup=fail
        with self.assertRaises(TimeoutError):self.go()
        self.assertEqual(self.client.writes,[('remove',['isDeleted'])])

    def test_replay(self):
        (self.folder/'cleanup.log').touch()
        with self.assertRaises(FileExistsError):self.go()
        self.assertFalse(self.client.writes)


if __name__ == '__main__':
    unittest.main()
