# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional real mixed-side captures; no copyrighted disk contents are bundled."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'prototype'))
from imd_inspection import decode_imd

CONFIG = ('CPMWB_MILESTONE_DIR', 'CPMWB_IMDU', 'CPMWB_CPMLS', 'CPMWB_CPMCP')


@unittest.skipUnless(all(os.environ.get(key) for key in CONFIG),
                     'External Milestone captures and independent tools not configured')
class MilestoneCheck(unittest.TestCase):
    def test_both_heads_and_all_reference_files(self):
        source = Path(os.environ['CPMWB_MILESTONE_DIR'])
        manifest = json.loads((ROOT / 'docs/validation/v2.4-milestone/qualification.json').read_text())
        env = dict(os.environ, CPMTOOLS_DISKDEFS=str(ROOT / 'fixtures/diskdefs'))
        folders = ('Disk 1 - program files', 'Disk 2 - sample files')
        digest = lambda data: hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as temporary:
            out = Path(temporary)
            for expected, folder in zip(manifest, folders):
                with self.subTest(source=expected['source']):
                    path = source / expected['source']
                    original = path.read_bytes()
                    self.assertEqual(digest(original), expected['source_sha256'])
                    decoded = decode_imd(original)
                    self.assertEqual(len(decoded['tracks']), 80)
                    self.assertTrue(all(s['code'] in (1, 2) for t in decoded['tracks'] for s in t['sectors']))
                    for head in (0, 1):
                        raw = out / (path.stem + '-side' + str(head) + '.raw')
                        subprocess.run([os.environ['CPMWB_IMDU'], str(path), str(raw),
                                        '-B', '-Q', f'-X{1-head}=0-255'], check=True, capture_output=True)
                        payload = b''.join(s['payload'] for t in sorted(decoded['tracks'], key=lambda t:t['cylinder'])
                                           if t['head'] == head for s in sorted(t['sectors'], key=lambda s:s['id']))
                        self.assertEqual(raw.read_bytes(), payload)
                        self.assertEqual(digest(payload), expected[f'side{head}']['raw_sha256'])
                    raw = out / (path.stem + '-side0.raw')
                    listing = subprocess.run([os.environ['CPMWB_CPMLS'], '-f', 'osb1sssd', str(raw)],
                                             env=env, check=True, capture_output=True, text=True).stdout
                    names = sorted(line.strip().upper() for line in listing.splitlines()
                                   if line.strip() and not line.strip().endswith(':'))
                    self.assertEqual(names, sorted(f['name'] for f in expected['files']))
                    for entry in expected['files']:
                        destination = out / entry['name']
                        reference = (source / folder / entry['name']).read_bytes()
                        self.assertEqual(digest(reference), entry['sha256'])
                        subprocess.run([os.environ['CPMWB_CPMCP'], '-f', 'osb1sssd', str(raw),
                                        '0:' + entry['name'], str(destination)],
                                       env=env, check=True, capture_output=True)
                        self.assertEqual(destination.read_bytes(), reference)
                        self.assertEqual(len(reference), entry['bytes'])
                        self.assertEqual((source / folder / entry['name']).read_bytes(), reference)
                    self.assertEqual(path.read_bytes(), original)


@unittest.skipUnless(os.environ.get('CPMWB_MILESTONE_DIR') and os.environ.get('CPMIMAGE_HELPER')
                     and os.environ.get('CPMIMAGE_ROOT'), 'External captures and helper not configured')
class MilestoneBrokerCheck(unittest.TestCase):
    def test_opening_and_investigation_agree_without_writes(self):
        sys.path.insert(0, str(ROOT / 'prototype/tests'))
        import catalogue_check
        client = catalogue_check.CatalogueCheck()
        client.setUp()
        try:
            manifest = json.loads((ROOT / 'docs/validation/v2.4-milestone/qualification.json').read_text())
            for expected in manifest:
                path = Path(os.environ['CPMWB_MILESTONE_DIR']) / expected['source']
                original = path.read_bytes()
                def result(op, **values):
                    reply = client.request(op, **values)
                    self.assertTrue(reply['ok'], reply)
                    return reply['result']
                inspection = result('inspect', image=str(path))['imd_inspection']
                detected = result('imd_detect_filesystems', inspection=inspection['token'])['filesystems']
                self.assertEqual(detected, [dict(head=0, format='osb1sssd', files=len(expected['files']))])
                info = result('investigate', image=str(path))
                candidates = []
                for start in range(0, info['candidate_count'], 16):
                    candidates.extend(result('investigation_page', token=info['token'], start=start)['rows'])
                row = next(row for row in candidates if row['id'] == 'osb1sssd')
                self.assertEqual(row['files'], len(expected['files']))
                self.assertEqual(row['evaluation']['consistency']['status'], 'clean')
                self.assertEqual(row['mapping']['mode'], 'read_only_head_view')
                self.assertEqual(row['mapping']['head'], 0)
                self.assertEqual(row['mapping']['unselected_heads'], [1])
                self.assertFalse(row['mapping']['reverse_mapping_verified'])
                view = client.directory / (path.stem + '.raw')
                result('imd_prepare_view', inspection=inspection['token'], head=0,
                       format='osb1sssd', destination=str(view))
                self.assertEqual(hashlib.sha256(view.read_bytes()).hexdigest(), expected['side0']['raw_sha256'])
                opened = result('open', image=str(view), format='osb1sssd', container='raw', read_only=True)
                for entry in expected['files']:
                    destination = client.directory / entry['name']
                    result('export', session=opened['session'], name='00'+entry['name'], destination=str(destination))
                    self.assertEqual(hashlib.sha256(destination.read_bytes()).hexdigest(), entry['sha256'])
                rejected = client.request('save_plan', session=opened['session'], destination=str(client.directory/'forbidden.IMD'))
                self.assertFalse(rejected['ok'])
                self.assertEqual(rejected['error'], 'read_only')
                self.assertEqual(path.read_bytes(), original)
        finally:
            client.tearDown()
            client.doCleanups()


if __name__ == '__main__':
    unittest.main(verbosity=2)
