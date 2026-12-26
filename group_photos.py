"""Private, in-memory grouping of non-screenshot photos. No I/O or cloud calls.

group(rows, scores) -> (ordered groups, aggregate counts)
regrade(groups, rows, scores) -> same groups, refreshed per-item advice in place

Vision rev. 2 features are unit-normalized for nearest-neighbor retrieval.
Only matching original-file fingerprints qualify for the static "相同" label.
Visual scores describe previews, never identity or deletion eligibility.
"""
from __future__ import annotations
import base64
import math
from collections import Counter, defaultdict
from itertools import combinations
import numpy as np

CAP = 12
# Bound candidate lists for dense, nearly identical scenes. This is not a limit
# on how many images are searched, only how many neighbors to test per image.
NEIGHBORS = 24
TIME_WINDOW = 120.0
DIM = 768


def _value(v, fallback=0.):
    try:
        y = float(v)
        return y if math.isfinite(y) else fallback
    except (ValueError, TypeError, OverflowError):
        return fallback


def _token(v):
    if isinstance(v, bytes):
        return v.hex() if any(v) else ''
    if not isinstance(v, str):
        return ''
    key = v.strip()
    if (not key.strip('0-{} ') or
            key.lower() in ('true','false','none','unknown','null','nil','n/a','-','1')):
        return ''
    return key


def _fingerprint(row):
    # Reject conflicts in known original sizes, even if a provider reused an id.
    fp = _token(row.get('finger'))
    b = int(_value(row.get('bytes')))
    return (fp, b) if fp and b > 0 else None


def _vector(score):
    v = score.get('feature')
    if v is None:
        return None
    try:
        if isinstance(v, (str, bytes)):
            v = np.frombuffer(base64.b64decode(v, validate=True), dtype='<f4')
        else:
            v = np.asarray(v, dtype=np.float32).ravel()
        if v.size != DIM or not np.isfinite(v).all():
            return None
        n = float(np.linalg.norm(v))
        if not 1e-6 < n < 1e6:
            return None
        return v / n
    except (ValueError, TypeError, OverflowError):
        return None


def _pixels(score):
    p = score.get('px')
    if p is None:
        return None
    try:
        if isinstance(p, str):
            if len(p) != 4096:
                return None
            p = np.frombuffer(base64.b64decode(p, validate=True), dtype=np.uint8)
        p = np.asarray(p)
        if p.size != 32*32*3:
            return None
        p = p.reshape(32,32,3)
        if p.dtype == np.uint8:
            return p
        if not np.isfinite(p).all() or p.max() > 255 or p.min() < 0:
            return None
        if p.dtype.kind == 'f' and p.max() <= 1.0:
            p = np.rint(p*255)
        return p.astype(np.uint8)
    except (ValueError, TypeError, OverflowError):
        return None


def _normalize(matrix):
    norms = np.sqrt(np.einsum('ij,ij->i',matrix,matrix))
    matrix /= np.maximum(norms,1e-6)[:,None]
    return norms


def _visuals(rows, scores):
    n = len(rows)
    rgb = np.zeros((n,32,32,3),np.uint8)
    vec = np.zeros((n,DIM),np.float32)
    have_v = np.zeros(n,bool)
    have_p = np.zeros(n,bool)
    for i,r in enumerate(rows):
        s = scores.get(r['id']) or {}
        p, v = _pixels(s), _vector(s)
        if p is not None:
            rgb[i],have_p[i] = p,True
        if v is not None:
            vec[i],have_v[i] = v,True

    # Fine gradients distinguish a repeated layout from a similarly colored
    # image. Coarse luminance provides a separate path if Vision is unavailable.
    coarse = np.zeros((n,64),np.float32)
    grad = np.zeros((n,480),np.float32)
    for a in range(0,n,512):
        block = slice(a,a+512)
        b = rgb[block]
        y = np.einsum('nhwc,c->nhw', b, np.array([.299,.587,.114],np.float32))
        y = y.reshape(-1,16,2,16,2).mean(axis=(2,4))
        grad[block,:240] = np.diff(y,axis=1).reshape(-1,240)
        grad[block,240:] = np.diff(y,axis=2).reshape(-1,240)
        low = y.reshape(-1,8,2,8,2).mean(axis=(2,4)).reshape(-1,64)
        coarse[block] = low-low.mean(axis=1,keepdims=True)
    contrast = _normalize(coarse)/8
    edge_strength = _normalize(grad)/math.sqrt(480)
    textured = (contrast > 6.0) & (edge_strength > 2.8)
    return rgb,vec,have_v,have_p,coarse,grad,textured


