# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare SKIP reservations with the archived IMDs, without mounting a disk."""
import hashlib
import os
from pathlib import Path
import unittest

import historical_collection_check as controls
from compare_kraemer_catalogue import physical
from physical_comparison import inventory, mixed_density_prefix


@unittest.skipUnless(os.environ.get('CPMWB_KRAEMER_FILE') and os.environ.get('CPMWB_VERIFIED_DIR'),
                     'external 22DISK definitions and capture collection')
class HistoricalSkipCheck(unittest.TestCase):
    def setUp(self):
        self.verified = Path(os.environ['CPMWB_VERIFIED_DIR'])
        text = controls.collection()
        lines = text.splitlines(keepends=True)
        self.sources = {e['name']: ''.join(lines[e['line']-1:e['end']])
                        for e in controls.index_blocks(text) if e['kind'] == '22DISK' and e['end']}

    def tracks(self, path, digest):
        content = path.read_bytes()
        self.assertEqual(hashlib.sha256(content).hexdigest(), digest)
        return inventory(content, 'imd', path.parent, None)

    def test_cdos_directory_does_not_qualify_damaged_disk(self):
        p = physical(self.sources['CRO5'])
        self.assertTrue(p['skip'])
        self.assertEqual(p['order'], 'SIDES')
        block = 128 << p['BSH']
        track = p['size'] * p['sectors']
        self.assertEqual((p['DSM'] + 1) * block -
                         (p['cylinders'] * p['sides'] - p['OFS']) * track, 2048)
        for folder, digest in [
                ('cdos256', 'f403bb68f49d232f2860b57e2a6321733461b2dbb200944230b732a83f2be550'),
                ('cdos256-cromemco', 'ffe64a66711d73de2096b46a8dca459f917aaffe2c077a533168715e73012261')]:
            with self.subTest(folder=folder):
                path = self.verified.parent / '_UNVERIFIED' / folder / 'cdos256.imd'
                tracks = self.tracks(path, digest)
                self.assertIsNone(mixed_density_prefix(tracks))
                by_address = {tuple(t['address']): t for t in tracks}
                missing = set(p['side1']['sectors']) - {s['id'][2] for s in by_address[46, 0]['sectors']}
                self.assertEqual(missing, {9})
                prefix = bytearray()
                for index in range(p['OFS'] + 1):
                    t = by_address[divmod(index, p['sides'])]
                    self.assertEqual(t['encoding'], 'FM' if index == 0 else 'MFM')
                    self.assertFalse(t['findings'])
                    for sector in sorted(t['sectors'], key=lambda s: s['id']):
                        self.assertFalse(sector['findings'])
                        prefix.extend(sector['payload'])
                    if index == 0:
                        self.assertEqual(len(prefix), 3328)
                    if index + 1 == p['OFS']:
                        self.assertEqual(len(prefix), 11520)
                self.assertEqual(prefix[11552:11564], b'\x00CDOS    COM')
                self.assertEqual(hashlib.sha256(prefix).hexdigest(),
                                 'b17aa29a5c25d4fe48f67c69ad32a7e43209dd76ea236327765dc745f62b7508')

    def test_nec_and_xerox_controls(self):
        nec = self.tracks(self.verified / 'nec-apc-turbodos/tdos-cmd/tdos-cmd.imd',
                          '3a6a0ddc4f3146887a659d14e2a5eae2813c77c67f5c927df9b0a039e7ca6835')
        density = mixed_density_prefix(nec)
        p = physical(self.sources['NECC'])
        size = density['mfm']['track_bytes']
        self.assertEqual(size, p['sectors'] * p['size'])
        self.assertEqual(density['fm']['track_bytes'] + (p['OFS'] - 1) * size, 9984)
        available = (density['body_tracks'] + 1 - p['OFS']) * size
        self.assertEqual((p['DSM'] + 1) * (128 << p['BSH']) - available, 2048)
        xerox = self.tracks(self.verified / 'xerox820ii-ssdd/5sys-ii/5sys-ii.imd',
                            '61ecda45c47c355f027720cae5efe878f692b10df23b685b9d6740143637a951')
        observed = mixed_density_prefix(xerox)['mfm']['sectors_per_track']
        self.assertEqual((observed, physical(self.sources['XER8'])['sectors']), (17, 18))
