"""Local-only streaming features for preview images. Never reads the session."""
import sys,os,subprocess,time,base64,json,threading,concurrent.futures as cf,re,io
from pathlib import Path
import numpy as np
from PIL import Image,ImageOps
os.umask(0o077)
root=Path(__file__).resolve().parent
tls=threading.local()
procs=[]
def joinpath(base,id):
    assert re.fullmatch('[PS][0-9]{5,6}',id)
    return base/'preview'/(id+'.jpg')
def local(data,mode):
    if not getattr(tls,'proc',None) or tls.proc.poll() is not None:
        tls.proc=subprocess.Popen([os.environ['PD_WORKER']],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,cwd=str(root),env={'PATH':'/usr/bin:/bin'})
        procs.append(tls.proc)
    p=tls.proc
    p.stdin.write(b'{"mode":"'+mode.encode()+b'","data":"'+base64.b64encode(data)+b'"}\n')
    p.stdin.flush()
    result=json.loads(p.stdout.readline())
    assert not set(result)-{'aesthetic','utility','faces','faceQuality','category','label','lines','qr','error','feature'}
    return result
def stop():
    for p in procs:
        try:p.stdin.close();p.wait(timeout=10)
        except Exception:
            if p.poll() is None:p.terminate()
    procs.clear()
def picture(base,id,quality=False):
    try:
        f=joinpath(base,id)
        assert not f.is_symlink() and 0<f.stat().st_size<=1850000
        b=f.read_bytes()
        if quality:return local(b,'quality')
        with Image.open(io.BytesIO(b)) as src:
            src.draft('RGB',(320,320))
            img=ImageOps.exif_transpose(src).convert('RGB')
        w,h=img.size
        s=local(b,'photo' if id.startswith('P') else 'screen')
        s.update(dims=[w,h])
        if id[0]=='P':
            px=img.resize((32,32),Image.Resampling.BILINEAR)
            s['px']=base64.b64encode(px.tobytes()).decode()
            img.thumbnail((380,380),Image.Resampling.BILINEAR)
            p=np.asarray(img.convert('L'),dtype=np.float32)/255.
            lap=4*p[1:-1,1:-1]-p[1:-1,:-2]-p[1:-1,2:]-p[:-2,1:-1]-p[2:,1:-1]
            s.update(sharp=float(np.sqrt((lap**2).mean())/(.10+p.std())),dark=float((p<.035).mean()),bright=float((p>.97).mean()))
        return s
    except Exception as e:return {'error':type(e).__name__}
