"""No real account, credentials, photos or network access."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, date, timedelta
from types import SimpleNamespace as Obj
from unittest import TestCase,main
from unittest.mock import patch
from threading import Event
import io
import cloud
from pipeline import ordered,prefetch
from sample import sample


class Pipeline(TestCase):
    def test_backpressure_and_order(self):
        started=[]
        gate=Event()
        def items():
            for i in range(53):
                started.append(i)
                yield i
        def work(i):
            if i==0:self.assertTrue(gate.wait(3))
            if i==1:gate.set()
            return i
        with ThreadPoolExecutor(2) as pool:
            result=ordered(pool,work,items(),6)
            self.assertEqual(next(result),0)
            self.assertEqual(len(started),6)
            self.assertEqual(list(result),list(range(1,53)))

    def test_overlapping_catalogue(self):
        advanced=Event()
        def pages():
            yield 1
            advanced.set()
            yield 2
            raise RuntimeError('catalogue unavailable')
        rows=prefetch(pages(),capacity=1)
        self.assertEqual(next(rows),1)
        self.assertTrue(advanced.wait(2))
        self.assertEqual(next(rows),2)
        with self.assertRaisesRegex(RuntimeError, 'catalogue unavailable'):
            next(rows)

    def test_date_scopes(self):
        today=date(2024,5,31)
        self.assertIsNone(cloud.scan_period('all'))
        for scope,first in [('1m',date(2024,4,30)),('3m',date(2024,2,29)),('6m',date(2023,11,30)),('1y',date(2023,5,31))]:
            self.assertEqual(cloud.scan_period(scope,today=today),(first,today))
        self.assertEqual(cloud.scan_period('1y',today=date(2024,2,29))[0],date(2023,2,28))
        for a,b in [('2024-05-02','2024-05-01'),('2024-05-02','2024-06-01'),('',''),('2024-02-30','2024-03-01')]:
            with self.assertRaises(ValueError):
                cloud.scan_period('custom',a,b,today=today)
        period=cloud.scan_period('custom','2024-05-31','2024-05-31',today=today)
        midnight=datetime(2024,5,31)
        assets=[Obj(item_type='image',asset_date=midnight+timedelta(seconds=i)) for i in (86400,86399,0,-1)]
        self.assertEqual(list(cloud.scan_images(assets,period)),assets[1:3])

    def test_same_library_different_windows(self):
        from group_photos import group
        today=date(2026,12,26)
        assets=[Obj(item_type='image',asset_date=datetime(2026,m,5)) for m in [12,11]]
        for scope,expected in [('1m',0),('3m',1)]:
            kept=cloud.scan_images(assets,cloud.scan_period(scope,today=today))
            rows=[dict(id=f'P{i:05}',t=a.asset_date.timestamp(),finger='identical',bytes=4000,
                       w=2000,h=1500,protect=[],locked=False,burst='') for i,a in enumerate(kept)]
            groups,_=group(rows,{})
            self.assertEqual(len(groups),expected)

    def test_real_pyicloud_dates_before_preview(self):
        from pyicloud.services.photos.service import CKRecord, PhotoAsset
        master=CKRecord(recordName='master',recordType='CPLMaster',
                        fields={'itemType':dict(type='STRING',value='public.jpeg')})
        def asset(idx,dt):
            fields={} if dt is None else {'assetDate':dict(type='TIMESTAMP',value=int(dt.timestamp()*1000))}
            record=CKRecord(recordName=str(idx),recordType='CPLAsset',fields=fields,
                            recordChangeTag='v1',zoneID={'zoneName':'PrimarySync'})
            return PhotoAsset(None,master,record)
        dates=[None,datetime(2026,12,1),datetime(2022,1,1),datetime(2026,9,26),
               datetime(2026,9,25,23,59,59),datetime(2026,12,26,23,59,59),datetime(2026,12,27)]
        album=[asset(i,t) for i,t in enumerate(dates)]
        api=Obj(photos=Obj(all=album),data={'dsInfo':{'dsid':'1'}})
        cases=[(None,list(range(7))),(cloud.scan_period('3m',today=date(2026,12,26)),[1,3,5]),
               ((date(2026,9,26),)*2,[3]),((album[0].asset_date.astimezone().date(),)*2,[])]
        for period,expected in cases:
            with self.subTest(period=period), patch('cloud.preview',return_value=b'image') as preview, \
                 patch('requests.sessions.Session.send',side_effect=AssertionError):
                rows=list(cloud.scan(api,period))
                self.assertEqual([r['_ref'][1] for r,b in rows],list(map(str,expected)))
                self.assertCountEqual([call.args[0] for call in preview.call_args_list],[album[i] for i in expected])

    def test_date_early_stop_and_reset(self):
        period=cloud.scan_period('3m',today=date(2026,12,26))
        old=Obj(item_type='image',asset_date=datetime(2025,1,1))
        new=Obj(item_type='image',asset_date=datetime(2026,12,1))
        undated=Obj(item_type='image',asset_record={'fields':{}})
        def mixed():
            yield from [old]*199
            yield undated
            yield new
            yield from [old]*199
            yield new
            yield from [old]*200
            self.fail('read past older window')
        self.assertEqual(list(cloud.scan_images(mixed(),period)),[new,new])
        def large():
            for i in range(30000):
                yield new if i<1500 else old
        album=large()
        self.assertEqual(len(list(cloud.scan_images(album,period))),1500)
        self.assertEqual(sum(1 for _ in album),28300)

    def test_opposite_album_end(self):
        from pyicloud.services.photos.constants import DirectionEnum
        old=Obj(item_type='image',asset_date=datetime(2020,1,1))
        new=Obj(item_type='image',asset_date=datetime(2026,12,1))
        class Album:
            _direction=DirectionEnum.DESCENDING
            def __iter__(self):
                if self._direction==DirectionEnum.ASCENDING:
                    yield new
                yield from [old]*500
        album=Album()
        counts={}
        period=cloud.scan_period('3m',today=date(2026,12,26))
        self.assertEqual(list(cloud.scan_images(album,period,counts)),[new])
        self.assertTrue(counts['reverse'])
        self.assertEqual(album._direction,DirectionEnum.DESCENDING)
        self.assertEqual(counts['checked'],401)
        self.assertEqual(list(cloud.scan_images(album,(date(2027,1,1),)*2,counts)),[])
        self.assertIn('2026-12-01',cloud.empty_message(period,counts))

    def test_scope_and_minimal_fields(self):
        calls=[]
        def query(**params):
            calls.append(params)
            return (Obj(item_type='movie' if i%5==0 else 'image',n=i,asset_date=datetime(2024,6,1)-timedelta(days=i//2000)) for i in range(30000))
        class Album:
            _client=Obj(query=query)
            def __iter__(self):
                return self._client.query(results_limit=200)
        album=Album()
        partial=list(cloud.scan_images(album,(date(2024,6,1),date(2024,6,1))))
        full=list(cloud.scan_images(album))
        self.assertEqual(len(full),24000)
        self.assertEqual(partial,full[:1600])
        self.assertEqual(len(partial),1600)
        self.assertIs(album._client,Album._client)
        self.assertEqual(calls[0]['results_limit'],200)
        keys=calls[0]['desired_keys']
        self.assertIn('recordChangeTag',keys)
        self.assertIn('isHidden',keys)
        self.assertNotIn('locationEnc',keys)
        self.assertNotIn('captionEnc',keys)

    def test_scan_reuses_and_closes_transport(self):
        raw=next(sample())[1]
        clients=[]
        class Transport:
            def __init__(self):
                self.closed=False
                self.cookies={}
                self.calls=0
                clients.append(self)
            def close(self):
                self.closed=True
            def get(self,url,**options):
                assert not self.closed and not self.cookies
                assert url=='https://fixture.icloud.com/thumb'
                assert not options['allow_redirects']
                self.calls+=1
                self.cookies['one-use']=True
                return Response()
        class Response:
            def __enter__(self):
                return Obj(is_redirect=False,raise_for_status=lambda:None,raw=io.BytesIO(raw))
            def __exit__(self,*args):pass
        def asset(n):
            res=Obj(url='https://fixture.icloud.com/thumb',size=len(raw))
            rec=dict(recordType='CPLAsset',fields={},recordName=str(n),recordChangeTag='v1',zoneID={'zoneName':'PrimarySync'})
            return Obj(asset_record=rec,asset_date=datetime(2025,1,1),item_type='image',filename=str(n),
                       resources={'thumb':res},is_live_photo=False,dimensions=(720,540),size=len(raw))
        album=[asset(i) for i in range(101)]+[Obj(item_type='movie')]
        api=Obj(photos=Obj(all=album),data={'dsInfo':{'dsid':'1'}})
        with patch('requests.Session',Transport),patch('requests.sessions.Session.send',side_effect=AssertionError):
            rows=list(cloud.scan(api))
        self.assertEqual([r['_ref'][1] for r,b in rows if b],[str(i) for i in range(101)])
        self.assertLessEqual(len(clients),8)
        self.assertTrue(all(t.closed for t in clients))
        self.assertEqual(sum(t.calls for t in clients),101)


if __name__=='__main__':
    main()
