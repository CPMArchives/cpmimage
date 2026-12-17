# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the staged broker on a private copy of a reference mixed-density IMD."""
import base64
import hashlib
import json
import os
from pathlib import Path
import unittest

import catalogue_check


class MixedBootHistoryCheck(unittest.TestCase):
    setUp = catalogue_check.CatalogueCheck.setUp
    tearDown = catalogue_check.CatalogueCheck.tearDown
    request = catalogue_check.CatalogueCheck.request

    def result(self, op, **fields):
        response = self.request(op, **fields)
        self.assertTrue(response['ok'], response.get('message'))
        return response['result']

    @unittest.skipUnless(os.environ.get('CPMWB_VERIFIED_DIR'), 'external mixed-density IMDs')
    def test_skip_comparisons_reproduce_archived_files_and_boot_hashes(self):
        refs = Path(__file__).resolve().parents[2] / 'docs/validation'
        nec = json.loads((refs/'v2.4-nec-apc/qualification.json').read_bytes())
        ibx, = [r for r in json.loads((refs/'v2.4-recognition/research-master-qualification.json').read_bytes())
                if r['name'] == 'mbc3000']
        for name, reference, offset, boot, directory, files in (
                ('tdos-cmd', nec, 9984, 0, 9984, nec['files']),
                ('mbc3000', ibx, 0, 104, 23296, ibx['file_hashes'])):
            with self.subTest(name=name):
                fmt = reference['format']
                image = self.directory / 'anonymous.imd'
                source = Path(os.environ['CPMWB_VERIFIED_DIR'])/fmt/name/(name+'.imd')
                original = source.read_bytes()
                imd, = [s for s in reference['sources'] if s['container'] == 'imd']
                self.assertEqual(hashlib.sha256(original).hexdigest(), imd.get('source_sha256') or imd['sha256'])
                image.write_bytes(original)
                info = self.result('investigate', image=str(image), known=dict(
                    sector_size=256, sectors_per_track=26, offset=offset, boot_sectors=boot,
                    tracks=152 if offset else 154, block_size=2048 if offset else 4096,
                    directory_entries=256 if offset else 128))
                token = info['token']
                row, = [r for r in self.result('investigation_page', token=token)['rows'] if r['id'] == fmt]
                report = self.result('investigation_compare_orders', token=token, comparison_id=row['comparison_id'])
                plan = report['skip_hypothesis']
                self.assertEqual(plan['directory_offset'], directory)
                self.assertEqual(plan['fm_in_boot'], not offset)
                self.assertEqual(plan['additional_prefix_bytes'], 6656 if offset else 0)
                self.assertEqual(plan['reserved_mfm_bytes'], 0 if offset else 19968)
                alt, out, back = report['trials']
                self.assertEqual(alt['order'], 'alternating')
                self.assertEqual(alt['directory_track'], [1 if offset else 2, 0])
                self.assertEqual(alt['boot_sha256'], reference.get('boot_prefix_sha256') or reference['boot']['sha256'])
                self.assertEqual(alt['status'], 'complete')
                self.assertEqual(alt['files'], files)
                for trial in (out, back):
                    self.assertNotEqual(trial.get('files'), files)
                self.assertEqual(image.read_bytes(), original)


    @unittest.skipUnless(os.environ.get('CPMWB_LIFEBOAT_IMD'), 'external trs5/lifeboat IMD')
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
        location = metadata['directory_location']
        self.assertEqual(location['directory_offset'], 11520)
        self.assertEqual((location['cylinder'], location['head'], location['sector_id']), (2, 0, 1))
        sector = self.result('source_metadata', session=session, track_index=location['track_index'],
                             sector_index=location['sector_index'])
        self.assertEqual(sector['id'], [2, 0, 1])
        # Reference lifeboat.raw[11520:12544], beginning with the PIP.COM entry.
        self.assertEqual(hashlib.sha256(base64.b64decode(sector['data'])).hexdigest(),
                         'a587d468844e1b99380299a3fa73164884fe0d67219a6ffb3c0a849dd324415c')
        # Follow native extent pointers through the inspector, independently of export.
        allocation = self.result('filesystem_structure', session=session, view='blocks')
        self.assertTrue(allocation['physical_links'])
        self.assertEqual(metadata['mixed_blocks'], allocation['block_count'])
        self.assertEqual(metadata['revision'], allocation['revision'])
        extents = self.result('filesystem_structure', session=session, view='extents')
        self.assertIsNone(extents['next_start'])
        rebuilt = {}
        for row in sorted(extents['rows'], key=lambda r: r['extent']):
            key = f"{row['user']:02d}{row['name']}.{row['extension']}"
            chunk = bytearray()
            for block in row['pointers']:
                if block is None:
                    continue
                linked = self.result('source_metadata', session=session, revision=allocation['revision'], block=block)
                self.assertEqual(len(linked['block_sectors']), 2)
                for i, link in enumerate(linked['block_sectors']):
                    record = self.result('source_metadata', session=session, track_index=link['track_index'],
                                         sector_index=link['sector_index'])
                    self.assertEqual(record['id'], [link['cylinder'], link['head'], link['id']])
                    fs = record['filesystem']
                    self.assertEqual((fs['block'], fs['block_offset'], fs['payload_offset']),
                                     (block, 1024*i, link['payload_offset']))
                    chunk.extend(base64.b64decode(record['data']))
            rebuilt.setdefault(key, bytearray()).extend(chunk[:row['record_count'] * 128])
        self.assertEqual({k: dict(bytes=len(v), sha256=hashlib.sha256(v).hexdigest())
                          for k, v in rebuilt.items()}, reference['file_hashes'])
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
