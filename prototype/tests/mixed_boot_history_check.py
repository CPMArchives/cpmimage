# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the staged broker on a private copy of a reference mixed-density IMD."""
import hashlib
import json
import os
from pathlib import Path
import unittest

import catalogue_check


@unittest.skipUnless(os.environ.get('CPMWB_LIFEBOAT_IMD'), 'external trs5/lifeboat IMD')
class MixedBootHistoryCheck(unittest.TestCase):
    setUp = catalogue_check.CatalogueCheck.setUp
    tearDown = catalogue_check.CatalogueCheck.tearDown
    request = catalogue_check.CatalogueCheck.request

    def result(self, op, **fields):
        response = self.request(op, **fields)
        self.assertTrue(response['ok'], response.get('message'))
        return response['result']

    def test_lifeboat_preserves_fm_and_mfm_boot_bytes_and_files(self):
        root = Path(__file__).resolve().parents[2]
        manifest = root / 'docs/validation/v2.4-candidates/qualification.json'
        refs = json.loads(manifest.read_text(encoding='utf-8'))
        reference, = [r for r in refs if r['name'] == 'lifeboat' and r['format'] == 'trs5']
        source, = [s for s in reference['sources'] if s['container'] == 'imd']
        original = Path(os.environ['CPMWB_LIFEBOAT_IMD']).read_bytes()
        self.assertEqual(hashlib.sha256(original).hexdigest(), source['sha256'])
        image = self.directory / 'anonymous.imd'
        image.write_bytes(original)
        opened = self.result('open', image=str(image), format='trs5', container='imd')
        session = opened['session']
        metadata = self.result('source_metadata', session=session)
        self.assertEqual(metadata['mixed_density']['body_tracks'], 76)
        skip = opened['read_only_view']['skip_hypothesis']
        self.assertEqual(metadata['skip_hypothesis'], skip)
        self.assertEqual((skip['fm_bytes'], skip['additional_prefix_bytes'], skip['reserved_bytes']),
                         (3328, 8192, 0))
        self.assertEqual(skip['directory_offset'], reference['boot']['bytes'])
        self.assertEqual(self.request('systems_import', session=session)['error'], 'read_only')
        boot = self.directory / 'boot.bin'
        self.result('systems_export', session=session, path=str(boot))
        self.assertEqual(hashlib.sha256(boot.read_bytes()).hexdigest(), reference['boot']['sha256'])
        files = {}
        for index, entry in enumerate(opened['entries']):
            target = self.directory / f'export-{index}.bin'
            self.result('export', session=session, name=entry['name'], destination=str(target))
            payload = target.read_bytes()
            files[entry['name']] = dict(bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest())
        self.assertEqual(len(opened['entries']), reference['files'])
        self.assertEqual(files, reference['file_hashes'])
        self.assertEqual(image.read_bytes(), original)