def _neighbors(matrix, valid, threshold, size):
    # Exact blocked inner products across all dates. No n×n allocation.
    index = np.flatnonzero(valid).astype(np.int64)
    if len(index) < 2:
        return
    data = matrix if len(index)==size else matrix[index]
    for a in range(0,len(index),256):
        with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
            similarities = data[a:a+256] @ data.T
        for j,s in enumerate(similarities):
            x = index[a+j]
            s[a+j] = -2
            found = np.flatnonzero(s >= threshold)
            if not found.size:
                continue
            if found.size > NEIGHBORS:
                take = np.argpartition(-s[found],NEIGHBORS-1)[:NEIGHBORS]
                found = found[take]
            y = index[found]
            yield np.minimum(x,y)*size + np.maximum(x,y)
        del similarities


def _pairs(times,vec,have_v,coarse,textured):
    n = len(times)
    index = np.arange(n,dtype=np.int64)
    candidates = []
    for k in range(1,min(n,NEIGHBORS+1)):
        ok = (times[:-k]>0) & ((times[k:]-times[:-k])<=TIME_WINDOW)
        j = index[:-k][ok]
        if j.size:
            candidates.append(j*n+j+k)
    candidates.extend(_neighbors(vec,have_v,1-.5*.465**2,n))
    candidates.extend(_neighbors(coarse,textured,.915,n))
    if not candidates:
        return np.empty(0,np.int64)
    return np.unique(np.concatenate(candidates))


def _edges(rows, times, rgb, vec, have_v, have_p, coarse, grad, textured, pairs):
    n = len(rows)
    aspect = np.array([_value(r.get('w'))/max(1.,_value(r.get('h'))) for r in rows])
    flat = ~np.any(coarse, axis=1) & ~np.any(grad, axis=1)
    for a in range(0,len(pairs),1024):
        i,j = np.divmod(pairs[a:a+1024],n)
        dt = np.where(times[i]>0, times[j]-times[i], np.inf)
        ar = np.minimum(aspect[i],aspect[j])/np.maximum(.001,np.maximum(aspect[i],aspect[j]))
        has_v = have_v[i] & have_v[j]
        has_p = have_p[i] & have_p[j]
        texture = textured[i] & textured[j]
        def dot(matrix):
            return np.einsum('ij,ij->i',matrix[i],matrix[j])
        corr = dot(coarse)
        edge = dot(grad)
        d = np.where(has_v, np.sqrt(np.maximum(0.,2.-2.*dot(vec))), 2.)
        delta = np.abs(np.subtract(rgb[i],rgb[j],dtype=np.int16))
        mad = delta.mean(axis=(1,2,3))/255.
        change = (delta.sum(axis=3,dtype=np.int16)>114).mean(axis=(1,2))
        del delta

        # The global pass is stricter than a burst. Require both coarse scene
        # agreement and limited pixel motion. Similar colors alone never suffice.
        global_v = ((d<.35) & (mad<.116) & (change<.27) & (ar>.76)) | (
                    (d<.205) & (mad<.165) & (change<.43) & (ar>.68))
        local_v = ((dt<=120) & (d<.435) & (mad<.17) & (change<.445)) | (
                   (dt<=12) & (d<.56) & (mad<.235) & (change<.63)) | (
                   (dt<=6) & (d<.67) & (mad<.137) & (change<.31)) | (
                   (dt<=2.5) & (d<.71) & (mad<.215) & (change<.56) & (ar>.90))
        # With an available embedding, do not let pixel matches override major
        # semantic differences except for nearly indistinguishable previews.
        global_p = texture & (ar>.88) & (
            ((corr>.955) & (edge>.74) & (mad<.069) & (change<.125) & (~has_v | (d<.48))) |
            ((corr>.985) & (edge>.88) & (mad<.112) & (change<.22) & (~has_v | (d<.38))) |
            ((corr>.996) & (edge>.985) & (mad<.015) & (change<.009)))
        local_p = texture & (ar>.83) & (~has_v | (d<.72)) & (
            ((dt<=120) & (corr>.86) & (edge>.48) & (mad<.115) & (change<.26)) |
            ((dt<=12) & (corr>.72) & (edge>.26) & (mad<.165) & (change<.42)) |
            ((dt<=3) & (corr>.58) & (edge>.12) & (mad<.183) & (change<.50)))
        ok = has_p & ~flat[i] & ~flat[j] & (global_p | local_p | global_v | local_v)
        # A feature-only row can still be compared cautiously. No metadata-only
        # temporal grouping or solid-color pixel matching.
        ok |= ~has_p & has_v & ((d<.17) | ((dt<=10)&(d<.35)))
        closeness = np.where(has_v,d,.85*np.sqrt(np.maximum(0.,2.-2.*corr)))
        costs = .58*closeness + .85*mad + .22*change + .08*(~has_v) + .10*(~has_p)
        for x in np.flatnonzero(ok):
            yield round(float(costs[x]),6),int(i[x]),int(j[x])


