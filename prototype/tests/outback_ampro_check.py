# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional OUTBACK stress case. Ampro contents are historical, traversal is synthetic."""
import hashlib
import json
import os
from pathlib import Path
import unittest

import catalogue_check

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.environ.get('CPMWB_AMPRO_RAW'), 'External Ampro RAW not configured')
class DerivedOutbackCheck(unittest.TestCase):
    setUp = catalogue_check.CatalogueCheck.setUp
    tearDown = catalogue_check.CatalogueCheck.tearDown
    request = catalogue_check.CatalogueCheck.request

    def result(self, op, **kwargs):
        response = self.request(op, **kwargs)
        self.assertTrue(response['ok'], response)
        return response['result']

    def test_repacked_ampro_files_and_logical_view(self):
        expected = json.loads((ROOT / 'docs/validation/v2.4-ampro/qualification.json').read_text())
        source = Path(os.environ['CPMWB_AMPRO_RAW'])
        raw = source.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), expected['raw_sha256'])
        # Construct physical records independently, in cylinder/head scan order.
        imd = bytearray(b'IMD 1.18: synthetic OUTBACK with Ampro payloads\r\n\x1a')
        scan = [17, 22, 18, 23, 19, 24, 20, 25, 21, 26]
        for cylinder in range(40):
            for head in (0, 1):
                logical = cylinder if head == 0 else 79 - cylinder
                imd.extend([5, cylinder, head, 10, 2, *scan])
                for sector in scan:
                    offset = (logical * 10 + sector - 17) * 512
                    imd.append(1)
                    imd.extend(raw[offset:offset + 512])
        image = self.directory / 'repacked.imd'
        image.write_bytes(imd)
        profile = expected['profile'].copy()
        profile['track_order'] = [[c, 0] for c in range(40)] + [[c, 1] for c in range(39, -1, -1)]
        image.with_suffix('.imd.mapping.json').write_text(json.dumps(profile))
        opened = self.result('open', image=str(image), format='ampro400d', container='imd')
        token = opened['session']
        self.assertEqual(sorted(e['name'] for e in opened['entries']),
                         sorted(e['name'] for e in expected['files']))
        for index, entry in enumerate(expected['files']):
            destination = self.directory / f'file-{index}'
            self.result('export', session=token, name=entry['name'], destination=str(destination))
            self.assertEqual(hashlib.sha256(destination.read_bytes()).hexdigest(),
                             entry['sha256'], entry['name'])
        output = self.directory / 'logical.raw'
        options = dict(session=token, destination=str(output), container='raw')
        plan = self.result('save_plan', **options)
        self.result('save', plan=plan, confirm_sidecar=True, **options)
        self.assertEqual(output.read_bytes(), raw)
        self.assertEqual(image.read_bytes(), imd)
        self.assertEqual(source.read_bytes(), raw)


if __name__ == '__main__':
    unittest.main(verbosity=2)
