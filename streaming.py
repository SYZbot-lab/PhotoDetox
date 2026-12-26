"""Short-lived review snapshots. Only the final, global pass has a cleanup manifest."""
from pathlib import Path
import json
import os
import secrets
import shutil
import tempfile
from threading import Lock


class Snapshots:
    def __init__(self, recent=False):
        self.temp=tempfile.TemporaryDirectory(prefix='pd-review-')
        self.folder=Path(self.temp.name)
        self.run=secrets.token_hex(16)
        self.groups=[]
        self.shots=[]
        self.ids=set()
        self.recent=recent
        self.lock=Lock()
        self.version=0
        self.published=0
        self.count=0

    def close(self):
        self.temp.cleanup()

    def publish(self,base,groups,photos,shots,count):
        table={r['id']:r for r in photos}
        def expose(entry):
            item=dict(entry)
            key=item['id']
            item['reason']+='  '+item.pop('label','')
            for field in ('_ref','finger','burst','t'):
                item.pop(field,None)
            if key in self.ids:
                raise ValueError('duplicate preview')
            self.ids.add(key)
            src=base/'preview'/(key+'.jpg')
            try:
                os.link(src,self.folder/src.name)
            except OSError:
                shutil.copyfile(src,self.folder/src.name)
            return item
        new=[]
        for group in groups:
            items=[expose({**x,**table[x['id']]}) for x in group['items']]
            new.append(dict(group,id=f'G{len(self.groups)+len(new)+1:04d}',items=items))
        screens=[expose(x) for x in shots]
        if new or screens:
            with self.lock:
                self.groups.extend(new)
                self.shots.extend(screens)
                self.count=count
                self.published=len(self.ids)
                self.version+=1

    def catalog(self):
        with self.lock:
            data=dict(batch=f'early-{self.run}-{self.version}',groups=list(self.groups),
                      screens=list(self.shots),asof='扫描中 · 仅供选片',
                      stats=dict(photos=self.count,source='icloud',recent=self.recent,
                                 run=self.run,partial=self.version))
        return data

    def render(self):
        payload=json.dumps(self.catalog(),ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
        return Path(__file__).with_name('review.html').read_text().replace('__CATALOG__',payload)
