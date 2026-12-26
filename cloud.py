"""Read-only iCloud source. One temporary client profile per run."""
import tempfile,logging,io
from urllib.parse import urlsplit,urljoin
from PIL import Image, ImageOps
from iso3166 import countries_by_alpha2, countries_by_alpha3
from pyicloud import PyiCloudService
from entry import ask


def account_region(value):
    """Return an endpoint group only for a recognized account country."""
    if not isinstance(value, str) or not value.isascii():
        return None
    code = value.strip().upper()
    country = countries_by_alpha2.get(code) or countries_by_alpha3.get(code)
    if country is None:
        return None
    return 'cn' if country.alpha2 == 'CN' else 'global'


def ask_region():
    print('没能识别 Apple 账户地区。请按账户设置选择。', flush=True)
    while True:
        answer = ask('1 中国大陆    2 其他地区    回车退出').strip()
        if not answer:
            raise KeyboardInterrupt
        if answer in ('1', '2'):
            return 'cn' if answer == '1' else 'global'


class AutoRegionService(PyiCloudService):
    """Adapter for pyicloud 2026.12.4, used only with a new temporary profile."""
    _region_selected = False

    def choose_region(self):
        return ask_region()

    def _authenticate_with_token(self, require_trust=True):
        # pyicloud calls this once before sign-in, with no token, then again
        # after Apple ID verification (including 2FA) before iCloud accountLogin.
        # Let the library handle the initial no-token call unchanged.
        if not self._region_selected and self.session.data.get('session_token'):
            region = account_region(self.session.data.get('account_country')) or self.choose_region()
            self._is_china_mainland = region == 'cn'
            self._setup_endpoints()
            self.session.headers.update({
                'Origin': self._home_endpoint,
                'Referer': self._home_endpoint + '/',
            })
            self._region_selected = True
        return super()._authenticate_with_token(require_trust=require_trust)


def preview(asset,screen,web):
    import requests
    resources=asset.resources
    original=resources.get('original')
    for key in (('medium','thumb') if screen else ('thumb','medium')):
        part=resources.get(key)
        if not part or not part.url or not 0<(part.size or 0)<=1850000:continue
        if original and original.url==part.url:continue
        url=part.url
        try:
            for _ in range(4):
                u=urlsplit(url)
                if u.scheme!='https' or u.username or u.port not in (None,443):break
                if not (u.hostname or '').endswith(('.icloud-content.com','.icloud-content.com.cn','.icloud.com.cn','.icloud.com')):break
                # Reuse transport only. Never send cookies from previous previews.
                web.cookies.clear()
                with web.get(url,stream=True,allow_redirects=False,timeout=(8,20)) as r:
                    if r.is_redirect:
                        url=urljoin(url,r.headers['Location'])
                        continue
                    if getattr(r,'status_code',None)==429:
                        raise PreviewLimit()
                    r.raise_for_status()
                    raw=r.raw.read(part.size+1)
                    if len(raw)>part.size:break
                    with Image.open(io.BytesIO(raw)) as im:
                        if max(im.size)>5500:break
                        img=ImageOps.exif_transpose(im).convert('RGB')
                        img.thumbnail((1000,1200))
                        img.info.clear()
                        buf=io.BytesIO()
                        img.save(buf,'JPEG',quality=90)
                        return buf.getvalue()
        except (requests.RequestException,OSError,ValueError):
            continue


class PreviewLimit(Exception):
    pass


def read_diagnostic(error):
    # Only fixed categories and source line numbers, never exception text or paths.
    import traceback
    from pathlib import Path
    sources={'cloud.py':'读取图库','photodetox.py':'整理照片','streaming.py':'生成预览',
             'group_photos.py':'比对照片','vision.py':'分析图片','screenlabels.py':'分类截图'}
    where='读取照片'
    for frame,line in traceback.walk_tb(error.__traceback__):
        name=Path(frame.f_code.co_filename).name
        if name in sources:
            where=f'{sources[name]} {line}'
    kind=type(error).__name__
    if kind not in ('ValueError','TypeError','KeyError','IndexError','AttributeError','OSError',
                    'RuntimeError','FileNotFoundError','PermissionError','PhotosApiError',
                    'PyiCloudAPIResponseException','JSONDecodeError','OverflowError','ProtocolError'):
        kind='Other'
    return f'{where} · {kind}'


