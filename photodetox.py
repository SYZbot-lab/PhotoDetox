"""PhotoDetox. Read-only iCloud photo review on macOS."""
import os, sys, json, hashlib, tempfile, subprocess, shutil
from pathlib import Path
from datetime import datetime
import vision, group_photos, screenlabels
from concurrent.futures import ThreadPoolExecutor
from pipeline import ordered

ROOT = Path(__file__).resolve().parent
os.umask(0o077)


class EmptyPeriod(RuntimeError):
    pass


def build(stream, dest, engine, demo=False, source=None, manifest=None, progress=None, recent=False, snapshots=None):
    with tempfile.TemporaryDirectory(prefix='photodetox-') as scratch:
        base=Path(scratch)
        (base/'preview').mkdir()
        if engine:
            runtime=ROOT/'.photodetox'
            exe=runtime/'vision'
            if Path(sys.prefix).resolve() != (runtime/'env').resolve() or not exe.is_file():
                exe=base/'vision'
                subprocess.run(['swiftc','-O',str(ROOT/'fast_vision.swift'),'-o',str(exe)],check=True)
            os.environ['PD_WORKER']=str(exe)
        photos,screens,scores=[],[],{}
        failed=0
        def prepare():
            nonlocal failed
            counters={'P':0,'S':0}
            for row,body in stream:
                if not body:
                    failed+=1
                    if progress:progress('scan',len(photos)+len(screens),failed)
                    continue
                prefix='S' if row.pop('screen') else 'P'
                counters[prefix]+=1
                key=prefix+f'{counters[prefix]:05d}'
                row.update(id=key,locked=False,date=datetime.fromtimestamp(row['t']).strftime('%Y-%m-%d %H:%M:%S'),
                           thumb='./previews/'+key+'.jpg')
                row.setdefault('burst','')
                row.setdefault('finger','')
                vision.joinpath(base,key).write_bytes(body)
                yield row

        def analyze(row):
            return row,vision.picture(base,row['id'])

        def quality(key):
            return key,vision.picture(base,key,True)

        workers=ThreadPoolExecutor(max_workers=2)
        graded=set()
        def compare(rows,final=False):
            groups,_=group_photos.group(rows,scores) if rows else ([],{})
            if engine:
                keys=[x['id'] for g in groups for x in g['items'] if x['id'] not in graded]
                for n,(key,extra) in enumerate(ordered(workers,quality,keys,6),1):
                    if 'error' in extra:raise RuntimeError('画质评估失败')
                    scores[key].update(extra)
                    graded.add(key)
                    if final and progress:progress('quality',len(photos)+len(screens),failed,completed=n,total=len(keys))
                group_photos.regrade(groups,rows,scores)
            return groups

        last_photo=last_screen=0
        next_review=200
        try:
            for row,score in ordered(workers,analyze,prepare(),6):
                key=row['id']
                shot=key.startswith('S')
                if 'error' in score or (engine and not shot and 'feature' not in score):
                    raise RuntimeError('图像分析失败，请检查系统版本和 Vision 支持。')
                scores[key]=score
                (screens if shot else photos).append(row)
                if shot:
                    row.update({k:v for k,v in score.items() if k in ('label','category')})
                    screenlabels.screen_class(row)
                count=len(photos)+len(screens)
                if progress:progress('scan',count,failed)
                if snapshots is not None and count==next_review:
                    batch=photos[last_photo:]
                    snapshots.publish(base,compare(batch),batch,screens[last_screen:],count)
                    last_photo,last_screen=len(photos),len(screens)
                    next_review+=500 if snapshots.version else 200
                if count%100==0:
                    print(f'已读取 {count:,} 张',flush=True)
            if not photos and not screens:
                if source == 'icloud' and not failed:
                    if recent:
                        raise EmptyPeriod('这段时间没有找到照片，请换个日期范围。')
                    raise RuntimeError('没有找到可整理的 iCloud 照片。仅保存在 iPhone 上的照片不会显示在这里。')
                raise RuntimeError(f'{failed:,} 张照片的预览都没能读取，请检查网络后重试。')
            if progress:progress('group',len(photos)+len(screens),failed)
            print('正在整理相似照片和截图…',flush=True)
            # The final pass always includes comparisons across early batches.
            groups=compare(photos,final=True)
            table={x['id']:x for x in photos+screens}
            for g in groups:
                for x in g['items']:
                    x.update(table[x['id']])
        finally:
            workers.shutdown(wait=True,cancel_futures=True)
            vision.stop()
            stream.close()
        if progress:progress('report',len(photos)+len(screens),failed)
        dest.mkdir(mode=0o700,parents=True,exist_ok=False)
        thumbs=dest/'previews'
        thumbs.mkdir()
        selected=[x for g in groups for x in g['items']]+screens
        refs={}
        digest=hashlib.sha256()
        for x in selected:
            key=x['id']
            refs[key]=x.pop('_ref',None)
            file=vision.joinpath(base,key)
            digest.update(file.read_bytes())
            digest.update((x['url']+x.get('label','')).encode())
            x['reason']+='  '+x.pop('label','')
            for name in ('finger','t','burst'):
                x.pop(name,None)
            shutil.copyfile(file,thumbs/file.name)
        catalog=dict(batch=('DEMO' if demo else 'PD')+digest.hexdigest()[:12],groups=groups,screens=screens,
                     asof='模拟图库 · 仅演示操作' if demo else datetime.now().strftime('%Y-%m-%d %H:%M'),
                     stats=dict(photos=len(table),unreadable=failed,source=source))
        if snapshots is not None:catalog['stats']['run']=snapshots.run
        if recent:catalog['stats']['recent']=recent
        if source=='icloud' and selected and manifest is not None:
            from cleanup import register
            register(dest,catalog,refs,manifest)
        raw=json.dumps(catalog,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
        page=(ROOT/'review.html').read_text().replace('__CATALOG__',raw)
        report=dest/'index.html'
        report.write_text(page)
        print(f'{len(groups):,} 组，{len(screens):,} 张截图，{failed:,} 张未读取')
        return report


if __name__=='__main__':
    import argparse,webbrowser
    ap=argparse.ArgumentParser()
    modes=ap.add_subparsers(dest='mode',required=True)
    icloud=modes.add_parser('icloud',help='读取 iCloud 照片预览')
    icloud.add_argument('region',choices=('auto','cn','global'),nargs='?',default='auto',
                        help='默认自动识别 Apple 账户地区')
    demo=modes.add_parser('demo',help='生成模拟核对单，仅用于测试')
    for mode in (icloud,demo):
        mode.add_argument('--out',type=Path)
    args=ap.parse_args()
    if args.mode=='demo':
        from sample import sample
        stream=sample()
    elif args.out:
        from cloud import library
        stream=library(args.region)
    base=Path.home()/'Library'/'Application Support'/'PhotoDetox'/'Reports' if args.mode=='icloud' else Path.cwd()
    dest=args.out or base/datetime.now().strftime('PhotoDetox-%Y%m%d-%H%M%S')
    if args.mode!='demo' and dest.resolve().is_relative_to(ROOT/'demo'):
        ap.error('演示目录禁止写入真实图库')
    if dest.exists():ap.error('请使用新目录')
    try:
        if args.mode=='icloud' and not args.out:
            from cloud import session, scan
            from local_review import serve
            manifest={}
            with session(args.region) as api:
                result=build(scan(api),dest,True,source='icloud',manifest=manifest)
                print(result)
                if manifest:
                    try:
                        serve(api,result,manifest)
                    except Exception:
                        raise SystemExit('本机选片服务已停止。若已提交清理，请先核对 iCloud。') from None
                    raise SystemExit(0)
        else:
            result=build(stream,dest,True,args.mode=='demo',source=args.mode)
    except KeyboardInterrupt:
        raise SystemExit('已取消，没有修改照片。') from None
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except OSError as error:
        import errno
        message = '无法读写本机文件，请检查目录权限和运行环境。'
        if error.errno in (errno.ENOSPC,errno.EDQUOT):
            message = 'Mac 可用空间不足，请腾出空间后重试。'
        raise SystemExit(message+' 未修改图库。') from None
    print(result)
    if not args.out:
        try:
            opened=webbrowser.open(result.resolve().as_uri())
        except (OSError,webbrowser.Error):
            opened=False
        if not opened:print('选片页已生成。请在访达中按 ⇧⌘G，粘贴上面的路径打开。')
