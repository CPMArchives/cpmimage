# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare exported CP/M file bytes with the expanded SIG/M archive."""
import json
import os
from pathlib import Path
import unittest

import catalogue_workload_check as workload
from catalogue_workload_check import SIGM, digest


@unittest.skipUnless(os.environ.get('CPMWB_SIGM_DIR'), 'external SIGM controls')
class SigmExports(unittest.TestCase):
    setUp = workload.CatalogueWorkload.setUp
    close = workload.CatalogueWorkload.close
    send = workload.CatalogueWorkload.send
    receive = workload.CatalogueWorkload.receive
    request = workload.CatalogueWorkload.request

    def test_expanded_files(self):
        refs = Path(__file__).resolve().parents[2]/'docs/validation/v2.6-catalogue/sigm-file-references.json'
        manifest = json.loads(refs.read_bytes())
        for number, (_, count, sha) in SIGM.items():
            name = f'SIGMV{number}.DSK'
            image = self.folder/f'{number}.raw'
            image.write_bytes((Path(os.environ['CPMWB_SIGM_DIR'])/name).read_bytes())
            self.assertEqual(digest(image), sha)
            opened = self.request('open', image=str(image), format='ibm-3740', container='raw')
            self.assertEqual(len(opened['entries']), count)
            expected = manifest[name]
            self.assertEqual({row['name'] for row in opened['entries']}, set(expected))
            for i, (entry, reference) in enumerate(expected.items()):
                with self.subTest(image=name, entry=entry):
                    dest = self.folder/f'{number}-{i}.bin'
                    self.request('export', session=opened['session'], name=entry, destination=str(dest))
                    self.assertEqual(dest.stat().st_size, reference['bytes'])
                    self.assertEqual(digest(dest), reference['sha256'])
            self.assertEqual(digest(image), sha)
