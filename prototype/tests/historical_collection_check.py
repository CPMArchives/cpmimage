# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional checks against the December 13 Kraemer export and SIG/M references."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

import catalogue_workload_check as workload

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from disk_format import render_definition
from historical_import import convert, index_blocks, ReviewOnly


def collection():
    content = Path(os.environ['CPMWB_KRAEMER_FILE']).read_bytes()
    if hashlib.sha256(content).hexdigest() != '0c1803f56f6fdd10548becbe5d0bccddb5251e41a13bf58e3a3e5f7f90fe1481':
        raise ValueError('Use the December 13, 2026 Kraemer export for this regression.')
    return content.decode('ascii')


@unittest.skipUnless(os.environ.get('CPMWB_KRAEMER_FILE'), 'external 22DISK definitions')
class HistoricalCollectionCheck(unittest.TestCase):
    def test_native_validation_of_conversions(self):
        text = collection()
        lines = text.splitlines(keepends=True)
        counts = Counter()
        for item in index_blocks(text):
            if item['kind'] != '22DISK':
                continue
            if item['end'] is None:
                counts['incomplete'] += 1
                continue
            source = ''.join(lines[item['line']-1:item['end']])
            try:
                record = convert(source).record
            except ReviewOnly:
                counts['review'] += 1
                continue
            with self.subTest(identifier=item['name']):
                self.assertEqual(record['import_source']['diskdefs_text'], source)
                g = render_definition(record).describe(os.environ['CPMIMAGE_HELPER'])
                fields = record['definition']
                self.assertEqual(g['extent_factor'], fields['logicalextents'])
                self.assertEqual(g['directory_blocks'], fields['dirblks'])
                self.assertEqual(g['skew_table'], fields['skew']['slots'])
                counts['draft'] += 1
        self.assertEqual(counts, dict(incomplete=8, review=292, draft=282))

    @unittest.skipUnless(os.environ.get('CPMWB_SIGM_DIR'), 'external SIG/M volumes')
    def test_a1_against_sigm(self):
        broker = workload.CatalogueWorkload()
        self.addCleanup(broker.doCleanups)
        broker.setUp()
        request = broker.request
        text = collection()
        choices = request('definition_import', text=text)['choices']
        primary = [i for i, row in enumerate(choices) if row['kind'] == '22DISK']
        self.assertEqual(len(primary), 582)
        index, = [i for i in primary if choices[i]['name'] == 'A1']
        rec = request('definition_import', text=text, block_index=index)['record']
        origin = rec['import_source']['diskdefs_text']
        commas = origin.replace('FM HIGH','FM, HIGH').replace('26 128','26,128')
        self.assertNotEqual(commas, origin)
        original = request('definition_import', text=commas)['record']
        for field in ('definition', 'layout'):
            self.assertEqual(original[field], rec[field])
        request('definition_save', record=rec)
        refs = Path(__file__).resolve().parents[2]/'docs/validation/v2.6-catalogue/sigm-file-references.json'
        for image, files in json.loads(refs.read_bytes()).items():
            source = Path(os.environ['CPMWB_SIGM_DIR'])/image
            temp = broker.folder/'test.raw'
            temp.write_bytes(source.read_bytes())
            expected = workload.SIGM[Path(image).stem.removeprefix('SIGMV')][2]
            self.assertEqual(workload.digest(temp), expected)
            opened = request('open', image=str(temp), format=rec['identifier'], container='raw')
            self.assertEqual(set(files), {r['name'] for r in opened['entries']})
            for i, (name, meta) in enumerate(files.items()):
                with self.subTest(image=image, name=name):
                    dest = broker.folder/(image+str(i))
                    request('export', session=opened['session'], name=name, destination=str(dest))
                    self.assertEqual(dest.stat().st_size, meta['bytes'])
                    self.assertEqual(workload.digest(dest), meta['sha256'])
            self.assertEqual(workload.digest(temp), expected)
            self.assertEqual(workload.digest(source), expected)
        self.assertEqual(collection(), text)
