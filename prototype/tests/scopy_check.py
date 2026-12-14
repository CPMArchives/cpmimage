# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the SCopy gates without needing the original attachments."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest
from catalogue_snapshot import before_test_cleanup

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
import assemble_scopy_master as assembly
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

    def test_research_appendix_preserves_source_selection_and_holds(self):
        manifest = json.loads((REPORT/'assembly.json').read_bytes())
        self.assertEqual(manifest['inputs_sha256'], scopy.HASHES)
        self.assertEqual(manifest['research_sha256'], assembly.RESEARCH)
        for key in ('comparison', 'assembly'):
            self.assertEqual(sha256((REPORT/(key+'.csv')).read_bytes()).hexdigest(), manifest[key+'_sha256'])
        master = before_test_cleanup()
        prefix, marker, _ = master.partition(assembly.MARKER.encode())
        self.assertTrue(marker)
        self.assertEqual(sha256(prefix).hexdigest(), scopy.HASHES['diskdefs-master'])
        self.assertEqual(sha256(master).hexdigest(), manifest['master_sha256'])
        blocks = scopy.catalogue.definitions(master.decode())
        meta = json.loads((ROOT/'fixtures/diskdefs-provenance.json').read_bytes())['entries']
        runtime = scopy.catalogue.definitions(scopy.catalogue.read_text(ROOT/'fixtures/diskdefs'))
        selected = {r['SCopy']: r for r in read_rows('comparison.csv')
                    if r['decision'] == 'unmatched' and not r['issues']}
        index = read_rows('assembly.csv')
        self.assertEqual(len(index), 56)
        self.assertEqual([r['SCopy'] for r in index], list(selected))
        self.assertEqual([r['Workbench'] for r in index], list(blocks)[605:])
        lines = master.decode().splitlines()
        for row in index:
            code, name = row['SCopy'], row['Workbench']
            source, block, item = selected[code], blocks[name], meta[name]
            self.assertEqual(name, 'scopy-' + code.lower())
            self.assertEqual(lines[int(row['Master line'])-1], 'diskdef ' + name)
            self.assertEqual(row['DISKDEF row'], source['row'])
            self.assertEqual(row['Row SHA-256'], source['row_sha256'])
            self.assertEqual(row['Definition SHA-256'], scopy.catalogue.digest(block))
            self.assertIn(f"DISKDEF row {source['row']}, ID {code}", block)
            self.assertIn(source['row_sha256'], block)
            self.assertEqual(row['Possible peers'], source['peers'])
            if source['peers']:
                self.assertIn('Matching primary parameters to review with ' + source['peers'], block)
            self.assertIn(scopy.catalogue.RESEARCH_HOLD, block)
            self.assertEqual(item['definition'], block)
            self.assertEqual(item['display_name'], source['description'])
            self.assertEqual(item['status'], 'provisional')
            self.assertTrue(item['research_only'])
            self.assertFalse(item['executable'] or item['evidence'] or item['related_image_evidence'])
            self.assertNotIn(name, runtime)
        self.assertIn('SIDE2 head=0 sectors=18,19,20', blocks['scopy-video5'])
        self.assertIn('SIDE2 head=2 sectors=1,2,3', blocks['scopy-siemens6'])
        self.assertIn('skewtab 1,3,5,7,9,0,2,4,6,8', blocks['scopy-exidy'])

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
