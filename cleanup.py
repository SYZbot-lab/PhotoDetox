"""User-operated handoff from a local report to a private iCloud session."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets

from pyicloud.common.cloudkit import CKModifyOperation, CKRecord, CKWriteRecord, CKZoneID, CKZoneIDReq
from pyicloud.services.photos.constants import PRIMARY_ZONE
from pyicloud.services.photos.mappers import record_field_value as field, record_zone

ROOT = Path.home() / 'Library/Application Support/PhotoDetox/Reports'
MODES = {'trash': '移到「最近删除」', 'permanent': '永久删除'}
ZONE = CKZoneIDReq(**PRIMARY_ZONE)


def require(ok):
    if not ok:
        raise ValueError('invalid or stale cleanup request')


def identity(api):
    value = str(api.data.get('dsInfo', {}).get('dsid', ''))
    return hashlib.sha256(value.encode()).hexdigest() if value.isdigit() else None


def layout(catalog):
    # Mirror review.html pageSet: never split a comparison group.
    categories = {}
    for row in catalog['screens']:
        categories.setdefault(row.get('category') or '未分类', []).append(row)
    shots = [rows[i:i+24] for rows in categories.values() for i in range(0,len(rows),24)]
    pages = {}
    for tab, blocks in [('A', [g['items'] for g in catalog['groups']]), ('S', shots)]:
        number = size = 0
        for block in blocks:
            if not block:
                continue
            if not size or size + len(block) > 24:
                number += 1
                key = f'{tab}{number:03d}'
                pages[key] = []
                size = 0
            size += len(block)
            pages[key].extend(x['id'] for x in block if not x.get('locked'))
    return pages


def register(dest, catalog, refs, manifest):
    if dest.parent != ROOT or not re.fullmatch(r'PhotoDetox-\d{8}-\d{6}', dest.name):
        return
    ids = [v[1] for v in refs.values() if v and all(v)]
    if len(ids) != len(refs) or len(set(ids)) != len(ids):
        print('部分照片缺少唯一标识或版本信息，本次仅供选片。')
        return
    batch = 'PD' + secrets.token_hex(16)
    manifest.update(batch=batch, pages=layout(catalog), refs=refs)
    catalog.update(batch=batch, cleanup=dest.name)


def targets(manifest, plan):
    require(plan['mode'] in MODES and plan['batch'] == manifest['batch'])
    pages, refs = manifest['pages'], manifest['refs']
    seen, chosen, names = set(), [], {}
    require(type(plan['pages']) is list)
    for page in plan['pages']:
        key, ids, keep = page['page'], page['reviewed'], page['keep']
        require(key not in seen and pages[key] == ids)
        seen.add(key)
        require(type(keep) is list and len(set(keep)) == len(keep) and set(keep) <= set(ids))
        chosen.extend(i for i in ids if i not in keep)
    require(chosen and chosen == plan['remove'])
    require(len({v[1] for v in refs.values()}) == len(refs))
    accounts = {v[0] for v in refs.values()}
    require(len(accounts) == 1 and all(accounts))
    for key in chosen:
        _, name, tag = refs[key]
        require(name and tag and name not in names)
        names[name] = tag
    return accounts.pop(), names


def checked(records, expected, state):
    tags = {}
    for r in records:
        require(isinstance(r, CKRecord) and r.recordType == 'CPLAsset')
        require(r.recordName in expected and r.recordName not in tags and r.recordChangeTag)
        require((record_zone(r) or PRIMARY_ZONE)['zoneName'] == 'PrimarySync')
        require(not field(r, 'isHidden'))
        if state == 'active':
            require(not field(r,'isDeleted') and not field(r,'isExpunged'))
        elif state == 'trash':
            require(field(r,'isDeleted') == 1 and not field(r,'isExpunged'))
        else:
            require(field(r,'isExpunged') == 1)
        tags[r.recordName] = r.recordChangeTag
    require(tags.keys() == expected.keys())
    return tags


def lookup(client, tags, state):
    response = client.lookup(record_names=list(tags), zone_id=ZONE,
                             desired_keys=['recordName','recordType','recordChangeTag','isDeleted','isHidden','isExpunged'])
    require(checked(response.records, tags, state) == tags)


def change(client, tags, state):
    key = 'isDeleted' if state == 'trash' else 'isExpunged'
    ops = [CKModifyOperation(operationType='update', record=CKWriteRecord(
        recordName=name, recordType='CPLAsset', recordChangeTag=tag,
        zoneID=CKZoneID(**PRIMARY_ZONE), fields={key:{'type':'INT64','value':1}}))
        for name,tag in tags.items()]
    result = client.modify(operations=ops, zone_id=ZONE, atomic=True)
    updated = checked(result.records, tags, state)
    require(all(updated[k] != tags[k] for k in tags))
    lookup(client, updated, state)
    return updated


def execute(api, account, names, mode, folder, confirm, progress=lambda moved, purged: None):
    require(mode in MODES and names and account and identity(api) == account)
    client = api.photos.private_client
    keys = list(names)
    chunks = [{k:names[k] for k in keys[i:i+50]} for i in range(0,len(keys),50)]
    for chunk in chunks:
        lookup(client, chunk, 'active')
    if not confirm():
        return False
    # A single-use report also blocks concurrent cleanup and blind retries.
    with (folder/'cleanup.log').open('x') as log:
        def note(event, chunk):
            log.write(json.dumps([mode,event,list(chunk)])+'\n')
            log.flush()
            os.fsync(log.fileno())
        moved = purged = 0
        for chunk in chunks:
            note('submitting', chunk)
            trash = change(client, chunk, 'trash')
            note('trash', trash)
            moved += len(chunk)
            progress(moved, purged)
            print(f'已核实移入「最近删除」{moved:,} 张。',flush=True)
            if mode == 'permanent':
                note('purging', trash)
                change(client, trash, 'permanent')
                note('permanent', trash)
                purged += len(chunk)
                progress(moved, purged)
                print(f'已核实永久删除 {purged:,} 张。',flush=True)
    return True
