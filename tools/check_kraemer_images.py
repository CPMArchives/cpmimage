# SPDX-License-Identifier: GPL-3.0-or-later
"""Check private December captures via the broker. All exports go to temporary directories."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'prototype'),str(ROOT/'prototype/tests')]
from catalogue_workload_check import CatalogueWorkload, digest
from catalogue import definitions, digest as revision
from imd_inspection import decode_imd
from container_mapping import side_order_candidates, strict_profile

LABELS = {
    '001':'EPC-CP/M 3.3, 9x512 RamFlo',
    '004':'EPC-System 8023, CP/M Plus',
    '005':'EPC-System 8010/43, CP/M Plus 3.0',
    '006':'CPM3 Vers II',
    '008':'CPM22 - RSX ZAP, runs under CPM3, marked nonbootable',
    '009':'CPM3 SYSTEM 8013, marked nonoriginal',
}


def fingerprint(items):
    return sha256(json.dumps(items, sort_keys=True, separators=(',',':')).encode()).hexdigest()


def read(b, source, fmt, kind, boot):
    q = b.request
    opened = q('open', image=str(source), format=fmt, container=kind)
    session = opened['session']
    files = {}
    dest = b.folder/'export'
    for entry in opened['entries']:
        name = entry['name']
        q('export', session=session, name=name, destination=str(dest))
        b.assertTrue(name.startswith('00'))
        files[name[2:].lower()] = [dest.stat().st_size, digest(dest)]
        dest.unlink()
    b.assertEqual(len(files), len(opened['entries']))
    q('systems_export', session=session, path=str(dest))
    b.assertEqual(dest.read_bytes(), boot)
    dest.unlink()
    return files


def check(source, fmt, block, folder):
    b = CatalogueWorkload()
    b.setUp()
    try:
        custom = b.folder/'diskdefs'
        custom.write_text(block, encoding='utf-8')
        row, = b.request('catalogue',path=str(custom))['formats']
        geom = row['geometry']
        imd = b.folder/source.name
        data = source.read_bytes()
        imd.write_bytes(data)
        tracks = decode_imd(data)['tracks']
        chunks = {}
        for t in tracks:
            sectors = sorted(t['sectors'], key=lambda s:s['id'])
            b.assertTrue(all(s['code'] in (1,2) for s in sectors))
            chunks[t['cylinder'],t['head']] = b''.join(s['payload'] for s in sectors)
        def flatten(keys):
            return b''.join(chunks[k] for k in keys)
        raw = next(p for p in source.parent.iterdir() if p.stem==source.stem and p.suffix in ('.RAW','.BIN','.img'))
        alt = flatten(sorted(chunks))
        b.assertEqual(alt, raw.read_bytes())
        info = dict(capture=source.name, definition=fmt, definition_sha256=revision(block),
                    imd_sha256=digest(source), raw_sha256=digest(raw), raw_file=raw.name)
        if fmt == 'avatar-tc1':
            oo = flatten(sorted(chunks,key=lambda a:a[::-1]))
            ob = flatten(sorted(chunks,key=lambda a:(a[1],-a[0] if a[1] else a[0])))
            if oo == ob:
                info['result'] = 'OUTOUT and OUTBACK byte-identical'
                return info, {}
            boot = ob[:3*5120]
            out = {}
            for order, payload in [('outback',ob), ('side_major',oo)]:
                temp = b.folder/(order+'.raw')
                temp.write_bytes(payload)
                out[order] = read(b,temp,fmt,'raw',boot)
            files = out['outback']
            b.assertEqual(files.keys(),out['side_major'].keys())
            if source.stem == 'AVARTAR2':
                b.assertEqual(len(files),19)
                refs = {k:digest(source.parent/k) for k in files}
            else:
                b.assertEqual(source.stem,'AVATAR1A')
                b.assertEqual(len(files),26)
                refs = {'l80.com':digest(source.parents[1]/'p112/P110CPM2/0/L80.CPM')}
            counts = {order:sum(values[k][1]==v for k,v in refs.items()) for order,values in out.items()}
            b.assertEqual(counts, dict(outback=len(refs),side_major=4 if len(refs)==19 else 0))
            candidate = dict(side_order_candidates(data,geom,include_outback=True))['outback']
            profile = json.dumps(strict_profile(candidate),indent=2)+'\n'
            imd.with_name(imd.name+'.mapping.json').write_text(profile)
            b.assertEqual(read(b,imd,fmt,'imd',boot),files)
            (folder/(imd.name+'.mapping.json')).write_text(profile)
            info.update(reference_files=len(refs), matching_files=counts, result='Explicit OUTBACK',
                        outback_sha256=sha256(ob).hexdigest(), side_major_manifest=fingerprint(out['side_major']))
        else:
            boot = alt[:4*len(chunks[0,0])]
            temp = b.folder/raw.name
            temp.write_bytes(alt)
            files = read(b,temp,fmt,'raw',boot)
            b.assertEqual(read(b,imd,fmt,'imd',boot),files)
            info.update(label=LABELS[source.stem],result='ALT',label_sha256=digest(source.with_suffix('.txt')))
        b.assertEqual(digest(imd),info['imd_sha256'])
        info.update(files=len(files),file_bytes=sum(f[0] for f in files.values()),
                    boot_bytes=len(boot),boot_sha256=sha256(boot).hexdigest(),manifest_sha256=fingerprint(files))
        return info, files
    finally:
        b.doCleanups()


def main(collection, output):
    if not __debug__:
        raise RuntimeError('Use Python without optimization')
    output.mkdir(parents=True,exist_ok=True)
    blocks = definitions((ROOT/'fixtures/diskdefs').read_text(encoding='utf-8'))
    sources = {collection/'avatar'/(n+'.IMD'):'avatar-tc1' for n in ('AVARTAR1','AVARTAR2','AVATAR1A','AVTR-TC1')}
    for n in LABELS:
        sources[collection/'Oettle-Reichler'/(n+'.IMD')] = 'oer-epc-'+('702' if n in ('001','004') else '780')
    reports, files, evidence, seen = [], {}, {}, set()
    for source, fmt in sources.items():
        info, values = check(source,fmt,blocks[fmt],output)
        reports.append(info)
        files[source.stem] = values
        print(source.name, info['result'], len(values),flush=True)
        if source.stem not in LABELS or info['raw_sha256'] in seen:
            continue
        seen.add(info['raw_sha256'])
        row = {k:info[k] for k in ('definition_sha256','raw_sha256','imd_sha256','boot_bytes',
               'boot_sha256','files','file_bytes','manifest_sha256')}
        row.update(disk=info['raw_file'],collection_path='Oettle-Reichler/'+info['raw_file'],
                   archive_heading='Oettle & Reichler', archive_description=info['label'],
                   verification_path='docs/validation/v2.7-kraemer/images.json')
        evidence.setdefault(fmt,[]).append(row)
    assert len(seen)==4
    assert files['001']==files['004']==files['005']==files['009'] and len(files['001'])==84
    assert len(files['006'])==81 and len(files['008'])==34
    assert files['008']['l80.com']==files['AVATAR1A']['l80.com']
    print('006 matches 005:',sum(files['005'].get(k)==v for k,v in files['006'].items()))
    for filename, result in [('images.json',reports),('evidence.json',evidence)]:
        (output/filename).write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('collection',type=Path)
    cli.add_argument('output',type=Path)
    os.environ['CPMIMAGE_ROOT']=str(ROOT)
    args = cli.parse_args()
    main(args.collection.resolve(),args.output.resolve())
