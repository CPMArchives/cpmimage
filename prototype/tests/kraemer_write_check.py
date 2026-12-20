# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional historical controls. All edits and saved profiles live in private scratch."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import unittest

import catalogue_workload_check as workload

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'prototype'))
from imd_inspection import decode_imd

REPORT = ROOT/'docs/validation/v2.7-kraemer'
CASES = ('AVARTAR2', 'AVATAR1A', '001', '005', '006', '008')
# Independent of the native geometry and the side-order candidate generator.
# Each tuple is sector length, one-based ID sequence, block size and CP/M allocation width.
FORMATS = {
    'avatar-tc1': (512, [1,5,9,3,7,2,6,10,4,8], 2048, 1),
    'oer-epc-702': (512, [1,4,7,2,5,8,3,6,9], 2048, 2),
    'oer-epc-780': (1024, [1,2,3,4,5], 4096, 1),
}


def digest(data):
    return sha256(data).hexdigest()


def imd_view(data, order):
    tracks = decode_imd(data)['tracks']
    layout = []
    chunks = {}
    for t in tracks:
        sectors = t['sectors']
        addr = (t['cylinder'], t['head'])
        if addr in chunks or any(s['code'] not in (1,2) for s in sectors):
            raise ValueError('Unexpected duplicate or damaged track')
        chunks[addr] = b''.join(s['payload'] for s in sorted(sectors, key=lambda s:s['id']))
        layout.append((addr, t['mode'], t['size'], t['head_map'],
                       [(s['cylinder'], s['head'], s['id']) for s in sectors]))
    if set(order) != chunks.keys():
        raise ValueError('Incomplete traversal')
    return b''.join(chunks[k] for k in order), (data.split(b'\x1a',1)[0],layout)


def logical_data(raw, case):
    size, ids, _, _ = FORMATS[case['definition']]
    stride = size*len(ids)
    return b''.join(raw[t+(i-1)*size:t+i*size]
                    for t in range(case['boot_bytes'],len(raw),stride) for i in ids)


