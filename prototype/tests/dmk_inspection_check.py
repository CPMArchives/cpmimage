# SPDX-License-Identifier: GPL-3.0-or-later
"""Byte-level DMK fixtures independent of the filesystem mapper and writer."""
import base64
import hashlib
from pathlib import Path
import sys
import unittest

import catalogue_check
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dmk_inspection import dmk_inventory, inspection_reason


def crc(data, bad=False):
    value = 0xffff
    for byte in data:
        value ^= byte << 8
        for _ in range(8):
            value = ((value << 1) ^ (0x1021 if value & 0x8000 else 0)) & 0xffff
    return (value ^ bad).to_bytes(2, 'big')


def record(ident, payload, *, mfm=True, double=False, mark=0xfb, bad_id=False, bad_data=False):
    sync = b'\xa1'*3 if mfm else b''
    header = b'\xfe' + bytes(ident)
    data = sync + bytes([mark]) + payload
    raw = header + crc(sync + header, bad_id) + bytes(6) + data + crc(data, bad_data)
    return bytes(v for v in raw for _ in range(2)) if double else raw


def track(*records, length=1024):
    data = bytearray(length)
    for index, (pointer, raw) in enumerate(records):
        data[2*index:2*index+2] = pointer.to_bytes(2, 'little')
        start = pointer & 0x3fff
        for i, v in enumerate(raw):
            data[128 + (start - 128 + i) % (length - 128)] = v
    return data


