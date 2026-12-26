"""Synthetic progressive reports, no account or real photos."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import shutil
import photodetox
from streaming import Snapshots

ROOT=Path(__file__).resolve().parent


def extract(page):
    return json.loads(page.split('id="data">')[1].split('</script>')[0])


def fixture(snap,base):
    data=extract((ROOT/'demo/index.html').read_text())
    shutil.copytree(ROOT/'demo/previews',base/'preview')
    rows=[dict(x,_ref=['private-id'],finger='private-finger',burst='private-burst')
          for g in data['groups'] for x in g['items']]
    snap.publish(base,data['groups'][:1],rows,[],200)
    return data,rows


class Stream(unittest.TestCase):
    def test_publish(self):
        with tempfile.TemporaryDirectory() as tmp,closing(Snapshots()) as snap:
            base=Path(tmp)
            data,rows=fixture(snap,base)
            first=snap.render()
            catalog=extract(first)
            self.assertEqual(catalog['stats']['partial'],1)
            self.assertNotIn('cleanup',catalog)
            self.assertNotIn('private-id',first)
            self.assertNotIn('private-finger',first)
            self.assertNotIn('private-burst',first)
            snap.publish(base,data['groups'][1:],rows,data['screens'],700)
            self.assertEqual(len(snap.ids),11)
            self.assertEqual(extract(snap.render())['stats']['partial'],2)
            shutil.rmtree(base/'preview')
            self.assertTrue((snap.folder/'P00007.jpg').is_file())
        self.assertFalse(snap.folder.exists())

    def test_no_partial_before_minimum(self):
        from sample import sample
        with tempfile.TemporaryDirectory() as tmp,closing(Snapshots()) as snap, \
            patch('vision.picture',return_value={'label':'uncertain'}),patch('group_photos.group',return_value=([],{})):
            report=photodetox.build(sample(),Path(tmp)/'report',False,True,snapshots=snap)
            self.assertEqual(snap.version,0)
            self.assertEqual(extract(report.read_text())['stats']['photos'],11)


if __name__=='__main__':
    unittest.main()