@unittest.skipUnless(os.environ.get('CPMWB_KRAEMER_DISKS'), 'private Kraemer disk directory')
class WriteChecks(unittest.TestCase):
    def check_allocation(self, case, before, after, entry, payload):
        """Only the target directory slot and its newly allocated blocks may differ."""
        _, _, block, width = FORMATS[case['definition']]
        old = logical_data(before,case)
        new = logical_data(after,case)
        self.assertEqual(len(new),len(old))
        self.assertEqual(digest(after[:case['boot_bytes']]),case['boot_sha256'])
        expected = bytearray(old)
        slots = [i for i in range(0,4096,32) if new[i:i+12]==entry]
        self.assertEqual(len(slots),1)
        pos = slots[0]
        self.assertTrue(old[pos]==0xe5 or old[pos:pos+12]==entry)
        expected[pos:pos+32] = new[pos:pos+32]
        numbers = [int.from_bytes(new[i:i+width],'little') for i in range(pos+16,pos+32,width)]
        used = [n for n in numbers if n]
        self.assertEqual(len(used),len(set(used)))
        self.assertEqual(len(used)*block,len(payload))
        # Exclude every pre-existing file except the one being replaced.
        for offset in range(0,4096,32):
            if old[offset]>15 or old[offset:offset+12]==entry:
                continue
            allocated = {int.from_bytes(old[i:i+width],'little')
                         for i in range(offset+16,offset+32,width)}
            self.assertTrue(allocated.isdisjoint(used))
        for index,n in enumerate(used):
            self.assertGreaterEqual(n*block,4096)
            self.assertLessEqual((n+1)*block,len(old))
            expected[n*block:(n+1)*block] = payload[index*block:(index+1)*block]
        self.assertEqual(len(after),len(before))
        self.assertEqual(digest(new),digest(expected))
        return used

    def exercise(self,b,case,kind,raw,imd,order,profile,*,automatic=False):
        fmt = case['definition']
        name = Path(case['capture']).stem
        folder = b.folder/(name+'-'+kind)
        folder.mkdir()
        original = imd if kind=='imd' else raw
        source = folder/('private.'+kind)
        source.write_bytes(original)
        if kind=='imd' and fmt=='avatar-tc1' and not automatic:
            Path(str(source)+'.mapping.json').write_text(json.dumps(profile))
        q = b.request
        opened = q('open',image=str(source),format=fmt,container=kind)
        if automatic:
            self.assertIn('OUTBACK',opened['interpretation_notice'])
            self.assertNotIn('read_only_view',opened)
            self.assertFalse(Path(str(source)+'.mapping.json').exists())
        self.assertEqual(opened['definition_sha256'],case['definition_sha256'])
        self.assertEqual(len(opened['entries']),case['files'])
        token = opened['session']
        full = name in ('005','006')
        self.assertEqual(opened['free_bytes']==0,full)
        payload = bytes((i*17+i//257+13)%256 for i in range(4096 if name=='001' else 8192))
        host = folder/'input.bin'
        host.write_bytes(payload)
        os.utime(host,(946684800,946684800))
        edit = dict(session=token,action='import',name='00WB27.BIN',path=str(host),confirmed=True)
        entry = b'\0WB27    BIN'
        if full:
            failure = b.receive(b.send('edit',**edit))
            self.assertEqual(failure.get('error'),'edit_failed',failure)
            self.assertIn('full',failure['message'].lower())
            edit.update(name='00AUTODPB1.ASM',replace=True)
            entry = b'\0AUTODPB1ASM'
        q('edit',**edit)
        self.assertFalse(q('discard',session=token)['dirty'])
        self.assertEqual(workload.digest(source),digest(original))
        q('edit',**edit)
        target = folder/('saved.'+kind)
        args = dict(session=token,destination=str(target),container=kind)
        if kind=='imd' and fmt=='avatar-tc1':
            refused = b.receive(b.send('save_plan',sidecar=False,**args))
            self.assertEqual(refused.get('error'),'physical_mapping')
            self.assertFalse(target.exists())
        plan = q('save_plan',**args)
        q('save',plan=plan,confirm_sidecar=True,**args)
        saved = target.read_bytes()
        self.assertNotEqual(digest(saved),digest(original))
        output = saved
        if kind=='imd':
            output, layout = imd_view(saved,order)
            self.assertEqual(layout,imd_view(original,order)[1])
            if fmt=='avatar-tc1':
                record = json.loads(Path(str(target)+'.cpmformat.json').read_bytes())
                self.assertEqual(record['layout'],profile)
        blocks = self.check_allocation(case,raw,output,entry,payload)
        reopened = q('open',image=str(target),format=fmt,container=kind,sidecar=True)
        prior = {x['name']:x['size'] for x in opened['entries']}
        prior[edit['name']] = len(payload)
        self.assertEqual({x['name']:x['size'] for x in reopened['entries']},prior)
        out = folder/'export.bin'
        q('export',session=reopened['session'],name=edit['name'],destination=str(out))
        self.assertEqual(out.read_bytes(),payload)
        if fmt=='avatar-tc1':
            ref = '00NULU152A.LBR' if name=='AVARTAR2' else '00L80.COM'
            out.unlink()
            q('export',session=reopened['session'],name=ref,destination=str(out))
            reference = {'AVARTAR2':'fe639a87b883a96019ef2b23860aee48685454035967608bc7c4465e3a1de8e2','AVATAR1A':'7407f61e7788660550ea0a12ba44794f9786235c0a58aafb6d6c4bc3329d2831'}
            self.assertEqual(workload.digest(out),reference[name])
            self.assertGreaterEqual(min(blocks)*2048+case['boot_bytes'],40*5120)
        self.assertEqual(workload.digest(source),digest(original))
        return dict(saved_sha256=digest(saved),logical_raw_sha256=digest(output),
                    exported_sha256=digest(payload),blocks=blocks,full_rejection=full)

    def test_automatic_avatar_writes(self):
        self.run_cases(automatic=True)

    def test_historical_writes(self):
        self.run_cases(automatic=False)

    def run_cases(self, *, automatic):
        records = {Path(r['capture']).stem:r for r in json.loads((REPORT/'images.json').read_bytes())}
        disks = Path(os.environ['CPMWB_KRAEMER_DISKS'])
        checks = json.loads((ROOT/'fixtures/diskdefs-historical-writes.json').read_bytes())
        b = workload.CatalogueWorkload()
        b.setUp()
        self.addCleanup(b.doCleanups)
        b.request('catalogue')
        results = {}
        for name in CASES:
            case = records[name]
            avatar = case['definition']=='avatar-tc1'
            if automatic and not avatar:
                continue
            base = disks/('avatar' if avatar else 'Oettle-Reichler')
            if not base.is_dir():
                base = disks
            imd = (base/case['capture']).read_bytes()
            alt = (base/case['raw_file']).read_bytes()
            self.assertEqual(digest(imd),case['imd_sha256'])
            self.assertEqual(digest(alt),case['raw_sha256'])
            order = ([(i,0) for i in range(40)] + [(i,1) for i in reversed(range(40))]
                     if avatar else [(i,h) for i in range(80) for h in (0,1)])
            self.assertEqual(digest(imd_view(imd,sorted(order))[0]),digest(alt))
            raw,layout = imd_view(imd,order)
            self.assertEqual(digest(raw),case.get('outback_sha256',case['raw_sha256']))
            size, ids, _, _ = FORMATS[case['definition']]
            profile = dict(track_order=[list(a) for a in order],
                           default=dict(mode=layout[1][0][1],size=size,sectors=sorted(ids)))
            pair = results[name] = {}
            for kind in (('imd',) if automatic else ('raw','imd')):
                with self.subTest(capture=name,container=kind):
                    pair[kind] = self.exercise(b,case,kind,raw,imd,order,profile,automatic=automatic)
                    print(name,kind,pair[kind]['logical_raw_sha256'],flush=True)
                proof = checks[case['definition']]['captures'][case['capture']]
                if kind in pair:
                    result = pair[kind]
                    self.assertEqual(result['saved_sha256'],proof['saved_'+kind+'_sha256'])
                    for key in ('exported_sha256','blocks','full_rejection'):
                        self.assertEqual(result[key],proof[key])
            if len(pair)==2:
                self.assertEqual(pair['raw']['logical_raw_sha256'],pair['imd']['logical_raw_sha256'])
        if not automatic and os.environ.get('CPMWB_WRITE_RESULTS') and all(len(p)==2 for p in results.values()):
            Path(os.environ['CPMWB_WRITE_RESULTS']).write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