def scan_status(error):
    return str(getattr(getattr(error,'response',None),'status_code',None)
               or getattr(error,'status',None) or getattr(error,'code',''))


def needs_auth(error):
    from pyicloud import exceptions as e
    from pyicloud.services.photos.client import PhotosAuthError
    return scan_status(error)=='401' or isinstance(error,(
        PhotosAuthError,e.PyiCloudAuthRequiredException,e.PyiCloudAccountLockedException,
        e.PyiCloudAcceptTermsException,e.PyiCloud2SARequiredException,e.PyiCloudSecurityKeyException))


def retry_delay(error):
    from math import ceil, isfinite
    from pyicloud.services.photos.client import PhotosRateLimited, CloudKitRateLimited
    if scan_status(error)!='429' and not isinstance(error,(PhotosRateLimited,CloudKitRateLimited,PreviewLimit)):
        return 0
    delay=getattr(error,'retry_after',None)
    if not isinstance(delay,(int,float)) or not isfinite(delay):
        return 60
    return max(60,ceil(delay))


def failure_message(error, stage):
    # Provider errors may contain private URLs or account details.
    from pyicloud import exceptions as e
    from requests import exceptions as net
    from pyicloud.services.photos.client import PhotosRateLimited, CloudKitRateLimited, PhotosAuthError
    status = getattr(getattr(error, 'response', None), 'status_code', None) or getattr(error,'status',None)
    if isinstance(error,(PhotosRateLimited,CloudKitRateLimited,PreviewLimit)):
        return 'iCloud 已限制请求频率，扫描已停止。请稍后再试。'
    if scan_status(error)=='429':
        return 'iCloud 已限制请求频率，请稍后再试。'
    if stage=='photos':
        if status==403:
            return 'iCloud 拒绝了此次照片访问（403）。请先在 iCloud 网页确认照片可访问。'
        if scan_status(error)=='401' or isinstance(error,PhotosAuthError):
            return '照片访问验证失败。请先在 iCloud 网页确认照片可访问。'
        if isinstance(status,int) and 500<=status<=599:
            return f'iCloud 服务暂时出错（{status}），请稍后再试。'
    if isinstance(error, (net.Timeout, net.ConnectionError, e.PyiCloudConnectionException, e.PyiCloudServiceUnavailable)):
        return '暂时连不上 iCloud，请检查网络后稍后再试。'
    if isinstance(error, e.PyiCloudAccountLockedException):
        return 'Apple 账户已锁定，请先在 Apple 官方渠道恢复账户。'
    if isinstance(error, e.PyiCloudAcceptTermsException):
        return '请先在 Apple 设备上查看新的 iCloud 条款，再重新启动。'
    if isinstance(error, (e.PyiCloudSecurityKeyException, e.PyiCloud2SARequiredException)):
        return '暂不支持这个账户的验证方式。请保留现有安全设置。'
    if isinstance(error, (e.PyiCloudNoTrustedNumberAvailable, e.PyiCloudTrustedDevicePromptException)):
        return '无法发起验证，请检查受信任的设备或电话号码。'
    if isinstance(error, (e.PyiCloudPCSTimeoutException, e.PyiCloudTrustedDeviceVerificationException)):
        return '设备验证未完成，请查看受信任设备上的提示后重试。'
    if isinstance(error, e.PyiCloudServiceNotActivatedException):
        return '无法访问 iCloud 照片，请确认这个账户已开启 iCloud 照片。'
    if stage == 'photos' and isinstance(error, e.PyiCloudAuthRequiredException):
        return '登录已失效，请重新登录。'
    return {
        'login':'未能登录 iCloud。请先在 Apple 官网确认账户可用，避免反复尝试密码。',
        'send':'未能发送验证码，请检查受信任设备，稍后重试。',
        'verify':'验证码未通过，请重新启动并使用最新的验证码。',
        'photos':'已登录，但读取照片失败。诊断信息为 '+read_diagnostic(error)+'。',
    }[stage]


from contextlib import contextmanager


