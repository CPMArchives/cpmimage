# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only TD0 inspection, strict import isolation and missing-data evidence."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import unittest

import catalogue_check
from teledisk_check import td0_crc

HELPER = catalogue_check.HELPER


def fixture(sectors):
    header = b'TD' + bytes([0, 0, 21, 0, 1, 0, 0, 1])
    track = bytes([len(sectors), 0, 0])
    result = header + struct.pack('<H', td0_crc(header)) + track + bytes([td0_crc(track) & 255])
    for sid, flags, payload, corrupt in sectors:
        result += bytes([0, 0, sid, 0, flags, (td0_crc(payload) & 255) ^ corrupt])
        if not flags & 0x30:
            result += struct.pack('<H', len(payload) + 1) + b'\0' + payload
    return result + b'\xff\0\0\0'


class TeleDiskInspectionCheck(unittest.TestCase):
    setUp = catalogue_check.CatalogueCheck.setUp
    tearDown = catalogue_check.CatalogueCheck.tearDown
    request = catalogue_check.CatalogueCheck.request

    def result(self, op, **args):
        reply = self.request(op, **args)
        self.assertTrue(reply['ok'], reply)
        return reply['result']

    def test_recorded_errors_are_visible_without_an_editable_session(self):
        payload = bytes(range(128))
        data = fixture([(1, 2, payload, 0), (1, 0x40, payload, 0),
                        (2, 0x20, b'', 0), (3, 0, payload, 1), (4, 4, payload, 0)])
        source = self.directory / 'Recorded errors.TD0'
        source.write_bytes(data)
        inspected = self.result('inspect', image=str(source))
        info = inspected['td0_inspection']
        self.assertEqual(info['affected'], 5)
        self.assertEqual(inspected['source_sha256'], hashlib.sha256(data).hexdigest())
        self.assertNotIn('session', inspected)
        track = self.result('td0_inspection_track', inspection=info['token'], track=[0, 0])['sectors']
        self.assertIn('CRC error recorded during capture', track[0]['reasons'])
        self.assertEqual(track[0]['archive_checksum'], 'Pass')
        self.assertIn('Repeated sector ID on this track', track[0]['reasons'])
        self.assertIn('Data recorded without a sector ID', track[1]['reasons'])
        self.assertIn('Archive payload checksum mismatch', track[3]['reasons'])
        for index in range(5):
            sector = self.result('td0_inspection_sector', inspection=info['token'], index=index)
            self.assertEqual(bytes.fromhex(sector['bytes']), b'' if index == 2 else payload)
            self.assertTrue(sector['read_only'])
        self.assertEqual(self.request('source_metadata', session=info['token'])['error'], 'stale_session')
        self.assertFalse(self.request('open', image=str(source), format='ibm-3740', container='td0')['ok'])
        self.assertEqual(source.read_bytes(), data)
        self.assertEqual(set(p.name for p in self.directory.iterdir()), {source.name, self.image.name})

    def test_inspection_does_not_replace_an_open_working_image(self):
        opened = self.result('open', image=str(self.image), format='ibm-3740', container='raw')
        source = self.directory / 'CRC.TD0'
        source.write_bytes(fixture([(1, 2, b'X' * 128, 0)]))
        info = self.result('inspect', image=str(source))['td0_inspection']
        self.assertTrue(info['read_only'])
        self.assertTrue(self.result('source_metadata', session=opened['session'], include_raw=True)['raw_slots'])
        self.assertEqual(self.request('td0_inspection_sector', inspection=info['token'], index=-1)['error'], 'unknown_sector')
        self.assertEqual(self.request('td0_inspection_track', inspection='stale', track=[0, 0])['error'], 'stale_inspection')

    def test_clean_archive_retains_the_normal_format_picker(self):
        source = self.directory / 'Clean.TD0'
        source.write_bytes(fixture([(1, 0, b'X' * 128, 0)]))
        result = self.result('inspect', image=str(source), explicit_format='ibm-3740')
        self.assertNotIn('td0_inspection', result)
        self.assertEqual(result['container'], 'td0')

    def test_empty_track_is_reported_without_inventing_sectors(self):
        source = self.directory / 'Empty track.TD0'
        data = fixture([(1, 2, b'X' * 128, 0)])
        track = b'\0\1\0'
        source.write_bytes(data[:-4] + track + bytes([td0_crc(track) & 255]) + data[-4:])
        info = self.result('inspect', image=str(source))['td0_inspection']
        self.assertEqual(info['tracks'][1]['sector_count'], 0)
        self.assertIn('No sectors recorded on this track', info['tracks'][1]['findings'])
        self.assertEqual(self.result('td0_inspection_track', inspection=info['token'], track=[1, 0])['sectors'], [])

    def test_malformed_archive_is_not_accepted_as_recorded_damage(self):
        source = self.directory / 'Truncated.TD0'
        data = fixture([(1, 2, b'X' * 128, 0)])
        for label, content in [('truncated', data[:-7]), ('header checksum', data[:10] + bytes([data[10] ^ 1]) + data[11:])]:
            with self.subTest(label=label):
                source.write_bytes(content)
                self.assertFalse(self.request('inspect', image=str(source))['ok'])
                output = self.directory / 'records'
                p = subprocess.run([str(HELPER), 'teledisk-inspect', str(source), str(output)], capture_output=True)
                self.assertNotEqual(p.returncode, 0)
                self.assertFalse(output.exists())

    def test_supplied_archives(self):
        files = os.environ.get('CPMIMAGE_TD0_INSPECTION_SAMPLES', '').split(os.pathsep)
        if not files[0]:
            self.skipTest('Set CPMIMAGE_TD0_INSPECTION_SAMPLES for external archive checks')
        for name in files:
            with self.subTest(image=Path(name).name):
                source = Path(name)
                before = source.read_bytes()
                result = self.result('inspect', image=str(source))
                info = result['td0_inspection']
                count, affected = 0, 0
                for track in info['tracks']:
                    rows = self.result('td0_inspection_track', inspection=info['token'],
                                       track=[track['cylinder'], track['head']])['sectors']
                    count += len(rows)
                    affected += sum(bool(row['reasons']) for row in rows)
                    self.assertEqual(len(rows), track['sector_count'])
                    for row in rows:
                        sector = self.result('td0_inspection_sector', inspection=info['token'], index=row['index'])
                        self.assertEqual(len(bytes.fromhex(sector['bytes'])), row['payload_bytes'])
                self.assertEqual(count, info['sector_count'])
                self.assertEqual(affected, info['affected'])
                self.assertEqual(source.read_bytes(), before)
                print(f"{source.name}: {len(info['tracks'])} tracks, {count} sectors, {affected} affected; source unchanged")


if __name__ == '__main__':
    unittest.main()
