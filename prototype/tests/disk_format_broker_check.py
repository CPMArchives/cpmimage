# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise editor records and legacy IMD profiles with the real native helper."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

from disk_format_check import IMD, RAW
from teledisk_check import td0_crc

ROOT = Path(os.environ['CPMIMAGE_ROOT']).resolve()
HELPER = Path(os.environ['CPMIMAGE_HELPER']).resolve()
TRACKS = [[0, 0], [0, 1], [1, 0], [1, 1]]
FIELDS = dict(mode=5, size=512, sectors=[1, 3, 2, 4])
MARKER = b'Physical sector ID 2'.ljust(128, b'!')


def imd_bytes(mismatch=False, file_sector=2):
    image = bytearray(b'IMD 1.18: editor regression\r\n\x1a')
    entry = bytes([0]) + b'PROBE   BIN' + bytes([0, 0, 0, 1, 1]) + bytes(15)
    for cylinder, head in TRACKS:
        directory_track = (cylinder, head) == (0, 1)
        ids = [1, 2, 3, 5 if directory_track and mismatch else 4]
        image.extend(bytes([5, cylinder, head, 4, 2, *ids]))
        for sector in ids:
            prefix = b''
            if directory_track and sector == 1:
                prefix = entry
            elif directory_track and sector == file_sector:
                prefix = MARKER
            image.extend(bytes([1]) + prefix.ljust(512, b'\xe5'))
    return bytes(image)