@contextmanager
def session(region='auto', ui=None):
    logging.disable(logging.CRITICAL)
    if region not in ('auto', 'cn', 'global'):
        raise ValueError('不支持的地区选项')
    client = AutoRegionService if region == 'auto' else PyiCloudService
    if ui is not None and region=='auto':
        class BrowserClient(AutoRegionService):
            def choose_region(self):
                return ui.prompt('region')['region']
        client=BrowserClient
    with tempfile.TemporaryDirectory() as profile:
        api=None
        stage="login"
        try:
            if ui is not None:
                credentials=ui.prompt('login')
                user=credentials.pop('account')
                password=credentials.pop('password')
            else:
                print('登录前请注意 · PhotoDetox 是独立项目，使用 pyicloud 非官方接口。\n'
                      '自动访问可能违反 iCloud 服务条款，账户访问可能受限。详见 README。\n'
                      '仅登录自己的账户。密码和验证码只在此窗口输入，勿发给助手。\n'
                      '扫描不会删除照片。确认清理后会同步删除，请先备份。', flush=True)
                user=ask('Apple 账户（邮箱或手机号，留空退出）').strip()
                if not user:raise KeyboardInterrupt
                password=ask('Apple 密码（圆点显示）',True)
                if not password:raise KeyboardInterrupt
            api=client(user,password=password,china_mainland=region=='cn',cookie_directory=profile,
                       with_family=False,accept_terms=False,refresh_interval=None)
            del password
            if api.requires_2fa:
                stage='send'
                if not api.request_2fa_code():
                    if api.two_factor_delivery_method == 'security_key':
                        from pyicloud.exceptions import PyiCloudSecurityKeyException
                        raise PyiCloudSecurityKeyException('unsupported')
                    raise ValueError()
                stage='verify'
                code=ui.prompt('verify')['code'] if ui is not None else ask('请输入 Apple 验证码（留空退出）',True).strip()
                if not code:raise KeyboardInterrupt
                if not api.validate_2fa_code(code):raise ValueError()
                del code
            if api.requires_2sa:
                from pyicloud.exceptions import PyiCloud2SARequiredException
                raise PyiCloud2SARequiredException('unsupported')
            stage='photos'
            yield api
        except Exception as error:
            import errno
            if ui is not None and stage=='photos' and type(error) is RuntimeError and (
                str(error)=='这段时间没有找到照片，请换个日期范围。'
                or str(error).startswith(('没有找到可整理的 iCloud 照片。','图像分析失败，','画质评估失败'))
                or str(error).endswith('张照片的预览都没能读取，请检查网络后重试。')
            ):
                raise RuntimeError(str(error)+' 未修改图库。') from None
            if isinstance(error,OSError) and error.errno in (errno.ENOSPC,errno.EDQUOT):
                raise
            raise RuntimeError(failure_message(error,stage)+' 未修改图库。') from None
        finally:
            if api:
                try:
                    if not api.logout(keep_trusted=False,all_sessions=False,clear_local_session=True).get('remote_logout_confirmed'):
                        print('未确认远程退出。')
                except Exception:print('未确认远程退出。')


def library(region='auto'):
    with session(region) as api:
        yield from scan(api)


# Only constrain fields on the private scan copy of the pinned pyicloud album.
# Retain all identity, edit, preview and version fields needed for write checks.
SCAN_KEYS = """recordName recordType recordChangeTag masterRef itemType filenameEnc
    resOriginalWidth resOriginalHeight resOriginalFileType resOriginalRes
    resOriginalVidComplFileType isDeleted isExpunged isHidden adjustmentRenderType
    assetDate isFavorite burstId assetSubtypeV2
    resJPEGMedWidth resJPEGMedHeight resJPEGMedFileType resJPEGMedRes
    resJPEGThumbWidth resJPEGThumbHeight resJPEGThumbFileType resJPEGThumbRes""".split()


class ScanClient:
    def __init__(self,client):
        self.client=client

    def __getattr__(self,name):
        return getattr(self.client,name)

    def query(self,**params):
        params.setdefault('desired_keys',list(SCAN_KEYS))
        return self.client.query(**params)


def scan_period(scope, start=None, end=None, today=None):
    from datetime import date
    from calendar import monthrange
    today = today or date.today()
    if scope == 'custom':
        if not start or not end:
            raise ValueError('missing dates')
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if first > last or last > today:
            raise ValueError('invalid range')
        return first, last
    if start is not None or end is not None:
        raise ValueError('unexpected dates')
    if scope == 'all':
        return None
    months = {'1m':1,'3m':3,'6m':6,'1y':12}[scope]
    year, month = divmod(today.year*12 + today.month-1 - months, 12)
    return date(year, month+1, min(today.day, monthrange(year,month+1)[1])), today


