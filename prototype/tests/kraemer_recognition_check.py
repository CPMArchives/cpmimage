# SPDX-License-Identifier: GPL-3.0-or-later
"""Historical regression controls. The collection is only used as a source of copies."""
import json
import os
from pathlib import Path
import sys
import unittest

import catalogue_workload_check as workload
from catalogue_workload_check import digest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
from check_kraemer_images import read, fingerprint
from container_mapping import side_order_candidates, strict_profile, update_imd_payloads

CASES = json.loads((ROOT/'docs/validation/v2.7-kraemer/images.json').read_bytes())


@unittest.skipUnless(os.environ.get('CPMWB_KRAEMER_DISKS'), 'private Kraemer disk directory')
class HistoricalRecognition(unittest.TestCase):
    def setUp(self):
        self.disks = Path(os.environ['CPMWB_KRAEMER_DISKS'])
        self.b = workload.CatalogueWorkload()
        self.b.setUp()
        self.addCleanup(self.b.doCleanups)
        self.b.request('catalogue')

    def exercise(self, case, kind):
        fmt = case['definition']
        avatar = fmt == 'avatar-tc1'
        folder = self.disks/('avatar' if avatar else 'Oettle-Reichler')
        if not folder.is_dir():
            folder = self.disks
        original = folder/case['capture' if kind == 'imd' else 'raw_file']
        expected = case[kind+'_sha256']
        self.assertEqual(digest(original),expected)
        temp = self.b.folder/original.stem
        temp.mkdir(exist_ok=True)
        path = temp/('renamed.'+kind)
        path.write_bytes(original.read_bytes())
        # Keep one full search per geometry to compare competing definitions.
        full = case['capture'] in ('AVARTAR2.IMD','001.IMD','005.IMD','008.IMD')
        inspection = self.b.request('inspect', image=str(path), prefer_reviewed=not full)
        rows = inspection['candidates']
        self.assertEqual(inspection.get('reviewed_format'),fmt,inspection.get('detection_warning'))
        self.assertEqual(rows[0]['id'],fmt)
        self.assertEqual(inspection['source_sha256'],expected)
        entry = rows[0]['evaluation']
        self.assertTrue(entry['reviewed_layout'])
        self.assertEqual(entry['consistency']['status'],'clean')
        self.assertNotIn('recorded_parameter_conflicts',entry)
        if full and fmt == 'oer-epc-780' and kind == 'imd':
            peer = next(r for r in rows if r['id']=='22disk-dat2')
            self.assertEqual(peer['evaluation']['layout']['source_view']['kind'],'logical_sector_units')
            self.assertLess(entry['rank'],peer['evaluation']['rank'])
        alt = (folder/case['raw_file']).read_bytes()
        if avatar:
            boot = b''.join(alt[i:i+5120] for i in (0,10240,20480))
            if 'outback_sha256' in case:
                self.assertIn('OUTBACK',entry['evidence'])
                if kind == 'imd':
                    self.assertEqual(entry['layout']['side_order'],'outback')
            else:
                self.assertIn('unresolved',entry['evidence'])
            if kind == 'raw' or 'outback_sha256' not in case:
                self.assertEqual(entry['layout']['kind'],'read_only_filesystem_view')
        else:
            boot = alt[:case['boot_bytes']]
        files = read(self.b,path,fmt,kind,boot)
        if 'manifest_sha256' in case:
            self.assertEqual(fingerprint(files),case['manifest_sha256'])
        else:
            self.assertEqual(files,{'avatar.sys':[15360,'6153898f884303bfcf5a0e3ab5457af4d4c239dd930a427c0e2b77e371fb3b7e']})
        self.assertEqual(digest(path),expected)
        self.assertEqual(digest(original),expected)
        self.assertEqual(list(temp.iterdir()),[path])
        print(original.name,fmt,len(files),flush=True)

    def test_imd(self):
        for case in CASES:
            with self.subTest(capture=case['capture']):
                self.exercise(case,'imd')

    def test_raw(self):
        seen = set()
        for case in CASES:
            if case['raw_sha256'] not in seen:
                with self.subTest(capture=case['raw_file']):
                    self.exercise(case,'raw')
                seen.add(case['raw_sha256'])

    def test_changed_payload_and_manual_mapping(self):
        folder = self.disks/'avatar'
        if not folder.is_dir():
            folder = self.disks
        data = (folder/'AVARTAR2.IMD').read_bytes()
        image = self.b.folder/'AVARTAR2.IMD'
        image.write_bytes(data)
        q = self.b.request
        info = q('inspect',image=str(image),prefer_reviewed=True)
        self.assertEqual(info['reviewed_format'],'avatar-tc1')
        geom = dict(tracks=80,sectors_per_track=10,sector_size=512,offset=0)
        mappings = dict(side_order_candidates(data,geom,include_outback=True))
        sidecar = Path(str(image)+'.mapping.json')
        sidecar.write_text(json.dumps(strict_profile(mappings['side_major'])))
        stale = self.b.receive(self.b.send('open',image=str(image),format='avatar-tc1',container='imd',
                                         require_reviewed=True,source_sha256=info['source_sha256']))
        self.assertEqual(stale.get('error'),'source_changed')
        explicit = q('open',image=str(image),format='avatar-tc1',container='imd')
        self.assertNotIn('interpretation_notice',explicit)
        sidecar.unlink()
        # Alter every side-one sector without changing the boot bytes or directory.
        raw = bytearray((folder/'AVARTAR2.RAW').read_bytes())
        for i in range(5120,len(raw),10240):
            raw[i:i+5120] = bytes(5120)
        altered = self.b.folder/'unrelated.raw'
        altered.write_bytes(raw)
        report = q('inspect',image=str(altered),prefer_reviewed=True,catalogue_only=True)
        self.assertNotIn('reviewed_format',report)
        self.assertIn('OUTBACK',report['detection_warning'])
        rejected = self.b.receive(self.b.send('open',image=str(altered),format='avatar-tc1',container='raw'))
        self.assertEqual(rejected.get('error'),'mapping_profile_required')
        image.write_bytes(data + b'\x00')
        stale = self.b.receive(self.b.send('open',image=str(image),format='avatar-tc1',container='imd',
                                         source_sha256=info['source_sha256']))
        self.assertEqual(stale.get('error'),'source_changed')

    def test_modified_epc_boot_keeps_physical_preference_without_auto_opening(self):
        folder = self.disks/'Oettle-Reichler'
        if not folder.is_dir():
            folder = self.disks
        original = (folder/'005.IMD').read_bytes()
        raw = bytearray((folder/'005.img').read_bytes())
        raw[0] ^= 1
        geometry = dict(tracks=160,sectors_per_track=5,sector_size=1024,offset=0)
        mapping = dict(side_order_candidates(original,geometry))['alternating']
        path = self.b.folder/'005.IMD'
        path.write_bytes(update_imd_payloads(original,mapping,bytes(raw)))
        info = self.b.request('inspect',image=str(path),prefer_reviewed=True)
        self.assertNotIn('reviewed_format',info)
        names = [row['id'] for row in info['candidates']]
        self.assertLess(names.index('oer-epc-780'), names.index('22disk-dat2'))

    def test_linked_raw(self):
        for case in CASES:
            if case['capture'] not in ('AVARTAR2.IMD','005.IMD'):
                continue
            directory = self.disks/('avatar' if case['definition']=='avatar-tc1' else 'Oettle-Reichler')
            if not directory.is_dir():
                directory = self.disks
            for name in (case['capture'],case['raw_file']):
                (self.b.folder/name).write_bytes((directory/name).read_bytes())
            source = self.b.folder/case['raw_file']
            inspection = self.b.request('inspect',image=str(source),prefer_reviewed=True)
            self.assertEqual(inspection.get('reviewed_format'),case['definition'])
            self.assertEqual(digest(source),case['raw_sha256'])

    def test_competing_collection_images(self):
        verified = self.disks/'_VERIFIED'
        if not verified.is_dir():
            self.skipTest('local verification archive unavailable')
        for fmt, stem in [('22disk-tel5','vsx-cpm'), ('multitech-mic540','mic504_1')]:
            with self.subTest(definition=fmt):
                folder = verified/fmt/stem
                record = json.loads((folder/'VERIFICATION.json').read_bytes())
                image = self.b.folder/(stem+'.raw')
                data = (folder/image.name).read_bytes()
                self.assertEqual(len(data),737280)
                image.write_bytes(data)
                report = self.b.request('inspect',image=str(image),prefer_reviewed=True)
                self.assertEqual(report.get('reviewed_format'),fmt)
                row = report['candidates'][0]
                self.assertEqual(row['id'],fmt)
                self.assertEqual(row['evaluation']['directory']['entries'],record['files'])
                opened = self.b.request('open',image=str(image),format=fmt,container='raw',
                                        require_reviewed=True,source_sha256=report['source_sha256'])
                out = self.b.folder/(stem+'.bin')
                self.b.request('export',session=opened['session'],name=record['gui_file'],destination=str(out))
                self.assertEqual(digest(out),record['gui_sha256'])
                self.assertEqual(image.read_bytes(),data)

    def test_sparse_teledisk(self):
        folder = self.disks/'avatar'
        original = (folder if folder.is_dir() else self.disks)/'avtr-tc1.td0'
        if not original.exists():
            self.skipTest('Avatar TD0 unavailable')
        image = self.b.folder/'archive.td0'
        image.write_bytes(original.read_bytes())
        info = self.b.request('inspect',image=str(image),prefer_reviewed=True)
        self.assertEqual(info.get('reviewed_format'),'avatar-tc1',info.get('detection_warning'))
        opened = self.b.request('open',image=str(image),format='avatar-tc1',container='td0')
        self.assertEqual(opened['read_only_view']['order'],'equivalent')
        exported = self.b.folder/'system'
        self.b.request('export',session=opened['session'],name='00AVATAR.SYS',destination=str(exported))
        self.assertEqual(digest(exported),'6153898f884303bfcf5a0e3ab5457af4d4c239dd930a427c0e2b77e371fb3b7e')
        self.assertEqual(digest(image),digest(original))
