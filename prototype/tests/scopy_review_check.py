# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the review without private source files or a native helper."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest
from catalogue_snapshot import before_test_cleanup

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
import review_scopy_exceptions as review


def rows(name):
    path = ROOT/'docs/validation/v2.6-catalogue/scopy'/name
    with path.open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


class ReviewCheck(unittest.TestCase):
    def test_scope_and_requests(self):
        expected = {r['SCopy']: r for r in rows('comparison.csv') if r['decision'] == 'unmatched' and r['issues']}
        report = rows('review.csv')
        queue = rows('image-requests.csv')
        self.assertEqual(len(expected), 80)
        for records in (report, queue):
            self.assertCountEqual([r['SCopy'] for r in records], list(expected))
        for r in report:
            old = expected[r['SCopy']]
            self.assertEqual((r['Row'], r['Row SHA-256'], r['Original findings']),
                             (old['row'], old['row_sha256'], old['issues']))
        shortlist = [{k: v for k, v in r.items() if k != 'Priority'} for r in queue if r['Priority'] == 'first']
        self.assertEqual(shortlist, rows('larry-shortlist.csv'))
        self.assertEqual(len(shortlist), 8)
        self.assertTrue(all(r['Evidence sought'] for r in queue))
        self.assertEqual(Counter(r['Structural test'] for r in report),
                         {'mapping and CP/M 2.2 arithmetic': 28, 'mapping only': 44, 'paired ID coverage only': 8})
        self.assertEqual(Counter(r['Allocation'] for r in report),
                         {'fits': 36, 'one block short': 28, 'possible byte pointer limit': 9,
                          'other unused blocks': 4, 'over capacity': 2, 'extent conflict': 1})

    def test_capacity_and_mask(self):
        # TRS-M3 leaves a partial block. A partial block cannot hold a whole allocation.
        p = dict(cylinders=40, sides=1, sectors=18, reserved=54, size=256,
                 BSH=3, DSM=166, EXM=0, DRM=63, AL0=192, AL1=0)
        self.assertEqual(review.allocation(p), ('over capacity', 166, 512, 2, 2))
        self.assertEqual(review.allocation(dict(p, DSM=165, AL0=224)), ('fits', 166, 512, 2, 3))
        for mask in (128, 160):
            with self.assertRaises(ValueError):
                review.allocation(dict(p, AL0=mask))
        p.update(sides=2, sectors=16, reserved=32, DSM=256)
        self.assertEqual(review.allocation(p)[0], 'extent conflict')
        self.assertEqual(review.allocation(dict(p, DSM=255))[0], 'possible byte pointer limit')

    def test_duplicate_audit_matches_surviving_groups(self):
        master = review.catalogue.definitions((ROOT/'fixtures/diskdefs-master').read_text(encoding='utf-8'))
        groups = defaultdict(list)
        for r in rows('raw-groups.csv'):
            if r['Workbench'] in master:
                groups[r['RAW SHA-256']].append(r['Workbench'])
        excluded = set(groups.pop(''))
        self.assertEqual((len(master), len(groups), len(excluded)), (660, 500, 38))
        expected = {n: ('RAW', key) for key, names in groups.items() if len(names) > 1 for n in names}
        self.assertEqual(len(expected), 199)
        # Compare all directive tokens for cases outside the normalized census.
        from sync_diskdefs_master import fields
        exact = defaultdict(list)
        for name, block in master.items():
            exact[tuple(sorted(tuple(row) for row in fields(block)))].append(name)
        for directives, names in exact.items():
            if len(names) > 1 and excluded.intersection(names):
                key = sha256(json.dumps(directives).encode()).hexdigest()
                for name in names:
                    expected[name] = ('directives', key)
        self.assertEqual(len(expected), 203)
        audit = rows('../duplicate-audit.csv')
        self.assertCountEqual([r['Identifier'] for r in audit], list(expected))
        for r in audit:
            name = r['Identifier']
            self.assertEqual((r['Comparison'], r['Group SHA-256']), expected[name])
            self.assertEqual(r['Definition SHA-256'], review.catalogue.digest(master[name]))
            self.assertTrue(r['Source'] and r['Source reference'])

    def test_master_groups(self):
        data = rows('raw-groups.csv')
        master = before_test_cleanup()
        self.assertEqual(sha256(master).hexdigest(), review.MASTER)
        meta = json.loads((ROOT/'fixtures/diskdefs-provenance.json').read_bytes())['entries']
        self.assertCountEqual([r['Workbench'] for r in data], list(review.catalogue.definitions(master.decode())))
        self.assertEqual({r['Workbench'] for r in data} - meta.keys(), {'ibm-3740-alias'})
        groups = Counter(r['RAW SHA-256'] for r in data if r['RAW SHA-256'])
        self.assertEqual((len(groups), sum(groups.values()), sum(n>1 for n in groups.values())), (500, 623, 77))
        for r in data:
            key = r['RAW SHA-256']
            self.assertEqual(bool(key), not bool(r['Excluded reason']))
            self.assertEqual(r['Group size'], str(groups[key]) if key else '')
            if r['Workbench'] == 'ibm-3740-alias':
                self.assertEqual((r['Executable'], r['Status']), ('True', 'no_recorded_verification'))
                continue
            entry = meta[r['Workbench']]
            self.assertEqual((r['Executable'], r['Status']), (str(entry['executable']), entry['status']))
        active = [r['RAW SHA-256'] for r in data if r['Executable']=='True' and r['RAW SHA-256']]
        self.assertEqual((len(active), len(set(active))), (368, 292))
        ids = {r['Workbench']: r['RAW SHA-256'] for r in data}
        self.assertTrue(ids['ibm-3740'])
        self.assertEqual(ids['ibm-3740'], ids['zen9'])
        self.assertEqual(ids['zen9'], ids['ibm-3740-alias'])


if __name__ == '__main__':
    unittest.main()
