# SPDX-License-Identifier: GPL-3.0-or-later
"""Reviewed capture evidence and optional private regression checks."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'prototype/tests')]
from build_bundled_catalogue import verified_captures
import catalogue_workload_check as workload


digest = workload.digest


def fixture(name):
    return json.loads((ROOT/'fixtures'/f'diskdefs-{name}.json').read_bytes())


class Evidence(unittest.TestCase):
    def test_revisions_and_collisions(self):
        entries = fixture('provenance')['entries']
        associations = fixture('associations')['associations']
        group = fixture('verified-captures')['amp3']
        def sample():
            return deepcopy({'amp3': group})

        records = sample()
        records['amp3']['definition_sha256'] = '0'*64
        with self.assertRaises(ValueError):
            verified_captures(entries, associations, records)
        for field in ('reference', 'manifest_sha256', 'boot_sha256'):
            records = sample()
            records['amp3']['disks']['e-ulcalc'][field] = 'broken'
            with self.assertRaises(ValueError):
                verified_captures(entries, associations, records)
        records = sample()
        disks = records['amp3']['disks']
        disks['e-ulcalc']['sources']['raw'] = disks['eaglii-a']['sources']['raw']
        with self.assertRaises(ValueError):
            verified_captures(entries, associations, records)

    @unittest.skipUnless(os.environ.get('CPMWB_VERIFIED_ROOT'), 'private _VERIFIED archive')
    def test_recorded_manifests(self):
        root = Path(os.environ['CPMWB_VERIFIED_ROOT'])
        groups = fixture('verified-captures')
        for fmt, group in groups.items():
            for name, record in group['disks'].items():
                if record['reference'] in ('cross-container', 'independent-allocation'):
                    continue
                with self.subTest(fmt=fmt, disk=name):
                    path = root/fmt/name/'VERIFICATION.json'
                    self.assertEqual(digest(path), record['reference'])
                    saved = json.loads(path.read_bytes())
                    manifest = [dict(name=k, bytes=v['bytes'], sha256=v['sha256'])
                                for k, v in sorted(saved['file_hashes'].items())]
                    proof = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
                    self.assertEqual(proof, record['manifest_sha256'])
                    self.assertEqual(saved['format'], fmt)
                    self.assertTrue(saved['boot']['complete'])
                    self.assertEqual(saved['boot']['sha256'], record['boot_sha256'])
                    self.assertEqual(saved['boot']['bytes'], record['boot_bytes'])
                    self.assertEqual(len(manifest), record['files'])
                    self.assertEqual({s['container']: s['sha256'] for s in saved['sources']}, record['sources'])


@unittest.skipUnless(os.environ.get('CPMWB_VERIFIED_ROOT'), 'private _VERIFIED archive')
class Recognition(unittest.TestCase):
    def setUp(self):
        self.root = Path(os.environ['CPMWB_VERIFIED_ROOT'])
        self.b = workload.CatalogueWorkload()
        self.b.setUp()
        self.addCleanup(self.b.doCleanups)
        self.b.request('catalogue')

    def exercise(self, src, fmt, *, paired=False, read_only=False):
        image = self.b.folder/(str(self.b.serial)+src.suffix)
        image.write_bytes(src.read_bytes())
        if paired:
            for suffix in ('.td0', '.imd'):
                sibling = src.with_suffix(suffix)
                if sibling.is_file() and sibling != src:
                    image.with_suffix(suffix).write_bytes(sibling.read_bytes())
        before = digest(image)
        report = self.b.request('inspect', image=str(image), prefer_reviewed=True)
        self.assertEqual(report.get('reviewed_format'), fmt, report.get('detection_warning'))
        if fmt is None:
            return
        self.assertEqual(report['proposal_tested'], 0)
        self.assertEqual(report['near_match'], {})
        row = report['candidates'][0]
        self.assertEqual(row['id'], fmt)
        self.assertTrue(row['evaluation']['reviewed_layout'])
        result = self.b.request('open', image=str(image), format=fmt, container=report['container'],
                                require_reviewed=True, source_sha256=before,
                                definition_sha256=row['definition_sha256'])
        self.assertTrue(result['reviewed_layout'])
        self.assertEqual(len(result['entries']), row['evaluation']['file_verification']['files'])
        if read_only:
            self.assertIn('read_only_view', result)
        self.assertEqual(digest(image), before)
        self.assertEqual(digest(src), before)

    @unittest.skipUnless(os.environ.get('CPMWB_CAPTURE_MATRIX'), 'optional capture matrix')
    def test_collection_matrix(self):
        import csv
        with Path(os.environ['CPMWB_CAPTURE_MATRIX']).open(encoding='utf-8') as stream:
            for row in csv.DictReader(stream):
                with self.subTest(source=row['source']):
                    src = self.root/row['source']
                    self.assertEqual(digest(src), row['sha256'])
                    self.exercise(src, row['automatic'] or None, paired=True,
                                  read_only=bool(row['read_only_view']))

    def test_original_ties_and_read_only_views(self):
        for fmt, stem, paired in [('amp2', 'mmsb180c', False), ('amp3', 'e-ulcalc', False),
                                  ('amp3', 'md05dsk1', True), ('HP25', '100-cond', False),
                                  ('kpii', 'kii-blnk', True), ('morsddd', 'momd2r1x', False)]:
            with self.subTest(fmt=fmt, disk=stem):
                self.exercise(self.root/fmt/stem/(stem+'.raw'), fmt, paired=paired, read_only=fmt!='amp2')
        self.exercise(self.root/'myz80/a.dsk', 'myz80', read_only=True)

    def test_changed_copy_and_conflicting_reservation(self):
        src = self.root/'amp3/e-ulcalc/e-ulcalc.raw'
        path = self.b.folder/src.name
        path.write_bytes(src.read_bytes())
        report = self.b.request('inspect', image=str(path), prefer_reviewed=True)
        self.assertEqual(report['reviewed_format'], 'amp3')
        self.assertEqual(report['proposal_tested'], 0)
        self.assertEqual(report['near_match'], {})
        data = bytearray(path.read_bytes())
        data[10240 + 128*32] = 0  # First slot outside the smaller directory.
        path.write_bytes(data)
        failure = self.b.receive(self.b.send('open', image=str(path), format='amp3',
                                             container='raw', require_reviewed=True))
        self.assertEqual(failure.get('error'), 'source_changed')
        self.exercise(path, None)
        self.exercise(self.root/'ibmpc-514ds/eagle-p1/eagle-p1.raw', None)
