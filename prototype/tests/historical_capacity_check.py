# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only DSM experiments on copies of specific already-qualified images."""
import json
import os
from pathlib import Path
import re
import struct
import unittest

import catalogue_workload_check as workload
import historical_collection_check as controls


# The pinned verification reports supply independent input, file and boot hashes.
# Each case specifies the RAW offset of its DPB and any expected IMD refusal.
CASES = [
    ('DEC2', 'dec_pro', 'pcom-cpm', 194, 5769, None,
     'a03808d48c4a791ac8d2dab542a22f6a891d6e0067c939e695d5608df5cb2a02'),
    ('MAG1', 'magic-cpm224', 'magic-s', 194, 5863, None,
     '95c119f18d5e95da17acc58b52750089613d9a433883072662f5d8c6a0b7c3d5'),
    ('AST1', '17153', 'aster-ct', 389, 6016, None,
     'a1d56886b4bfb2c0a95d7d7e05359f87d55095765ce2abf7cad04c4467adb80f'),
    ('DEC2', 'dec_pro', 'decdstar', 194, 7925, 'Container sectors differ',
     'ef487fc79ed9277a708516479bff33fe678e8c2396a79c3495674523d923f312'),
    ('DEC2', 'dec_pro', 'drcpm86', 194, 7925, 'empty track',
     '2ad1a42a191399b2742bae8ed34d6bc094c16b56735fbe265d2f21bc0bd063e6'),
]


@unittest.skipUnless(os.environ.get('CPMWB_KRAEMER_FILE') and os.environ.get('CPMWB_VERIFIED_DIR'),
                     'external 22DISK definitions and verification records')
class HistoricalCapacityCheck(unittest.TestCase):
    def test_image_specific_dsm_trials(self):
        text = controls.collection()
        lines = text.splitlines(keepends=True)
        sources = {e['name']: ''.join(lines[e['line']-1:e['end']])
                   for e in controls.index_blocks(text) if e['kind'] == '22DISK' and e['end']}
        broker = workload.CatalogueWorkload()
        self.addCleanup(broker.doCleanups)
        broker.setUp()
        request = broker.request
        for code, fmt, disk, dsm, offset, rejection, digest in CASES:
            folder = Path(os.environ['CPMWB_VERIFIED_DIR']) / fmt / disk
            report = folder / 'VERIFICATION.json'
            self.assertEqual(workload.digest(report), digest)
            refs = json.loads(report.read_bytes())
            self.assertEqual(refs['format'], fmt)
            source = sources[code]
            self.assertIn('review_only', request('definition_import', text=source))
            # Only change a copy in this temporary test store. The application
            # never supplies a replacement DSM based on an ID or image name.
            trial, substitutions = re.subn(r'\bDSM\s+\d+', f'DSM {dsm}', source)
            self.assertEqual(substitutions, 1)
            rec = request('definition_import', text=trial)['record']
            rec['identifier'] = 'trial-' + disk
            request('definition_save', record=rec)
            for kind in ('raw', 'imd'):
                with self.subTest(disk=disk, container=kind):
                    src = folder / f'{disk}.{kind}'
                    path = broker.folder / src.name
                    path.write_bytes(src.read_bytes())
                    sha = next(r['sha256'] for r in refs['sources'] if r['container'] == kind)
                    self.assertEqual(workload.digest(path), sha)
                    if kind == 'raw':
                        # Compare the boot DPB in bytes. Aster counts cylinders.
                        spt, _, _, _, last, _, _, _, _, off = struct.unpack_from(
                            '<HBBBHHBBHH', path.read_bytes(), offset)
                        self.assertEqual(last, dsm)
                        self.assertEqual(spt * off * 128, refs['boot']['bytes'])
                    args = dict(image=str(path), format=rec['identifier'], container=kind)
                    if kind == 'imd' and rejection:
                        failed = broker.receive(broker.send('open', **args))
                        self.assertFalse(failed['ok'])
                        self.assertIn(rejection, failed['message'])
                    else:
                        opened = request('open', **args)
                        files = refs['file_hashes']
                        self.assertEqual(set(files), {e['name'] for e in opened['entries']})
                        for i, (name, meta) in enumerate(files.items()):
                            out = broker.folder / f'{path.name}-{i}'
                            request('export', session=opened['session'], name=name, destination=str(out))
                            self.assertEqual(workload.digest(out), meta['sha256'], name)
                        boot = broker.folder / f'{path.name}-boot'
                        request('systems_export', session=opened['session'], path=str(boot))
                        self.assertEqual(workload.digest(boot), refs['boot']['sha256'])
                    self.assertEqual(workload.digest(path), sha)
                    self.assertEqual(workload.digest(src), sha)
