# SPDX-License-Identifier: GPL-3.0-or-later
"""Directory trials preserve source bytes, private edits and the active format."""
import sys
import hashlib
import unittest
from pathlib import Path
import broker_check
ROOT = broker_check.ROOT
sys.path.insert(0, str(ROOT/'prototype'))
from format_preview import compatibility, directory_preview, recorded_geometry


class FormatPreviewCheck(unittest.TestCase):
    setUp = broker_check.BrokerCheck.setUp
    tearDown = broker_check.BrokerCheck.tearDown
    request = broker_check.BrokerCheck.request
    opened = broker_check.BrokerCheck.opened

    def test_unopened_preview_does_not_create_or_replace_session(self):
        result = self.request('directory_preview', image=str(self.image), container='raw', format='ibm-3740')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['result']['file_count'], 3)
        self.assertTrue(result['result']['directory_only'])
        self.assertFalse(result['result']['contents_verified'])
        self.assertEqual(self.image.read_bytes(), self.before)
        self.opened()

    def test_preview_uses_private_edits_and_preserves_session(self):
        token = self.opened()
        renamed = self.request('edit', session=token, confirmed=True, action='rename',
                               name='00BINARY.BIN', target='00CHANGED.BIN')
        self.assertTrue(renamed['ok'], renamed)
        result = self.request('directory_preview', session=token, format='ibm-3740')
        self.assertTrue(result['ok'], result)
        self.assertIn('00CHANGED.BIN', [row['name'] for row in result['result']['entries']])
        wrong = self.request('directory_preview', session=token, format='not-a-format')
        self.assertFalse(wrong['ok'])
        exported = self.request('export', session=token, name='00CHANGED.BIN',
                                destination=str(self.directory/'export.bin'))
        self.assertTrue(exported['ok'], exported)
        self.assertEqual(self.image.read_bytes(), self.before)
        self.assertTrue(self.request('discard', session=token)['ok'])

    def test_choices_report_constraints_without_directory_filtering(self):
        result = self.request('interpretation_choices', image=str(self.image), container='raw')
        self.assertTrue(result['ok'], result)
        rows = {r['id']: r for r in result['result']['formats']}
        self.assertTrue(rows['ibm-3740']['compatibility']['plausible'])
        self.assertFalse(rows['4mb-hd']['compatibility']['plausible'])
        self.assertIn('requires', rows['4mb-hd']['compatibility']['reason'])
        self.assertNotIn('entries', rows['ibm-3740'])
        self.assertEqual(self.image.read_bytes(), self.before)

    def test_recorded_sides_exclude_whole_image_capacity_contradictions(self):
        # Two recorded physical heads; no filename/format-name special cases.
        data=b'IMD geometry fixture\x1a'
        for head in (0,1):data+=bytes([3,0,head,1,0,1,2,0xe5])
        evidence=recorded_geometry(data,'imd',self.directory,None)
        self.assertEqual(evidence['heads'],[0,1]);self.assertEqual(evidence['recorded_bytes'],256)
        geometry=dict(sector_size=128,tracks=1,sectors_per_track=1,offset=0)
        self.assertFalse(compatibility(len(data),'imd',geometry,evidence)['plausible'])
        geometry['offset']=128
        self.assertTrue(compatibility(len(data),'imd',geometry,evidence)['plausible'])
        geometry['offset']=127
        self.assertFalse(compatibility(len(data),'imd',geometry,evidence)['plausible'])
        geometry['offset']=0
        geometry['tracks']=2
        self.assertTrue(compatibility(len(data),'imd',geometry,evidence)['plausible'])
        # RAW length never establishes a physical head count.
        self.assertEqual(recorded_geometry(bytes(256),'raw',self.directory,None),{})

    def test_original_bytes_need_no_filesystem_and_detect_source_changes(self):
        before=hashlib.sha256(self.before).hexdigest()
        reply=self.request('source_bytes',image=str(self.image),source_sha256=before,offset=4096)
        self.assertTrue(reply['ok'],reply)
        self.assertEqual(bytes.fromhex(reply['result']['bytes']),self.before[4096:8192])
        self.image.write_bytes(self.before+b'X')
        changed=self.request('source_bytes',image=str(self.image),source_sha256=before)
        self.assertEqual(changed['error'],'source_changed')

    def test_changed_source_during_listing_is_rejected(self):
        directory = self.directory/'changing'; directory.mkdir()
        (directory/'diskdefs').write_text('fixture')
        image = self.image
        class ChangesSource:
            def listing(self, path, fmt, container, cwd, stats):
                image.write_bytes(image.read_bytes() + b'X')
                return {}
        class Failure(Exception):
            pass
        geometry = dict(sector_size=128, tracks=77, sectors_per_track=26, offset=0)
        with self.assertRaises(Failure) as caught:
            directory_preview(image, 'raw', 'ibm-3740', geometry, directory, ChangesSource(), Failure)
        self.assertEqual(caught.exception.args[0], 'source_changed')

    def test_native_listing_path_without_adapter_snapshot_or_export(self):
        directory = self.directory/'listing'; directory.mkdir()
        (directory/'diskdefs').write_text('fixture')
        calls = []
        image = self.image
        class NativeOnly:
            def listing(self, path, fmt, container, cwd, stats):
                calls.append((path, fmt, container, cwd))
                return {'00TEST.TXT': dict(name='00TEST.TXT', size=128, attr=0)}
        class Failure(Exception):
            pass
        geometry = dict(sector_size=128, tracks=77, sectors_per_track=26, offset=0)
        result = directory_preview(image, 'raw', 'ibm-3740', geometry, directory, NativeOnly(), Failure)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], image)
        self.assertEqual(result['file_count'], 1)
        self.assertFalse(compatibility(128, 'raw', geometry)['plausible'])
        self.assertEqual(self.image.read_bytes(), self.before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
