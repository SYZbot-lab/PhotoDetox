"""Synthetic checks. No files, no iCloud and no private image data."""
import base64,json,sys,time,resource
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from group_photos import group,regrade,CAP,_cluster

def v(i):
    a=np.zeros(768,'f');a[i]=1
    return a

def row(i,**kw):
    r=dict(id=f'P{i:05}',t=1_700_000_000.+i*1_000_000.,w=4032,h=3024,bytes=4000,
           burst='',finger='',protect=[],locked=False)
    r.update(kw)
    return r

def score(px,f=None,**kw):
    s=dict(px=px,sharp=.25,dark=.05,bright=.04,utility=False,faces=0,aesthetic=.2)
    if f is not None:
        s['feature']=base64.b64encode(f.astype('<f4')).decode('ascii')
    s.update(kw)
    return s

def call(rows,values):
    sc={r['id']:v for r,v in zip(rows,values)}
    g,m=group(rows,sc)
    assert len(g)==m['groups']
    assert m['items']==sum(len(x['items']) for x in g)
    assert m['items']==len({i['id'] for x in g for i in x['items']})
    assert m['items']+m['ungrouped']==len(rows)
    assert m['locked']+m['selectable']==m['items']
    assert all(2<=len(x['items'])<=CAP for x in g)
    assert all(set(x)=={'id','kind','reason','items'} for x in g)
    assert all(set(z)=={'id','tag','reason'} for x in g for z in x['items'])
    assert all(any(z['tag'] in ('优先保留','建议保留','参考推荐') for z in x['items']) for x in g)
    json.dumps(g,allow_nan=False)
    json.dumps(m,allow_nan=False)
    return g,m