def image(*tracks, flags=16, protected=False):
    heads = 1 if flags & 16 else 2
    header = bytes([255 if protected else 0, len(tracks)//heads])
    return header + len(tracks[0]).to_bytes(2, 'little') + bytes([flags]) + bytes(11) + b''.join(tracks)


class DmkInspectionCheck(unittest.TestCase):
    def test_mixed_interior_track_and_both_heads(self):
        first = track((0x8090, record([0,0,0,0], b'A'*128)))
        mixed = track((160, record([0,1,0x81,0], b'B'*128, mfm=False, double=True)),
                      (0x8200, record([7,0,9,1], bytes(range(256)))))
        last = track((0x8090, record([1,1,0,0], b'Z'*128)))
        tracks, summary = dmk_inventory(image(first, mixed, track(), last, flags=0))
        self.assertEqual(summary['findings'], [])
        self.assertEqual([t['address'] for t in tracks], [[0,0], [0,1], [1,0], [1,1]])
        self.assertEqual(tracks[2]['sectors'], [])
        a, b = tracks[1]['sectors']
        self.assertEqual(a['id'], [0,1,129])
        self.assertEqual(a['payload'], b'B'*128)
        self.assertEqual(b['payload'], bytes(range(256)))
        self.assertEqual(b['id'], [7,0,9])
        self.assertIn('differs', b['findings'][0])
        for row, encoding, step in [(a, 'FM', 2), (b, 'MFM', 1)]:
            self.assertEqual(row['dmk']['encoding'], encoding)
            self.assertEqual(row['dmk']['byte_stride'], step)
            self.assertEqual(row['dmk']['id_crc'], 'Valid')
            self.assertEqual(row['dmk']['data_crc'], 'Valid')
        self.assertEqual(tracks[3]['sectors'][0]['payload'], b'Z'*128)

    def test_fm_representations_and_data_marks(self):
        for flags in (0x10, 0x50, 0x90):
            for mark in range(0xf8, 0xfc):
                raw = record([0,0,1,0], bytes(range(128)), mfm=False, double=flags==16, mark=mark)
                tracks, _ = dmk_inventory(image(track((128, raw)), flags=flags))
                row = tracks[0]['sectors'][0]
                self.assertEqual(row['payload'], bytes(range(128)))
                self.assertEqual(row['dmk']['data_mark'], mark)
                self.assertEqual(row['deleted'], mark == 0xf8)
                self.assertFalse(row['crc_error'])

    def test_fm_disagreement_withholds_bytes(self):
        for pos in (1, 9, 13, 27, 33, -1):
            raw = bytearray(record([0,0,1,0], b'D'*128, mfm=False, double=True))
            raw[pos] ^= 1
            tracks, _ = dmk_inventory(image(track((128, raw))))
            row = tracks[0]['sectors'][0]
            self.assertFalse(row['available'])
            self.assertEqual(row['payload'], b'')
            self.assertIn('disagree', ' '.join(row['findings']))

    def test_pointer_order_duplicates_and_bounds(self):
        a = record([0,0,4,0], b'A'*128, bad_id=True)
        b = record([0,0,4,0], b'B'*128, bad_data=True)
        t = track((0x8200, b), (0x8090, a), (0x8090, b''), (0x8001, b''),
                  (0x8400, b''), (0x8300, b'\x11'))
        tracks, _ = dmk_inventory(image(t))
        rows = tracks[0]['sectors']
        self.assertEqual([r['dmk']['pointer_index'] for r in rows], [3,1,2,0,5,4])
        self.assertEqual([r['payload'] for r in rows], [b'', b'A'*128, b'', b'B'*128, b'', b''])
        self.assertIn('out of order', tracks[0]['findings'][0])
        for i in (1,3):
            self.assertIn('Duplicate sector ID', rows[i]['findings'])
        self.assertEqual(rows[1]['dmk']['id_crc'], 'Mismatch')
        self.assertEqual(rows[1]['dmk']['data_crc'], 'Valid')
        self.assertEqual(rows[3]['dmk']['id_crc'], 'Valid')
        self.assertEqual(rows[3]['dmk']['data_crc'], 'Mismatch')
        for i in (0,2,4,5):
            self.assertTrue(rows[i]['missing_id'])

    def test_wrap_never_reads_table_or_adjacent_track(self):
        raw = record([0,0,3,0], bytes(range(128)))
        for start in (1020, 952):
            data = image(track((0x8000 | start, raw)), track((0x8080, raw)))
            tracks, _ = dmk_inventory(data)
            row = tracks[0]['sectors'][0]
            self.assertTrue(row['dmk']['wraps'])
            self.assertEqual(row['payload'], bytes(range(128)))
            self.assertFalse(row['crc_error'])
            self.assertEqual(row['dmk']['data_offset'], 16 + 128 + (start + 17 - 128) % 896)

    def test_missing_and_incomplete_fields(self):
        raw = record([0,0,3,0], b'Z'*128)
        data = image(track((0x8080, raw)), track())
        for size in (0, 1, 15):
            self.assertEqual(dmk_inventory(data[:size])[0], [])
        for size in (0, 50, 127):
            tracks, summary = dmk_inventory(data[:16+size])
            self.assertTrue(summary['findings'])
            self.assertTrue(all(not t['sectors'] for t in tracks))
        for size, expected in ((3, 0), (7, 0), (16, 0), (17, 0), (20, 3), (145, 128), (146, 128)):
            tracks, _ = dmk_inventory(data[:16+128+size])
            row = tracks[0]['sectors'][0]
            self.assertEqual(row['payload'], b'Z'*expected)
            self.assertEqual(row['available'], expected == 128)
            self.assertEqual(row['dmk']['data_crc'], 'Unavailable')
            self.assertTrue(row['findings'])
        # A following ID bounds the search even if the first data mark is absent.
        tracks, _ = dmk_inventory(image(track((0x8080, raw[:7]), (0x8200, raw))))
        self.assertFalse(tracks[0]['sectors'][0]['available'])
        self.assertEqual(tracks[0]['sectors'][1]['payload'], b'Z'*128)

    def test_unsupported_header_and_size(self):
        t = track((0x8080, record([0,0,1,255], b'X')))
        for data in (image(t, flags=0x30), image(t)[:12]+b'\x78\x56\x34\x12'+t,
                     image(t)[:2]+b'\x80\x00'+image(t)[4:]):
            tracks, summary = dmk_inventory(data)
            self.assertTrue(summary['findings'])
            self.assertFalse(tracks)
        row = dmk_inventory(image(t))[0][0]['sectors'][0]
        self.assertIsNone(row['size'])
        self.assertFalse(row['available'])

    def test_clean_fm_notice_and_protected_mfm_write_refusal(self):
        from container_mapping import MappingError, PhysicalMapping, Track, transfer_dmk
        fm = image(track((128, record([0,0,1,0], b'A'*128, mfm=False, double=True))))
        self.assertIn('FM sectors', inspection_reason(*dmk_inventory(fm)))
        data = image(track((0x8080, record([0,0,1,0], b'B'*128))), protected=True)
        mapping = PhysicalMapping((Track(0, 0, 5, 128, (1,)),))
        self.assertEqual(transfer_dmk(data, mapping), b'B'*128)
        with self.assertRaisesRegex(MappingError, 'write protected'):
            transfer_dmk(data, mapping, b'C'*128)
        self.assertEqual(dmk_inventory(data)[0][0]['sectors'][0]['payload'], b'B'*128)


class DmkBrokerCheck(unittest.TestCase):
    setUp = catalogue_check.CatalogueCheck.setUp
    tearDown = catalogue_check.CatalogueCheck.tearDown
    request = catalogue_check.CatalogueCheck.request

    def test_inspection_fallback_integrity_and_partial_sector(self):
        raw = record([0,0,7,0], b'H'*128, mark=0xf8, bad_data=True)
        data = image(track((0x8090, raw), (0x8200, raw)), protected=True)[:16+512+17+3]
        source = self.directory/'protected.DMK'
        source.write_bytes(data)
        fields = dict(image=str(source), source_sha256=hashlib.sha256(data).hexdigest())
        opened = self.request('inspect', image=str(source))['result']
        self.assertEqual(opened['candidates'], [])
        self.assertTrue(opened['dmk_inspection']['read_only'])
        self.assertIn('header implies', opened['dmk_inspection']['reason'])
        self.assertEqual(self.request('open', image=str(source), container='dmk',
                                      format='ibm-3740')['error'], 'physical_mapping')
        summary = self.request('capture_inspector', **fields)['result']
        self.assertEqual(summary['source']['sector_order'], 'track_offset')
        self.assertTrue(summary['dmk_summary']['write_protected'])
        self.assertEqual(summary['tracks'][0]['map_states'], [2,3])
        self.assertNotIn('mixed_density', summary)
        self.assertNotIn('recorded_numbering', summary)
        fields['track_index'] = 0
        first = self.request('capture_inspector', sector_index=0, **fields)['result']
        self.assertEqual(first['dmk']['data_offset'], 16+144+17)
        self.assertEqual(base64.b64decode(first['data']), b'H'*128)
        self.assertIn('Deleted data mark', first['findings'])
        self.assertIn('Data CRC mismatch', first['findings'])
        second = self.request('capture_inspector', sector_index=1, **fields)['result']
        self.assertTrue(second['read_only'] and second['partial'])
        self.assertEqual(base64.b64decode(second['data']), b'HHH')
        self.assertEqual(source.read_bytes(), data)
        source.write_bytes(data + b'!')
        self.assertEqual(self.request('capture_inspector', **fields)['error'], 'source_changed')


if __name__ == '__main__':
    unittest.main()