# ALL_PHOTOS is newest first. Require two full 100-photo windows of
# dated older images before stopping, independent of network page boundaries.
OLDER_WINDOW = 200


def scan_images(album, period=None, stats=None):
    """Probe the other end once if the default index produced no matches."""
    from copy import copy
    from pyicloud.services.photos.constants import DirectionEnum
    counts = stats if stats is not None else {}
    counts.update(checked=0,invalid=0,matched=0,first=None,last=None,reverse=False)
    yield from dated_images(album,period,counts)
    if period and not counts['matched'] and getattr(album,'_direction',None)==DirectionEnum.DESCENDING:
        opposite=copy(album)
        opposite._direction=DirectionEnum.ASCENDING
        counts['reverse']=True
        yield from dated_images(opposite,period,counts)


def dated_images(album,period,counts):
    from copy import copy
    if getattr(album,'_client',None) is not None:
        album=copy(album)
        album._client=ScanClient(album._client)
    # A master may have multiple assets with different dates. Missing
    # assetDate also looks like 1970 in pyicloud. Never stop at one old row.
    from pyicloud.services.photos.mappers import record_field_value
    from datetime import datetime
    older = older_probe = 0
    for asset in album:
        if period and counts['reverse'] and not counts['matched'] and older_probe>=OLDER_WINDOW:
            break
        if asset.item_type != 'image':
            continue
        if period:
            older_probe+=1
            counts['checked']+=1
            record = getattr(asset, 'asset_record', None)
            if record is not None:
                raw = record_field_value(record, 'assetDate')
                if isinstance(raw, bool) or not isinstance(raw, (datetime, int, float)):
                    counts["invalid"]+=1
                    continue
            try:
                day = asset.asset_date.astimezone().date()
            except (ValueError, OverflowError, OSError):
                counts['invalid']+=1
                continue
            counts['first']=min(counts['first'] or day,day)
            counts['last']=max(counts['last'] or day,day)
            if day < period[0]:
                older += 1
                if older >= OLDER_WINDOW:
                    break
                continue
            older = 0
            if day > period[1]:
                continue
        counts['matched']+=1
        yield asset


def empty_message(period,counts):
    scope=' 至 '.join(map(str,period))
    if not counts.get('checked'):
        return 'iCloud 没有返回可读取的照片目录。'
    if not counts['first']:
        return f"检查了 {counts['checked']:,} 条记录，无法识别拍摄日期。"
    return (f"所选范围为 {scope}。已检查 {counts['checked']:,} 条记录，"
            f"拍摄日期从 {counts['first']} 到 {counts['last']}，"
            f"其中 {counts['invalid']:,} 条日期无法识别。")


def scan(api,period=None,stats=None):
    from pyicloud.services.photos.service import record_field_value as field
    from concurrent.futures import ThreadPoolExecutor
    from cleanup import identity
    account=identity(api)
    print('已登录，正在读取 iCloud 照片预览…',flush=True)
    import threading
    import requests
    from contextlib import ExitStack
    from pipeline import ordered, prefetch
    from contextlib import closing
    from pyicloud.services.photos.mappers import record_change_tag, record_name, record_record_type, record_zone
    album=api.photos.all
    local=threading.local()
    def worker():
        local.web=requests.Session()
        with guard:
            sessions.callback(local.web.close)
    def fetch(a):
        rec=a.asset_record
        shot=field(rec,'assetSubtypeV2')==3
        protect=[v for k,v in [('isFavorite','收藏'),('adjustmentRenderType','已编辑')] if field(rec,k)]
        if a.is_live_photo:protect.append('实况')
        w,h=a.dimensions
        zone=record_zone(rec) or album._library.zone_id
        safe=record_record_type(rec)=='CPLAsset' and zone.get('zoneName')=='PrimarySync' and not any(field(rec,k) for k in ('isHidden','isDeleted','isExpunged'))
        ref=[account,record_name(rec),record_change_tag(rec)] if safe else None
        return dict(_ref=ref,screen=shot,t=a.asset_date.timestamp(),w=w or 0,h=h or 0,bytes=a.size or 0,
                    protect=protect,url='',label=a.filename,burst=str(field(rec,'burstId') or '')),preview(a,shot,local.web)
    guard=threading.Lock()
    with ExitStack() as sessions, ThreadPoolExecutor(8,initializer=worker) as pool:
        with closing(prefetch(scan_images(album,period,stats))) as images:
            yield from ordered(pool,fetch,images,48)
