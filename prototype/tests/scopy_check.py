# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the SCopy gates without needing the original attachments."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
import reconcile_scopy as scopy

REPORT = ROOT/'docs/validation/v2.6-catalogue/scopy'


def read_rows(filename):
    with (REPORT/filename).open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


class SCopyCheck(unittest.TestCase):
    def test_source_defaults_and_reservation_units(self):
        row = [''] * 34
        row[7:28] = ['MFM', 'LOW', '', '40', '2', '0', '9', '512', '', '240:', '242:', '',
                     'CYLINDERS', '4', '15', '1', '174', '63', '080H', '00H', '2T']
        p = scopy.decode(row)
        self.assertEqual(p['reserved'], 18)
        self.assertEqual(p['side1'], dict(head=240, sectors=list(range(1, 10))))
        self.assertEqual(p['side2']['head'], 242)
        self.assertEqual(scopy.project(p, '')[1], ['Review traversal CYLINDERS'])
        row[16:20] = ['', '', '', 'SIDES']
        row[27] = '18'
        p = scopy.decode(row)
        self.assertEqual([p[k]['head'] for k in ('side1', 'side2')], [0, 1])
        self.assertEqual(p['reserved'], 18)
        self.assertEqual(scopy.project(p, '')[1], [])
        self.assertEqual(scopy.primary(dict(p, interleave='unspecified')), p)
        self.assertNotEqual(scopy.primary(dict(p, interleave='2')), p)
        row[17] = '0,1,2,3,4,5,6,7,8'
        self.assertEqual(scopy.project(scopy.decode(row), ''), scopy.project(p, ''))
        self.assertNotEqual(scopy.decode(row), p)
        for ids in ('1,2,3,4,5,6,7,8,2', '1,3,2,4,5,6,7,8,9'):
            row[17] = ids
            self.assertFalse(scopy.project(scopy.decode(row), '')[0])

    def test_links_are_exhaustive_revision_bound_and_conservative(self):
        data = read_rows('comparison.csv')
        self.assertEqual([int(r['row']) for r in data], list(range(6, 319)))
        rows = {r['SCopy']: r for r in data}
        self.assertEqual(len(rows), 313)
        self.assertEqual(Counter(r['decision'] for r in data),
                         dict(merged=26, conflict=72, review=22, raw_only=57, unmatched=136))
        self.assertEqual({r['SCopy'] for r in read_rows('investigate.csv')},
                         {k for k, r in rows.items() if r['decision'] in ('conflict', 'review')})
        ledger = json.loads((ROOT/'fixtures/diskdefs-scopy.json').read_text(encoding='utf-8'))
        self.assertEqual(ledger['inputs_sha256'], scopy.HASHES)
        self.assertEqual(ledger['comparison_sha256'], sha256((REPORT/'comparison.csv').read_bytes()).hexdigest())
        meta = json.loads((ROOT/'fixtures/diskdefs-provenance.json').read_text(encoding='utf-8'))['entries']
        actual = set()
        for name, info in ledger['entries'].items():
            self.assertEqual(info['definition_sha256'], meta[name]['definition_sha256'])
            for field in ('aliases', 'investigate'):
                for item in info[field]:
                    code = item['id']
                    r = rows[code]
                    self.assertEqual(str(item['row']), r['row'])
                    if field == 'aliases':
                        self.assertIn(name, r['primary'].split(', '))
                        self.assertIn(name, r['raw'].split(', '))
                        self.assertNotIn(name, r['media_review'].split(', '))
                        self.assertFalse(r['issues'] or r['conflicts'])
                        actual.add((code, name))
                    else:
                        self.assertIn(name, r['conflicts'].split(', '))
        self.assertEqual(actual, {(k, r['linked']) for k, r in rows.items() if r['decision'] == 'merged'})
        self.assertEqual(actual, {(k, n) for n, v in meta.items() for k in v.get('scopy_aliases', [])})
        self.assertEqual(len({name for _, name in actual}), 20)
        self.assertEqual(rows['IBM3740']['linked'], 'ibm-3740')
        self.assertEqual(rows['XEROX']['conflicts'], '22disk-xer7')
        self.assertIn('22disk-ins1', rows['NEC8000']['primary'])
        self.assertFalse(rows['NEC8000']['linked'])  # Named NEC6 disagrees
        self.assertIn('repeated ID', rows['EXIDY2']['issues'])
        self.assertIn('nkcmini', rows['MC-FLO2']['partial'])
        self.assertNotIn('nkcmini', rows['MC-FLO2']['raw'])


if __name__ == '__main__':
    unittest.main()