class DiskFormatBrokerCheck(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.store = self.directory / 'records'
        self.defs = self.directory / 'diskdefs'
        self.defs.write_bytes(IMD.encode())
        self.image = self.directory / 'example.imd'
        self.sidecar = self.image.with_suffix('.imd.mapping.json')
        self.start_broker()

    def start_broker(self):
        broker = subprocess.Popen(
            [sys.executable, '-I', '-B', '-u', ROOT / 'prototype/broker.py',
             '--root', ROOT, '--helper', HELPER, '--definition-store', self.store],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.broker = broker
        self.addCleanup(self.close_broker, broker)

    @staticmethod
    def close_broker(broker):
        if not broker.stdin.closed:
            broker.stdin.close()
            broker.wait(timeout=20)
            broker.stdout.close()

    def request(self, op, **fields):
        self.broker.stdin.write(json.dumps(dict(v=1, id=op, op=op, **fields)) + '\n')
        self.broker.stdin.flush()
        line = self.broker.stdout.readline()
        self.assertTrue(line, 'Broker exited without reply')
        return json.loads(line)

    def success(self, op, **fields):
        reply = self.request(op, **fields)
        self.assertTrue(reply['ok'], reply)
        return reply['result']

    def mount(self):
        return self.request('open', image=str(self.image), format='example-imd-8k', container='imd')

    def write_fixture(self, profile, *, mismatch=False):
        image = imd_bytes(mismatch)
        self.image.write_bytes(image)
        self.sidecar.write_bytes(profile)
        return {self.defs: IMD.encode(), self.image: image, self.sidecar: profile}

    def assert_intact(self, inputs):
        for path, before in inputs.items():
            self.assertEqual(path.read_bytes(), before, path.name)

    def test_22disk_original_and_modified_order_and_exports(self):
        self.success('catalogue', path=str(self.defs))
        original = """BEGIN TST1 Synthetic double sided
DENSITY MFM, LOW
CYLINDERS 2 SIDES 2 SECTORS 4,512 SKEW 3
SIDE1 0 1,3,
 2,4
SIDE2 1 1,3,2,4
ORDER SIDES
BSH 3 BLM 7 EXM 0 DSM 5 DRM 31 AL0 080H AL1 0 OFS 1
END
""".replace('\n', '\r\n')
        modified = original.replace('MFM, LOW', 'MFM LOW').replace('4,512', '4 512')
        file = 'NOTE Mixed export\n' + original + '# cpmtools\n' + IMD + '[test]\nrate = 250\n' + modified
        choices = self.success('definition_import', text=file)['choices']
        self.assertEqual([c['kind'] for c in choices], ['22DISK', 'diskdefs', '22DISK'])
        self.assertEqual(self.success('definition_import', text=file, block_index=1)['record']['definition'],
                         self.success('definition_import', text=IMD)['record']['definition'])
        self.assertFalse(self.request('definition_import', text=file, block_index=-1)['ok'])
        self.image.write_bytes(imd_bytes())
        before = self.image.read_bytes()
        for i, source in [(0, original), (2, modified)]:
            skipped = source.replace('SKEW 3', 'SKEW 3 SKIP')
            review = self.success('definition_import', text=skipped)
            self.assertEqual(set(review), {'review_only', 'source'})
            self.assertEqual(review['source'], skipped)
            self.assertIn('inside OFS 1, 6 fit', review['review_only'])
            self.assertIn('separately leaves 4', review['review_only'])
            oversized = source.replace('DSM 5', 'DSM 6')
            review = self.success('definition_import', text=oversized)
            self.assertEqual(set(review), {'review_only', 'source'})
            self.assertEqual(review['source'], oversized)
            self.assertIn('short by 1024 bytes', review['review_only'])
            result = self.success('definition_import', text=file, block_index=i)
            record = result['record']
            self.assertEqual(record['import_source']['diskdefs_text'], source)
            self.assertEqual(record['identifier'], 'tst1')
            self.assertEqual(record['display_name'], 'Synthetic double sided')
            self.assertEqual(record['layout'], dict(track_order=TRACKS, default=dict(mode=5, size=512, sectors=[1,2,3,4])))
            self.assertEqual(record['definition']['skew']['slots'], [0,2,1,3])
            self.assertIn('Physical SKEW 3', str(result['diagnostics']))
            self.success('definition_check_image', record=record, image=str(self.image))
            exported = self.success('definition_export', record=record)
            self.assertIn('skewtab 0,2,1,3', exported['diskdefs'])
            reloaded = self.success('definition_import', text=exported['record_json'])['record']
            self.assertNotEqual(reloaded['record_id'], record['record_id'])
            for field in ('definition', 'import_source', 'layout'):
                self.assertEqual(reloaded[field], record[field])
        self.assertEqual(self.success('definition_list')['records'], [])
        self.success('definition_save', record=record)
        self.close_broker(self.broker)
        self.start_broker()
        self.assertEqual(self.success('definition_list')['records'], [record])
        opened = self.success('open', image=str(self.image), format='tst1', container='imd')
        dest = self.directory/'payload'
        self.success('export', session=opened['session'], name='00PROBE.BIN', destination=str(dest))
        self.assertEqual(dest.read_bytes(), MARKER)
        self.assertEqual(self.image.read_bytes(), before)
        self.assertFalse(self.sidecar.exists())

    def test_independent_side_orders_with_one_reserved_side(self):
        source = """BEGIN TWO
DENSITY MFM LOW
CYLINDERS 2 SIDES 2 SECTORS 4 512
SIDE1 0 1,2,3,4
SIDE2 1 1,3,2,4
ORDER SIDES
BSH 3 BLM 7 EXM 0 DSM 5 DRM 31 AL0 80H AL1 0 OFS 1
END
"""
        record = self.success('definition_import', text=source)['record']
        self.assertEqual(record['definition']['boot'], dict(unit='sectors', count=4))
        self.success('definition_save', record=record)
        # The directory is on head 1. Block 1 starts at logical slot 2,
        # which maps to recorded ID 2 only under that head's permutation.
        data = imd_bytes()
        self.image.write_bytes(data)
        self.success('definition_check_image', record=record, image=str(self.image))
        opened = self.success('open', image=str(self.image), format='two', container='imd')
        out = self.directory / 'payload'
        self.success('export', session=opened['session'], name='00PROBE.BIN', destination=str(out))
        self.assertEqual(out.read_bytes(), MARKER)
        boot = self.directory / 'boot'
        self.success('systems_export', session=opened['session'], path=str(boot))
        self.assertEqual(boot.read_bytes(), b'\xe5' * 2048)
        self.assertEqual(self.image.read_bytes(), data)

    def test_recorded_heads_require_exact_capture_and_sidecar(self):
        source = """BEGIN TSTHEAD
DENSITY MFM LOW
CYLINDERS 2 SIDES 2 SECTORS 4 512
SIDE1 0 1,3,2,4
SIDE2 0 1,3,2,4
ORDER SIDES
BSH 3 BLM 7 EXM 0 DSM 5 DRM 31 AL0 80H AL1 0 OFS 1
END
"""
        record = self.success('definition_import', text=source)['record']
        self.assertEqual(record['layout']['recorded_heads'], [0, 0])
        exported = self.success('definition_export', record=record)
        self.assertEqual(json.loads(exported['record_json']), record)
        self.success('definition_save', record=record)
        self.close_broker(self.broker)
        self.start_broker()
        self.assertEqual(self.success('definition_list')['records'], [record])
        # The two sides use identical recorded CHS. Only the physical side
        # distinguishes the directory track from the reserved boot track.
        header, payload = imd_bytes().split(b'\x1a', 1)
        labelled = bytearray(header + b'\x1a')
        stride = 9 + 4 * 513
        for i, (c, h) in enumerate(TRACKS):
            start = i * stride
            labelled.extend([5, c, 0xc0 | h, 4, 2, 1, 2, 3, 4])
            labelled.extend([c] * 4 + [0] * 4)
            labelled.extend(payload[start+9:start+stride])
        last = len(labelled) - stride - 8
        for offset, value in [(last+16, 1), (last+12, 0), (last+17, 5),
                              (last+6, 1), (last+2, 0xc0), (last, 4)]:
            with self.subTest(offset=offset):
                damaged = labelled.copy()
                damaged[offset] = value
                self.image.write_bytes(damaged)
                self.assertFalse(self.request('definition_check_image', record=record, image=str(self.image))['ok'])
                self.assertEqual(self.image.read_bytes(), damaged)
        self.image.write_bytes(imd_bytes())
        opening = dict(image=str(self.image), format='tsthead', container='imd')
        self.assertFalse(self.request('open', **opening)['ok'])
        self.image.write_bytes(labelled)
        self.success('definition_check_image', record=record, image=str(self.image))
        self.assertIn('imd_inspection', self.success('inspect', image=str(self.image), inspection_only=True))
        self.assertNotIn('imd_inspection', self.success('inspect', image=str(self.image), explicit_format='tsthead'))
        versioned = Path(str(self.image) + '.cpmformat.json')
        versioned.write_text(exported['record_json'], encoding='utf-8')
        self.assertEqual(self.success('inspect', image=str(self.image))['sidecar']['id'], 'tsthead')
        opened = self.success('open', **opening)
        token = opened['session']
        dest = self.directory/'payload'
        self.success('export', session=token, name='00PROBE.BIN', destination=str(dest))
        self.assertEqual(dest.read_bytes(), MARKER)
        for changes in (dict(sidecar=False), dict(container='raw', destination=str(self.directory/'out.raw'))):
            self.assertEqual(self.request('save_plan', session=token, **changes)['error'], 'physical_mapping')
        raw = self.directory/'short.raw'
        raw.write_bytes(b'\xe5' * 7680)
        self.assertFalse(self.request('open', image=str(raw), format='tsthead', container='raw')['ok'])
        self.assertEqual(self.image.read_bytes(), labelled)

    def test_capped_blocks_survive_restart_and_reject_out_of_range_pointers(self):
        source = """BEGIN TESTCAP
DENSITY MFM LOW
CYLINDERS 2 SIDES 2 SECTORS 4 512
SIDE1 0 1,2,3,4
SIDE2 1 1,2,3,4
ORDER SIDES
BSH 3 BLM 7 EXM 0 DSM 4 DRM 31 AL0 80H AL1 0 OFS 1
END
"""
        record = self.success('definition_import', text=source)['record']
        exported = self.success('definition_export', record=record)
        self.assertEqual(json.loads(exported['record_json']), record)
        self.assertEqual(exported['geometry']['allocation_blocks'], 5)
        self.success('definition_save', record=record)
        self.close_broker(self.broker)
        self.start_broker()
        path = self.directory/'limit.raw'
        data = bytearray(b'\xe5'*8192)
        data[2048:2080] = b'\0LAST    BIN' + bytes([0,0,0,1,5]) + bytes(15)
        path.write_bytes(data)
        opening = dict(image=str(path),format='testcap',container='raw')
        self.assertFalse(self.request('open', **opening)['ok'])
        self.assertEqual(path.read_bytes(),data)
        data[2048+16] = 4
        path.write_bytes(data)
        opened = self.success('open', **opening)
        self.assertEqual(opened['free_bytes'], 3072)
        failed = self.request('save_plan', session=opened['session'], sidecar=False)
        self.assertEqual(failed['error'], 'physical_mapping')
        record['schema_version']=2
        del record['definition']['allocation_blocks']
        self.assertFalse(self.request('definition_save',record=record,resolved_import=True)['ok'])
        Path(str(path)+'.cpmformat.json').write_text(json.dumps(record), encoding='utf-8')
        self.assertEqual(self.request('open', **opening, sidecar=True)['error'], 'invalid_sidecar')
        self.assertEqual(path.read_bytes(), data)

    def test_physical_capacity_above_256_preserves_byte_pointers_and_tail(self):
        source = """BEGIN TEST256
DENSITY MFM, LOW
CYLINDERS 33 SIDES 1 SECTORS 8,1024
SIDE1 0 1,2,3,4,5,6,7,8
BSH 3 BLM 7 EXM 0 DSM 255 DRM 63 AL0 0C0H AL1 0 OFS 0
END
"""
        record = self.success('definition_import',text=source)['record']
        self.success('definition_save',record=record)
        image = self.directory/'256.raw'
        tail = bytes(range(256))*32
        original = b'\xe5'*(256*1024) + tail
        image.write_bytes(original)
        opening = dict(format='test256',container='raw')
        token = self.success('open',image=str(image),**opening)['session']
        layout = self.success('filesystem_structure',session=token,view='directory',limit=1)
        self.assertEqual((layout['block_count'],layout['pointer_bytes']), (256,1))
        content = self.directory/'fill.bin'
        content.write_bytes(b'F'*(254*1024))
        edit = dict(session=token,action='import',confirmed=True,path=str(content))
        self.success('edit',**edit,name='00FILL.BIN')
        content.write_bytes(b'X'*128)
        self.assertEqual(self.request('edit',**edit,name='00EXTRA.BIN')['error'],'edit_failed')
        copy = self.directory/'copy.raw'
        save = dict(session=token,destination=str(copy),container='raw')
        plan = self.success('save_plan',**save)
        self.success('save',**save,plan=plan,confirm_sidecar=True)
        reopened = self.success('open',image=str(copy),sidecar=True,**opening)
        self.assertEqual(reopened['free_bytes'],0)
        self.assertEqual(copy.read_bytes()[256*1024:],tail)
        self.assertEqual(image.read_bytes(), original)

    def test_import_preserves_nonuniform_ids(self):
        source = """BEGIN TEST2 Sparse IDs
DENSITY MFM LOW
CYLINDERS 2 SIDES 2 SECTORS 4 512
SIDE1 0 1,5,3,7
SIDE2 1 11,15,13,17
BSH 3 BLM 7 EXM 0 DSM 5 DRM 31 AL0 80H AL1 0 OFS 1
END
"""
        record = self.success('definition_import', text=source)['record']
        exported = self.success('definition_export', record=record)['record_json']
        again = self.success('definition_import', text=exported)['record']
        self.assertEqual(record['layout'], again['layout'])
        self.image.write_bytes(imd_bytes())
        self.assertFalse(self.request('definition_check_image', record=again, image=str(self.image))['ok'])
        for item in (again, record):
            if item is again:
                del item['layout']['tracks']
            else:
                item['layout']['default']['sectors'] = [1,2,3,4]
            for op in ('definition_save', 'definition_export'):
                result = self.request(op, record=item, resolved_import=True)
                self.assertEqual(result['error'], 'unresolved_import')
        self.assertEqual(self.success('definition_list')['records'], [])

    def test_import_historical_conflicts_cannot_be_approved_away(self):
        for directive in ('SKIP', 'sides columbia', 'sides even-odd', 'datarate ED', 'fm MAYBE', 'secbase 256'):
            source = IMD.replace('end', directive+'\nend')
            result = self.success('definition_import', text=source)
            self.assertNotIn('record', result)
            self.assertTrue(result['review_only'])
            self.assertEqual(result['source'], source)
        prior = self.success('definition_import', text=IMD)['record']
        prior['import_source']['diskdefs_text'] = source
        for op in ('definition_save', 'definition_export'):
            self.assertEqual(self.request(op, record=prior, resolved_import=True)['error'], 'unresolved_import')
        self.assertEqual(self.success('definition_list')['records'], [])

    def test_annotated_diskdefs_profile_export(self):
        text = IMD.replace('end', 'sides = outback\nsecbase 0\nFM NO\ndatarate DD # rate\nend')
        r = self.success('definition_import', text=text)['record']
        self.assertEqual(r['layout']['track_order'], [[0,0],[1,0],[1,1],[0,1]])
        self.assertEqual(r['layout']['default'], dict(mode=4,size=512,sectors=[0,1,2,3]))
        saved = self.success('definition_export', record=r)
        self.assertEqual(json.loads(saved['record_json']),r)
        self.assertEqual(saved['diskdefs'],IMD)
        r.pop('layout')
        r['schema_version']=1
        self.assertEqual(self.request('definition_save',record=r,resolved_import=True)['error'],'unresolved_import')

    def test_complemented_interpretation_persists_exports_and_round_trips(self):
        from imd_inspection import decode_imd
        normal=imd_bytes();physical=bytearray(normal);cursor=normal.index(b'\x1a')+1
        while cursor<len(physical):
            count=physical[cursor+3];size=128<<physical[cursor+4];cursor+=5+count
            for _ in range(count):
                self.assertEqual(physical[cursor],1);cursor+=1
                physical[cursor:cursor+size]=bytes(v^255 for v in physical[cursor:cursor+size]);cursor+=size
        self.image.write_bytes(physical)
        record=self.success('definition_import',text=IMD.replace('example-imd-8k','complemented-profile'))['record']
        record['schema_version']=3;record['layout']=dict(track_order=TRACKS,default=FIELDS,complement_data=True)
        accepted=self.success('definition_validate',record=record)
        self.assertIn('payload complement',accepted['diskdefs'])
        self.assertEqual(self.request('definition_export',record=record)['error'],'unsupported_transform')
        exported=self.success('definition_export',record=record,representation='record')['record_json']
        imported=self.success('definition_import',text=exported)['record'];self.assertEqual(imported['layout'],record['layout']);self.assertNotEqual(imported['record_id'],record['record_id'])
        self.success('definition_save',record=record)
        self.close_broker(self.broker);self.start_broker()
        self.success('catalogue',path=str(self.defs))
        opened=self.success('open',image=str(self.image),format='complemented-profile',container='imd');token=opened['session']
        self.assertEqual(self.request('change_format',session=token,format='example-imd-8k')['error'],'incompatible_format')
        self.assertEqual(self.request('new_image',format='complemented-profile',confirmed=True)['error'],'unsupported_transform')
        self.assertIn('unchanged',self.success('source_metadata',session=token)['payload_interpretation'])
        out=self.directory/'decoded.bin';self.success('export',session=token,name='00PROBE.BIN',destination=str(out));self.assertEqual(out.read_bytes(),MARKER)
        same=self.directory/'unchanged.imd';plan=self.success('save_plan',session=token,destination=str(same),container='imd')
        self.assertEqual(Path(plan['sidecar_path']),Path(str(same)+'.cpmformat.json').resolve())
        self.success('save',session=token,plan=plan,destination=str(same),container='imd',confirm_sidecar=True)
        self.assertEqual(same.read_bytes(),physical);self.assertFalse(same.with_suffix('.FDF').exists())
        self.assertEqual(self.request('save_plan',session=token,destination=str(self.directory/'lossy.raw'),container='raw')['error'],'unsupported_transform')
        payload=self.directory/'added.bin';payload.write_bytes(bytes(range(128)))
        self.success('edit',action='import',session=token,name='00ADDED.BIN',path=str(payload),confirmed=True)
        self.success('discard',session=token)
        self.assertEqual(same.read_bytes(),physical)
        self.success('edit',action='import',session=token,name='00ADDED.BIN',path=str(payload),confirmed=True)
        plan=self.success('save_plan',session=token);self.success('save',session=token,plan=plan,confirm_sidecar=True)
        encoded=decode_imd(same.read_bytes());self.assertEqual(encoded['comment'],decode_imd(normal)['comment'])
        self.assertNotEqual(same.read_bytes(),physical);self.assertEqual(self.image.read_bytes(),physical)
        # A fresh broker with no stored definitions opens the published record.
        self.close_broker(self.broker);self.store=self.directory/'empty-records';self.start_broker()
        reopened=self.success('open',image=str(same),format='complemented-profile',container='imd',sidecar=True)
        exported=self.directory/'reopened.bin';self.success('export',session=reopened['session'],name='00ADDED.BIN',destination=str(exported));self.assertEqual(exported.read_bytes(),payload.read_bytes())

    def test_complement_and_filesystem_skew_are_applied_once(self):
        source=bytearray(imd_bytes(file_sector=3));cursor=source.index(b'\x1a')+1
        while cursor<len(source):
            count=source[cursor+3];size=128<<source[cursor+4];cursor+=5+count
            for _ in range(count):
                self.assertEqual(source[cursor],1);cursor+=1
                source[cursor:cursor+size]=bytes(v^255 for v in source[cursor:cursor+size]);cursor+=size
        self.image.write_bytes(source)
        text=IMD.replace('example-imd-8k','complement-skew').replace('  os 2.2','  skew 2\n  os 2.2')
        record=self.success('definition_import',text=text)['record'];record['schema_version']=3;record['layout']=dict(track_order=TRACKS,default=FIELDS,complement_data=True)
        self.success('definition_save',record=record)
        opened=self.success('open',image=str(self.image),format='complement-skew',container='imd')
        out=self.directory/'skewed.bin';self.success('export',session=opened['session'],name='00PROBE.BIN',destination=str(out));self.assertEqual(out.read_bytes(),MARKER)
        self.assertEqual(self.image.read_bytes(),source)

    def test_complemented_jv3_and_dmk_inverse_writes(self):
        from imd_inspection import decode_imd
        tracks={(t['cylinder'],t['head']):{r['id']:r['payload'] for r in t['sectors']} for t in decode_imd(imd_bytes())['tracks']}
        logical=b''.join(tracks[tuple(address)][sid] for address in TRACKS for sid in FIELDS['sectors'])
        raw=self.directory/'physical.raw';raw.write_bytes(bytes(v^255 for v in logical))
        mapping=self.directory/'disk.map';mapping.write_text(''.join(' '.join(map(str,[c,h,5,512,4,*FIELDS['sectors']]))+'\n' for c,h in TRACKS))
        for ext in ('jv3','dmk'):
            with self.subTest(container=ext):
                source=self.directory/('inverse.'+ext)
                if ext=='dmk':
                    from container_mapping import PhysicalMapping,dmk_template,transfer_dmk
                    m=PhysicalMapping.from_profile(dict(track_order=TRACKS,default=FIELDS),dict(tracks=4,sectors_per_track=4,sector_size=512,offset=0))
                    source.write_bytes(transfer_dmk(dmk_template(m),m,raw.read_bytes()))
                else:
                    result=subprocess.run([str(HELPER),'mapped-write',ext,str(mapping),str(raw),str(source)],cwd=self.directory,capture_output=True)
                    self.assertEqual(result.returncode,0,result.stderr)
                before=source.read_bytes()
                record=self.success('definition_import',text=IMD.replace('example-imd-8k','inverse-'+ext))['record'];record['schema_version']=3;record['layout']=dict(track_order=TRACKS,default=FIELDS,complement_data=True)
                self.success('definition_save',record=record)
                opened=self.success('open',image=str(source),format='inverse-'+ext,container=ext);token=opened['session']
                exported=self.directory/(ext+'-normal.bin');self.success('export',session=token,name='00PROBE.BIN',destination=str(exported));self.assertEqual(exported.read_bytes(),MARKER)
                target=self.directory/('copy.'+ext);plan=self.success('save_plan',session=token,destination=str(target),container=ext)
                self.success('save',session=token,destination=str(target),container=ext,plan=plan,confirm_sidecar=True);self.assertEqual(target.read_bytes(),before)
                added=self.directory/(ext+'-add.bin');added.write_bytes(bytes(range(128)))
                self.success('edit',action='import',session=token,name='00ADDED.BIN',path=str(added),confirmed=True)
                plan=self.success('save_plan',session=token);self.success('save',session=token,plan=plan,confirm_sidecar=True)
                reopened=self.success('open',image=str(target),format='inverse-'+ext,container=ext);out=self.directory/(ext+'-roundtrip.bin')
                self.success('export',session=reopened['session'],name='00ADDED.BIN',destination=str(out));self.assertEqual(out.read_bytes(),added.read_bytes());self.assertEqual(source.read_bytes(),before)

    def test_saved_explicit_layout_is_used_after_restart_without_sidecar(self):
        self.success('catalogue', path=str(self.defs))
        record=self.success('definition_import',text=IMD.replace('example-imd-8k','authored-profile'))['record']
        record['schema_version']=2
        record['layout']=dict(track_order=TRACKS,default=FIELDS)
        self.image.write_bytes(imd_bytes())
        self.success('definition_validate',record=record)
        raw=self.directory/'unknown.raw';raw.write_bytes(b'\xe5'*8192)
        self.assertEqual(self.request('definition_check_image',record=record,image=str(raw))['error'],'unsupported_mapping')
        self.success('definition_save',record=record)
        listed=self.success('definition_list')['records']
        self.assertEqual(next(item for item in listed if item['identifier']=='authored-profile')['layout'],record['layout'])
        before=self.image.read_bytes()
        checked=self.success('definition_check_image',record=record,image=str(self.image))
        self.assertEqual(checked['mapping']['default']['sectors'],FIELDS['sectors'])
        self.close_broker(self.broker);self.start_broker()
        opened=self.success('open',image=str(self.image),format='authored-profile',container='imd')
        self.assertEqual([row['name'] for row in opened['entries']],['00PROBE.BIN'])
        self.assertEqual(self.image.read_bytes(),before);self.assertFalse(self.sidecar.exists())

    def test_legacy_sidecars_open_and_export(self):
        self.success('catalogue', path=str(self.defs))
        variants = (
            dict(track_order=TRACKS, default=FIELDS, note={'legacy': True}),
            dict(track_order=TRACKS, default={},
                 tracks={f'{c}/{h}': FIELDS for c, h in TRACKS}),
        )
        for index, profile in enumerate(variants):
            with self.subTest(case=index):
                inputs = self.write_fixture((json.dumps(profile, indent=2) + '\r\n').encode())
                reply = self.mount()
                self.assertTrue(reply['ok'], reply)
                result = reply['result']
                self.assertEqual([row['name'] for row in result['entries']], ['00PROBE.BIN'])
                output = self.directory / f'export-{index}'
                self.success('export', session=result['session'], name='00PROBE.BIN',
                             destination=str(output))
                self.assertEqual(output.read_bytes(), MARKER)
                self.assert_intact(inputs)

    def test_shared_candidate_evaluation_for_short_raw(self):
        catalogue = RAW + RAW.replace('synthetic-256k', 'aaa-equivalent')
        self.defs.write_text(catalogue)
        self.success('catalogue', path=str(self.defs))
        record = self.success('definition_import', text=RAW)['record']
        raw = self.directory / 'short.raw'
        contents = b'\xe5' * (262144 - 128)
        raw.write_bytes(contents)
        inspected = self.success('inspect', image=str(raw))
        candidates = inspected['candidates']
        self.assertEqual([row['id'] for row in candidates], ['aaa-equivalent', 'synthetic-256k'])
        checked = self.success('definition_check_image', image=str(raw), record=record)
        self.assertEqual(checked['source_sha256'], inspected['source_sha256'])
        self.assertEqual(checked['evaluation'], candidates[1]['evaluation'])
        self.assertEqual(checked['evaluation']['rank'], [1, True, 128, 1, 0, 0, 0, 0])
        self.assertEqual(checked['evaluation']['directory'], dict(status='passed', entries=0))
        self.assertEqual(checked['evaluation']['layout']['observed'], dict(bytes=len(contents)))
        self.assertFalse(raw.with_suffix('.FDF').exists())
        self.assertEqual(raw.read_bytes(), contents)
        self.assertEqual(self.success('definition_list')['records'], [])

    def test_shared_td0_candidate_evaluation_and_profile_failure(self):
        self.success('catalogue', path=str(self.defs))
        record = self.success('definition_import', text=IMD)['record']
        archive = self.directory / 'example.TD0'
        profile = archive.with_name(archive.name + '.mapping.json')
        header = b'TD' + bytes([0, 0, 21, 0, 1, 0, 0, 2])
        contents = bytearray(header + struct.pack('<H', td0_crc(header)))
        payload = b'\xe5' * 512
        for cylinder, head in TRACKS:
            track = bytes([4, cylinder, head])
            contents.extend(track + bytes([td0_crc(track) & 255]))
            for sector in (1, 3, 2, 4):
                contents.extend(bytes([cylinder, head, sector, 2, 0, td0_crc(payload) & 255]))
                contents.extend(struct.pack('<H', len(payload) + 1) + b'\0' + payload)
        contents.extend(b'\xff\0\0\0')
        archive.write_bytes(contents)
        fields = dict(image=str(archive))

        inspected = self.success('inspect', **fields)
        self.assertEqual(inspected['candidates'], [])
        self.assertEqual(len(inspected['rejected']), 1)
        self.assertEqual(inspected['rejected'][0]['code'], 'mapping_profile_required')
        self.assertIn(profile.name, inspected['rejected'][0]['detail'])
        checked = self.request('definition_check_image', record=record, **fields)
        self.assertEqual(checked['error'], 'physical_mapping')
        self.assertEqual(checked['evaluation']['layout']['code'], 'mapping_profile_required')
        self.assertEqual(checked['evaluation']['directory']['status'], 'unavailable')
        self.assertFalse(profile.exists())

        profile_bytes = json.dumps(dict(track_order=TRACKS, default=FIELDS)).encode()
        profile.write_bytes(profile_bytes)
        inspected = self.success('inspect', **fields)
        checked = self.success('definition_check_image', record=record, **fields)
        self.assertEqual(checked['container'], 'td0')
        self.assertEqual(checked['entries'], [])
        self.assertEqual(checked['evaluation'], inspected['candidates'][0]['evaluation'])
        self.assertEqual(checked['evaluation']['layout']['mapping_source'], 'sidecar')
        self.assertEqual(checked['source_sha256'], hashlib.sha256(contents).hexdigest())
        self.assertFalse(archive.with_suffix('.FDF').exists())
        self.assert_intact({archive: contents, profile: profile_bytes})

    def test_native_divisibility_rejection(self):
        invalid = IMD.replace('seclen 512', 'seclen 384').encode()
        self.defs.write_bytes(invalid)
        native = subprocess.run([HELPER, 'describe', 'example-imd-8k'], cwd=self.directory,
                                capture_output=True, check=False)
        self.assertEqual(native.returncode, 1)
        self.assertIn(b'invalid disk definition', native.stderr)
        record = self.success('definition_import', text=invalid.decode())['record']
        reply = self.request('definition_save', record=record)
        self.assertEqual(reply['error'], 'invalid_definition')
        self.assertEqual(list(self.store.glob('*.json')), [])
        self.assert_intact({self.defs: invalid})

    def test_inventory_mismatch_and_malformed_json_preserve_inputs(self):
        self.success('catalogue', path=str(self.defs))
        profile = json.dumps(dict(track_order=TRACKS, default=FIELDS)).encode()
        self.write_fixture(profile)
        self.assertTrue(self.mount()['ok'])
        record = self.success('definition_import', text=IMD)['record']
        cases = (
            (profile, True, 'Container sectors differ on track 0/1'),
            (b'{"track_order": [', False, 'Expecting value'),
        )
        for content, mismatch, diagnostic in cases:
            with self.subTest(diagnostic=diagnostic):
                inputs = self.write_fixture(content, mismatch=mismatch)
                reply = self.mount()
                self.assertEqual(reply['error'], 'physical_mapping')
                self.assertIn(diagnostic, reply['message'])
                inspected = self.success('inspect', image=str(self.image))
                self.assertEqual(len(inspected['rejected']), 1)
                self.assertEqual(inspected['rejected'][0]['code'], 'physical_mapping')
                self.assertIn(diagnostic, inspected['rejected'][0]['detail'])
                checked = self.request('definition_check_image', image=str(self.image), record=record)
                self.assertEqual(checked['error'], 'physical_mapping')
                self.assertIn(diagnostic, checked['evaluation']['layout']['message'])
                self.assert_intact(inputs)

    def test_persistence_collision_revision_and_session_isolation(self):
        record = self.success('definition_import', text=RAW)['record']
        saved = self.success('definition_save', record=record)
        self.assertEqual(self.success('definition_export', record=record)['diskdefs'], RAW)
        created = self.success('new_image', format=record['identifier'], confirmed=True)
        other = self.success('definition_import', text=RAW)['record']
        self.assertEqual(self.request('definition_save', record=other)['error'], 'definition_store')
        raw = self.directory / 'empty.raw'
        raw.write_bytes(b'\xe5' * 262144)
        open_fields = dict(image=str(raw), format=record['identifier'], container='raw')
        checked = self.success('definition_check_image', image=str(raw), record=record)
        self.assertEqual(checked['entries'], [])
        self.assertEqual(self.success('definition_list')['records'], [record])
        record['definition']['maxdir'] = 64
        updated = self.success('definition_save', record=record, record_sha256=saved['record_sha256'])
        self.assertNotEqual(updated['definition_sha256'], saved['definition_sha256'])
        self.assertEqual(self.request('definition_save', record=record,
                                      record_sha256=saved['record_sha256'])['error'], 'definition_store')
        still_open = self.success('format_image', session=created['session'], confirmed=True)
        self.assertEqual(still_open['session'], created['session'])
        self.assertEqual(still_open['geometry']['directory_entries'], 128)
        self.assertEqual(self.request('new_image', format=record['identifier'], confirmed=True,
                                      definition_sha256=saved['definition_sha256'])['error'],
                         'definition_changed')
        self.close_broker(self.broker)
        self.start_broker()
        self.assertEqual(self.success('definition_list')['records'], [record])
        self.assertEqual(self.request('open', **open_fields,
                                      definition_sha256=saved['definition_sha256'])['error'],
                         'definition_changed')
        self.success('open', **open_fields, definition_sha256=updated['definition_sha256'])

    def test_unsupported_record_and_unresolved_import(self):
        record = self.success('definition_import', text=RAW)['record']
        self.store.mkdir()
        path = self.store / (record['record_id'] + '.json')
        future = b'{"schema_version": 999, "future": "preserve"}\n'
        path.write_bytes(future)
        self.assertEqual(self.success('definition_list')['unsupported'], [path.name])
        self.assertEqual(self.request('definition_save', record=record)['error'], 'definition_store')
        self.assert_intact({path: future})
        unresolved = self.success('definition_import', text=RAW.replace('end', '  mystery 7\nend'))['record']
        self.assertEqual(self.request('definition_export', record=unresolved)['error'], 'unresolved_import')
        self.success('definition_export', record=unresolved, resolved_import=True)

    def test_explicit_mapping_conversion(self):
        record = self.success('definition_import', text=IMD)['record']
        legacy = dict(track_order=TRACKS, default={}, note='preserve until confirmed',
                      tracks={f'{c}/{h}': FIELDS for c, h in TRACKS})
        inputs = self.write_fixture(json.dumps(legacy).encode())
        options = dict(record=record, image=str(self.image))
        preview = self.success('mapping_preview', **options)
        self.assertEqual(preview['previous_profile'], legacy)
        self.assertEqual(preview['profile'], dict(track_order=TRACKS, default=FIELDS))
        digest = hashlib.sha256(inputs[self.sidecar]).hexdigest()
        self.assertEqual(preview['mapping_sha256'], digest)
        self.assertEqual(self.request('mapping_write', **options, profile=preview['profile'],
                                      mapping_sha256=digest)['error'], 'confirmation_required')
        self.assertEqual(self.request('mapping_write', **options, profile=legacy,
                                      mapping_sha256=digest, confirmed=True)['error'], 'invalid_mapping')
        self.assert_intact(inputs)
        written = self.success('mapping_write', **options, profile=preview['profile'],
                               mapping_sha256=digest, confirmed=True)
        self.assertEqual(written['mapping_sha256'], hashlib.sha256(self.sidecar.read_bytes()).hexdigest())
        self.assertEqual(json.loads(self.sidecar.read_bytes()), preview['profile'])
        self.assertEqual(self.request('mapping_write', **options, profile=preview['profile'],
                                      mapping_sha256=digest, confirmed=True)['error'], 'source_changed')
        self.assert_intact({self.image: inputs[self.image], self.defs: inputs[self.defs]})


if __name__ == '__main__':
    unittest.main()