def tests():
    from group_photos import _pixels
    rgb = np.arange(3072, dtype=np.uint8).reshape(32,32,3)
    encoded = base64.b64encode(rgb.tobytes()).decode()
    assert np.array_equal(_pixels(dict(px=encoded)), rgb)
    assert np.array_equal(_pixels(dict(px=rgb)), rgb)
    for bad in (encoded[:-1], "!"*4096, encoded[:-1]+"="):
        assert _pixels(dict(px=bad)) is None
    rng=np.random.default_rng(377)
    a=rng.integers(20,218,size=(32,32,3),dtype=np.uint8)
    b=rng.integers(20,218,size=(32,32,3),dtype=np.uint8)
    assert call([],[])[0]==[]
    assert call([row(1)],[score(a,v(10))])[0]==[]
    assert call([row(1),row(2)],[score(a),score(b)])[0]==[]
    assert call([row(1,t=35),row(2,t=36)],[score(a,v(10)),score(b,v(20))])[0]==[]
    assert call([row(1,t=35),row(2,t=35)],[{},{}])[0]==[]
    assert call([row(1),row(2)],[score(a),score(a+10)])[0][0]['kind']=='相似'
    assert call([row(1),row(2)],[score(a,v(100)),score(a+10,v(100))])[0][0]['kind']=='相似'
    assert call([row(1),row(2)],[score(a,np.ones(768)),score(a,np.ones(768))])[0][0]['kind']=='相似'
    assert call([row(1),row(2)],[dict(feature='broken'),dict(feature='nonsense')])[0]==[]
    assert call([row(1),row(2)],[score(a*0),score(a*0)])[0]==[]
    x,y=row(1,t=10),row(2,t=13.1)
    g,m=call([x,y],[score(a,v(20)),score(a+2,v(20)+.31*v(31),sharp=.66)])
    assert g[0]['kind']=='连拍候选'
    assert g[0]['items'][1]['tag']=='优先保留'
    g2=regrade(g,[x,y],{x['id']:score(a,v(20),faces=1),y['id']:score(a,v(20),faces=2)})
    assert sorted(z['tag'] for z in g2[0]['items'])==sorted(['需要你挑','参考推荐'])
    assert '人脸数不同' in next(z['reason'] for z in g2[0]['items'] if z['tag']=='参考推荐')
    def fallback(rows,values):
        items=[dict(id=r['id']) for r in rows]
        regrade([dict(items=items)],rows,{r['id']:v for r,v in zip(rows,values)})
        picks=[i['id'] for i in items if i['tag']=='参考推荐']
        assert len(picks)==1
        return picks[0]
    assert fallback([x,y],[score(a,utility=True),score(b,utility=True,sharp=.75)])==y['id']
    assert fallback([row(1,w=100),y],[{},{}])==y['id']
    assert fallback([row(1,locked=True),y],[score(a),{}])==y['id']
    assert fallback([row(3),row(1),row(2)],[{}, {}, {}])==row(2)['id']
    fav=[row(1,protect=['收藏']),row(2,protect=['已编辑'])]
    protected=[dict(id=r['id']) for r in fav]
    regrade([dict(items=protected)],fav,{})
    assert [z['tag'] for z in protected]==['优先保留','建议保留']
    y['protect']=['已编辑']
    x['locked']=True
    g,m=call([x,y],[score(a,v(20)),score(a+2,v(20)+.31*v(31),sharp=.66)])
    assert g[0]['items'][0]['tag']=='上轮已保留'
    assert g[0]['items'][1]['tag']=='建议保留'
    y['locked']=True
    assert call([x,y],[score(a,v(20)),score(a+2,v(20))])[0]==[]
    for seq in range(2,53):
        rs=[row(i,burst='appleburst',finger='common') for i in range(seq)]
        g,m=call(rs,[])
        assert m['items']==len(rs) and all(x['kind']=='连拍' for x in g)
    rs=[row(4,burst='false',finger='sample'),row(9,burst='false',finger='sample')]
    assert call(rs,[])[0][0]['kind']=='相同'
    mixed,metrics=call(rs+[row(21)],[score(a,v(1)),score(a,v(1)),score(a+5,v(1)+.13*v(12))])
    assert mixed[0]['kind']=='相似' and metrics['items']==3 and metrics['metadataItems']==2
    assert metrics['features']==3 and metrics['pixels']==3
    weighted,metrics=call([row(i,finger='original' if i<7 else 'copy') for i in range(14)],[score(a,v(1))]*14)
    assert len(weighted)==2 and metrics['items']==14
    assert not call([row(1),row(2)],[score(a*0,v(1)),score(a*0,v(1))])[0]
    rs[0]['protect']=['实况']
    assert call(rs,[])[0][0]['kind']=='相似'
    rs[0]['bytes']=78
    assert not call(rs,[])[0]
    assert _cluster(3,[(0,0,1),(.4,1,2)]) == [[0,1]]
    d0=v(50)
    d1=d0+.3*v(1)
    d2=d0+.65*v(1)
    g,m=call([row(i) for i in range(3)],[score(a,d0),score(a+8,d1),score(a+16,d2)])
    assert len(g)==1 and m['items']==2
    try:call([row(1),row(1)],[])
    except ValueError:pass
    else:raise RuntimeError('Duplicate input not rejected')
    print('Synthetic checks passed',flush=True)

def benchmark(n):
    rng=np.random.default_rng(341)
    rows=[];scores=[]
    for i in range(n):
        r=row(i,t=1_700_000_000+20*i)
        if i%10==0:
            a=rng.integers(20,225,size=(32,32,3),dtype=np.uint8)
            f=rng.standard_normal(768,dtype='f')
            scores.append(score(a,f))
        elif i%10 in (1,2):
            scores.append(score(a+4,f+.21*rng.standard_normal(768,dtype='f')))
        else:scores.append(score(rng.integers(0,255,size=(32,32,3),dtype=np.uint8),rng.standard_normal(768,dtype='f')))
        rows.append(r)
    t=time.perf_counter()
    g,m=call(rows,scores)
    print(len(rows),'rows grouped in',round(time.perf_counter()-t,2),'s, peak RSS',round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6,1),'MB',m)
    assert m['items']==3*n//10
    assert m['groups']==n//10

if __name__=='__main__':
    tests()
    if len(sys.argv)>1:benchmark(int(sys.argv[1]))