def _cluster(n, accepted, weights=None):
    # Greedy complete-link merges. An A↔B↔C chain is not a valid group when
    # A and C have little in common. Group size is also bounded for review.
    links = [set() for _ in range(n)]
    for _,i,j in accepted:
        links[i].add(j)
        links[j].add(i)
    members = [{i} for i in range(n)]
    sizes = list(weights) if weights is not None else [1]*n
    for _,i,j in sorted(accepted):
        a,b = members[i],members[j]
        if a is b or sizes[i]+sizes[j]>CAP:
            continue
        if not all(b<=links[k] for k in a):
            continue
        total = sizes[i]+sizes[j]
        a.update(b)
        for k in a:
            sizes[k] = total
        for k in b:
            members[k]=a
    return [sorted(g) for i,g in enumerate(members) if len(g)>1 and min(g)==i]


def _split(items):
    # Split unusually long native bursts evenly, never leaving a singleton.
    count = (len(items)+CAP-1)//CAP
    for k in range(count):
        yield items[k*len(items)//count:(k+1)*len(items)//count]


def _span(rs):
    a,b = _value(rs[0].get('t')),_value(rs[-1].get('t'))
    return b-a if 0<a<=b else math.inf


def _when(dt):
    if dt < 1: return '拍摄间隔不到 1 秒'
    if dt < 60: return f'拍摄跨度 {dt:.1f} 秒'.replace('.0 秒',' 秒')
    if dt < 3600: return f'拍摄跨度约 {max(1,round(dt/60))} 分钟'
    if dt < 86400: return f'拍摄跨度约 {max(1,round(dt/3600))} 小时'
    if math.isfinite(dt): return f'拍摄跨度约 {round(dt/86400):,} 天'
    return '按预览画面比较'


def _highlights(r,s,px,v):
    faces = s.get('faces')
    return dict(id=r['id'], t=_value(r.get('t')), protect=r.get('protect') or [],
        locked=bool(r.get('locked')), v=v,px=px,
        pixels=_value(r.get('w'))*_value(r.get('h')),
        static=None if {'已编辑','实况'} & set(r.get('protect') or []) else _fingerprint(r),
        utility=bool(s.get('utility')), faces=faces,
        faceQuality=_value(s.get('faceQuality'),None),
        aesthetic=_value(s.get('aesthetic')), sharp=_value(s.get('sharp')),
        dark=_value(s.get('dark')), bright=_value(s.get('bright')))


def _close(a,b):
    # A static checksum match survives differences in thumbnail decoding or
    # missing quality measurements. Edited/live items always need visual checks.
    if a['static'] and a['static']==b['static']:
        return -1.
    if a['px'] is None or b['px'] is None or a['faces']!=b['faces'] or a['utility'] or b['utility']:
        return None
    delta = np.abs(np.subtract(a['px'],b['px'],dtype=np.int16))
    mad = delta.mean()/255.
    change = (delta.sum(axis=2)>114).mean()
    dt = abs(a['t']-b['t']) if min(a['t'],b['t'])>0 else math.inf
    if a['v'] is None or b['v'] is None:
        # Permit comparison of very close visual matches, not quality ranking.
        return .38 if mad<.043 and change<.06 else None
    d = float(np.linalg.norm(a['v']-b['v']))
    # A person changing position can coincide with a good sharpness score.
    # When the visual shift is pronounced we avoid substituting one pose for another.
    if a['faces'] and (change>.38 or (change>.24 and d>.35)):
        return None
    if ((d<.405 and mad<.128 and change<.29) or
            (dt<=12 and d<.47 and mad<.185 and change<.46)):
        return d
    return None


def _grade(x,cluster):
    peak=max(t['sharp'] for t in cluster)
    focus=min(1.,x['sharp']/max(.01,peak))
    exposure=1.-min(.90,x['dark']+x['bright'])
    score=(x['aesthetic']+1)*.50*.38+focus*.45+exposure*.17
    if all(t['faceQuality'] is not None for t in cluster):
        score=score*.50+.50*x['faceQuality']
    return int(x['locked']),int('收藏' in x['protect']),int('已编辑' in x['protect']),score


def _why(x,y):
    if x['faceQuality'] is not None and y['faceQuality'] is not None and x['faceQuality']>y['faceQuality']+.055:
        return '人脸拍摄质量评分更高'
    if x['sharp']>y['sharp']*1.13: return '预览里的边缘更清楚'
    if y['dark']+y['bright']>x['dark']+x['bright']+.07: return '过暗或过亮的区域较少'
    if x['aesthetic']>y['aesthetic']+.08: return '画面整体评分略高'
    return ''


def _uncertain(x,data):
    """State the actual limit of the comparison rather than guessing a pose."""
    if x['px'] is None:
        return '预览不完整，请打开 iCloud 看细节。'
    if x['utility']:
        return '像是资料图，文字或数字可能不同。'
    if x['faces'] is not None and any(
        y['faces'] is not None and y['faces']!=x['faces'] for y in data
    ):
        return '检测到的人脸数不同，请看看有没有人没拍全。'
    if '实况' in x['protect']:
        return '静态预览看不到实况动作，也听不到声音。'
    if x['faces']:
        return '人像画面有变化，表情和动作请你比较。'
    if len(data)==1:
        return '只看到这一帧，请在图库里查看整组。'
    if x['v'] is None or any(y['px'] is None for y in data):
        return '可比较的细节有限，没法可靠选出一张。'
    if any(y['utility'] for y in data):
        return '同组可能包含资料，请核对细小文字。'
    return '画面有差别，请对比构图和拍到的细节。'


def _representative(subset):
    """Return a recommendation and distinguish a weak tie from a quality lead."""
    order=sorted(subset,key=lambda x:_grade(x,subset),reverse=True)
    best,runner=order[:2]
    if best['locked'] or {'收藏','已编辑'} & set(best['protect']):
        return best,None,None
    if best['static'] and all(x['static']==best['static'] for x in subset):
        # The static source is shared. Never rank copies by render sharpness.
        rep=next((x for x in subset if x['px'] is not None),subset[0])
        return rep,'建议保留','静态原图指纹一致，建议留这份作代表。'
    score=lambda x:_grade(x,subset)[-1]
    lead=score(best)-score(runner)
    measured=all(x['v'] is not None and x['sharp']>0 for x in subset)
    why=_why(best,runner)
    note='实况片段请另看。' if '实况' in best['protect'] else (
         '表情请你定。' if best['faces'] else '建议先留这张。')
    if lead>.025 and measured and why:
        return best,'优先保留',why+'，'+note
    # Do not advise keeping a small export just because it tied a full-size
    # source. Prefer the larger version only if the visual scores are close.
    eligible=[x for x in subset if score(best)-score(x)<=.025]
    largest=max(eligible,key=lambda x:x['pixels'])
    if (len(eligible)>1 and min(x['pixels'] for x in eligible)>0 and
            largest['pixels']>1.25*min(x['pixels'] for x in eligible)):
        return largest,'建议保留','画面相近，这张像素更多，方便放大。'
    if '实况' in best['protect']:
        why='静态画面接近，先留这张作代表。实况片段请另看。'
    elif best['faces']:
        why='人像画面接近，先留这张作代表。表情请你定。'
    else:
        why='画面相近，没看出明显优劣，先留这张作代表。'
    return best,'建议保留',why


def _fallback_pick(data):
    """Pick a review starting point only when the normal comparisons abstain."""
    candidates=[x for x in data if not x['locked']]
    if not candidates:
        return None
    visible=[x for x in candidates if x['px'] is not None]
    pool=visible or candidates
    # Avoid favoring an unmeasured frame for apparently perfect exposure.
    measured=[x for x in pool if x['sharp']>0]
    pool=measured or pool
    grades={x['id']:_grade(x,pool)[-1] for x in pool}
    peak=max(grades.values())
    tied=[x for x in pool if peak-grades[x['id']]<=.025]
    # Near ties favor detail, then a central moment in the sequence.
    center=sorted(x['t'] for x in pool)
    mid=(center[(len(center)-1)//2]+center[len(center)//2])/2
    return min(tied,key=lambda x:(-x['pixels'],-grades[x['id']],abs(x['t']-mid),x['id']))


def _annotate(data):
    # Cluster only for independent display suggestions. Original group
    # membership, group numbers, item order and previous choices remain intact.
    edges=[]
    for i,j in combinations(range(len(data)),2):
        d=_close(data[i],data[j])
        if d is not None:edges.append((d,i,j))
    subsets=_cluster(len(data),edges)
    advice={}
    for x in data:
        if x['locked']:
            tag,why='上轮已保留','已按你的选择保留，本轮仅作对照。'
        elif '收藏' in x['protect']:
            tag,why='优先保留','你已收藏这张照片。'
        elif '已编辑' in x['protect']:
            tag,why='建议保留','这张有编辑记录，建议保留修改后的版本。'
        else:
            tag,why='需要你挑',_uncertain(x,data)
        advice[x['id']]=dict(tag=tag,reason=why)
    for sub in subsets:
        subset=[data[k] for k in sub]
        best,recommendation,reason=_representative(subset)
        if recommendation:
            advice[best['id']]=dict(tag=recommendation,reason=reason)
        for x in subset:
            if x is best or x['locked'] or {'已编辑','收藏'} & set(x['protect']):
                continue
            ref=best['id']
            if x['static'] and x['static']==best['static']:
                tag,why='对比核对',f'与 {ref} 静态原图指纹一致，可核对日期。'
            elif '实况' in x['protect']:
                tag,why='需要你挑',f'与 {ref} 画面相近，请另看实况动作和声音。'
            elif '已编辑' in best['protect']:
                tag,why='需要你挑',f'{ref} 有编辑记录，请核对两版的变化。'
            else:
                extra='请比较表情和动作。' if x['faces'] else '请比较细节。'
                tag,why='对比核对',f'与 {ref} 画面接近，'+extra
            advice[x['id']]=dict(tag=tag,reason=why)
    # A stronger rendering is useful as a starting point even when the
    # individual expressions are different. Do not suppress any other frame.
    if (len(data)>=2 and all(z['tag']=='需要你挑' for z in advice.values())
        and len({x['faces'] for x in data})==1 and data[0]['faces'] is not None
        and all(x['px'] is not None and x['v'] is not None and x['sharp']>0
                and not x['utility'] and not x['locked'] and not x['protect'] for x in data)
        and max(x['t'] for x in data)-min(x['t'] for x in data)<=12):
        top=sorted(data,key=lambda x:_grade(x,data),reverse=True)
        x,y=top[:2]
        lead=_grade(x,data)[-1]-_grade(y,data)[-1]
        strong=_why(x,y)
        near=all(float(np.linalg.norm(x['v']-j['v']))<.63 for j in top[1:])
        if strong and near and lead>.027:
            note='表情和动作请另挑。' if x['faces'] else '其他构图请单独看。'
            advice[x['id']]=dict(tag='建议保留',reason=strong+'，'+note)
    if not any(z['tag'] in ('优先保留','建议保留') for z in advice.values()):
        pick=_fallback_pick(data)
        if pick is not None:
            advice[pick['id']]=dict(tag='参考推荐',reason='先留这张作代表。'+_uncertain(pick,data))
    return advice


def regrade(groups,rows,scores):
    """Add or refresh only display advice, after optional quality measurements."""
    byid={r['id']:r for r in rows}
    for g in groups:
        data=[]
        for item in g['items']:
            key=item['id']
            s=scores.get(key) or {}
            data.append(_highlights(byid[key],s,_pixels(s),_vector(s)))
        advice=_annotate(data)
        for item in g['items']:
            item.update(advice[item['id']])
    return groups


def group(rows,scores):
    """Return mutually disjoint review groups and non-identifying aggregate metrics."""
    ordered=sorted(rows,key=lambda r:(_value(r.get('t')),r['id']))
    if len({r['id'] for r in ordered})!=len(ordered):
        raise ValueError('Photo ids must be unique')
    assigned=set()
    results=[]
    def add(sub,kind,reason):
        if len(sub)<2 or all(r.get('locked') for r in sub):return
        for r in sub:
            if r['id'] in assigned:raise ValueError('Unexpected overlapping groups')
            assigned.add(r['id'])
        results.append((kind,reason,sub))

    # Keep a searchable representative for each group of interchangeable
    # static originals so a resized export can still find its source images.
    copies={}
    tails=set()
    exact_reason='静态原图指纹与大小一致，仍请核对日期和编辑记录。'
    for exact in (False,True):
        buckets=defaultdict(list)
        for r in ordered:
            if r['id'] in assigned:continue
            token=_fingerprint(r) if exact else _token(r.get('burst'))
            if token:buckets[token].append(r)
        for seq in buckets.values():
            if len(seq)<2:continue
            for j,sub in enumerate(_split(seq)):
                if not exact:
                    kind='连拍'
                    reason='iCloud 连拍标识一致，请对比动作和表情。'
                elif any({'实况','已编辑'} & set(r.get('protect') or []) for r in sub):
                    kind='相似'
                    reason='静态原图指纹一致，实况片段或编辑效果可能不同。'
                else:
                    kind='相同'
                    reason=exact_reason
                    if len(seq)<CAP and not all(r.get('locked') for r in sub):
                        def present(r):
                            s=scores.get(r['id']) or {}
                            return (_pixels(s) is not None, _vector(s) is not None, bool(r.get('locked')))
                        key=max(sub,key=present)['id']
                        copies[key]=sub
                        tails.update(r['id'] for r in sub if r['id']!=key)
                        continue
                if len(seq)>CAP:
                    reason=f'共 {len(seq):,} 张，分段查看第 {j+1} 段。'+reason
                add(sub,kind,reason)
    reserved=len(assigned)+sum(map(len,copies.values()))
    pool=[r for r in ordered if r['id'] not in assigned and r['id'] not in tails]
    weights=[len(copies.get(r['id'],[r])) for r in pool]
    times=np.asarray([_value(r.get('t')) for r in pool],np.float64)
    rgb,vec,have_v,have_p,coarse,grad,textured=_visuals(pool,scores)
    pairs=_pairs(times,vec,have_v,coarse,textured)
    accepted=[(cost,i,j) for cost,i,j in _edges(pool,times,rgb,vec,have_v,have_p,coarse,grad,textured,pairs)
              if cost<.285 or weights[i]==weights[j]==1]
    candidates=len(pairs)
    vf,pf=int(have_v.sum()),int(have_p.sum())
    for r in ordered:
        if r['id'] in assigned or r['id'] in tails:
            s=scores.get(r['id']) or {}
            vf+=int(_vector(s) is not None)
            pf+=int(_pixels(s) is not None)
    del rgb,vec,have_v,have_p,coarse,grad,textured,pairs
    for cluster in _cluster(len(pool),accepted,weights):
        blocks=[copies.get(pool[k]['id'],[pool[k]]) for k in cluster]
        sub=sorted((r for block in blocks for r in block),key=lambda r:(_value(r.get('t')),r['id']))
        dt=_span(sub)
        repeated=[block for block in blocks if len(block)>1]
        if repeated:
            kind='相似'
            if len(repeated)==1:
                ids='、'.join(r['id'] for r in repeated[0])
                reason=f'{ids} 的静态原图指纹一致。其余仅画面相近，请单独核对。'
            else:
                reason=f'含 {len(repeated)} 组静态原图指纹一致的照片。组间仅画面相近，请分别核对。'
        elif dt<=12:
            kind='连拍候选'
            reason=_when(dt)+'，画面相近。请对比动作和构图。'
        else:
            kind='相似'
            reason=_when(dt)+'，静态画面相近。请核对细节。'
        add(sub,kind,reason)
    for key,sub in copies.items():
        if key not in assigned:
            add(sub,'相同',exact_reason)
    # Keep adjacent moments together within each section for easier human review.
    priority={'相同':0,'连拍':1,'连拍候选':2,'相似':3}
    results.sort(key=lambda g:(priority[g[0]],-_value(g[2][-1].get('t')),g[2][0]['id']))
    groups=[dict(id=f'G{seq:04}',kind=k,reason=reason,items=[{'id':r['id']} for r in sub])
            for seq,(k,reason,sub) in enumerate(results,1)]
    regrade(groups,ordered,scores)
    locked=sum(bool(r.get('locked')) and r['id'] in assigned for r in ordered)
    counts=Counter(g['kind'] for g in groups)
    bykind={kind:dict(groups=counts[kind],items=sum(len(g['items']) for g in groups if g['kind']==kind))
            for kind in priority}
    metrics=dict(photos=len(ordered),features=vf,pixels=pf,metadataItems=reserved,
                 testedPairs=candidates,matchedPairs=len(accepted),groups=len(groups),
                 items=len(assigned),locked=locked,selectable=len(assigned)-locked,
                 ungrouped=len(ordered)-len(assigned),byKind=bykind)
    return groups,metrics
