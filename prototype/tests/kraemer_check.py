# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the checked-in comparison without redistributing the source file."""
import csv
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
import compare_kraemer_catalogue as compare


class KraemerCheck(unittest.TestCase):
    def test_primary_punctuation_continuations_and_directives(self):
        sample = """BEGIN T1 Example
DENSITY MFM, LOW
CYLINDERS 40 SIDES 2 SECTORS 4,512 SKEW 2
SIDE1 240 1,3,
 2,4
SIDE2 242 1,3,2,4
ORDER CYLINDERS
BSH 4 BLM 15 EXM 1 DSM 78 DRM 63 AL0 080H AL1 0 OFS 1
END"""
        primary = compare.physical(sample)
        self.assertEqual(primary, compare.physical(sample.replace('MFM,', 'MFM').replace('4,512', '4 512')))
        self.assertEqual(primary['side1'], {'head': 240, 'sectors': [1,3,2,4]})
        self.assertEqual(primary['AL0'], 128)
        self.assertEqual(primary['order'], 'CYLINDERS')
        self.assertEqual(compare.slots(4, 2), [0,2,1,3])
        self.assertEqual(compare.slots(4, 0), compare.slots(4, 1))
        self.assertNotEqual(compare.canonical(primary), compare.canonical(dict(primary, order='SIDES')))

    def test_frozen_assembly_and_research_holds(self):
        folder = ROOT/'docs/validation/v2.6-catalogue/kraemer'
        manifest = json.loads((folder/'assembly.json').read_text(encoding='utf-8'))
        for name in ('comparison', 'assembly'):
            self.assertEqual(compare.sha256((folder/(name+'.csv')).read_bytes()).hexdigest(),
                             manifest[name+'_sha256'])
        with (folder/'comparison.csv').open(encoding='utf-8') as stream:
            unmatched = {row['Source ID']: row for row in csv.DictReader(stream) if row['Decision']=='unmatched'}
        with (folder/'assembly.csv').open(encoding='utf-8') as stream:
            rows = list(csv.DictReader(stream))
        data = (ROOT/'fixtures/diskdefs-master').read_bytes()
        original, marker, _ = data.partition(b'\n# Workbench assembly 2026-12-14.')
        self.assertTrue(marker)
        self.assertEqual(compare.sha256(original).hexdigest(), manifest['originals']['diskdefs-master'])
        self.assertEqual(compare.sha256(data).hexdigest(), manifest['master_sha256'])
        blocks = compare.catalogue.definitions(data.decode('utf-8'))
        metadata = json.loads((ROOT/'fixtures/diskdefs-provenance.json').read_text(encoding='utf-8'))['entries']
        self.assertEqual(list(blocks), [row['Workbench'] for row in rows])
        self.assertEqual(len(rows), 615)
        self.assertEqual({row['22DISK ID'] for row in rows[375:]}, set(unmatched))
        for i, row in enumerate(rows):
            name = row['Workbench']
            block = blocks[name]
            self.assertEqual(compare.catalogue.digest(block), row['Definition SHA-256'])
            if i < 375:
                self.assertEqual(row['Treatment'], 'retained')
                self.assertEqual(original.decode().splitlines()[int(row['Original line'])-1], block.splitlines()[0])
                continue
            code = row['22DISK ID']
            match = unmatched[code]
            self.assertEqual(name, '22disk-' + code.lower())
            self.assertEqual(row['Original line'], match['Line'])
            self.assertIn(f"{row['Original file']} line {match['Line']}, ID {code}", block)
            record = metadata[name]
            self.assertTrue(record['research_only'])
            self.assertEqual(record['status'], 'provisional')
            self.assertFalse(record['evidence'] or record['executable'])
            self.assertEqual(record['definition'], block)
            for value in (match['Source checks'], match['Secondary cylinder warnings'], row['Import diagnostics']):
                for issue in filter(None, value.split(' | ')):
                    self.assertIn(issue, block)
                    self.assertIn(issue, ' '.join(record['capability_findings']))
        self.assertNotIn('22disk-h8d', blocks)
        self.assertIn('163 blocks, RAW gives 175', blocks['22disk-xer7'])

    def test_all_records_accounted_for_and_only_exact_aliases_admitted(self):
        folder = ROOT/'docs/validation/v2.6-catalogue/kraemer'
        def read(name):
            with (folder/name).open(encoding='utf-8') as stream:
                return list(csv.DictReader(stream))
        rows = read('comparison.csv')
        index = {row['Source ID']:row for row in rows}
        self.assertEqual(len(index), len(rows))
        self.assertEqual(len(index), 582)
        master = compare.catalogue.definitions((ROOT/'fixtures/diskdefs-master').read_text(encoding='utf-8'))
        baseline = {row['Workbench'] for row in read('master.csv')}
        self.assertEqual(len(baseline), 375)
        self.assertTrue(baseline <= master.keys())
        ledger = json.loads((ROOT/'fixtures/diskdefs-kraemer.json').read_text(encoding='utf-8'))
        provenance = json.loads((ROOT/'fixtures/diskdefs-provenance.json').read_text(encoding='utf-8'))
        manifest = json.loads((folder/'assembly.json').read_text(encoding='utf-8'))
        self.assertEqual(ledger['master_sha256'], manifest['originals']['diskdefs-master'])
        self.assertEqual(ledger['source_sha256'], manifest['originals'][ledger['source']])
        aliases = set()
        for name, group in ledger['entries'].items():
            self.assertEqual(group['definition_sha256'], compare.catalogue.digest(master[name]))
            self.assertEqual(group['aliases'], provenance['entries'][name].get('kraemer_aliases', []))
            self.assertFalse(set(group['aliases']) & set(group['investigate']))
            for code in group['aliases']:
                row = index[code]
                self.assertEqual(row['Source checks'], '')
                for column in ('Same primary parameters', 'Same RAW parameters', 'Merged into'):
                    self.assertIn(name, row[column].split(', '))
                aliases.add(code)
        self.assertEqual(aliases, {k for k, v in index.items() if v['Decision']=='merged'})
        self.assertEqual(index['A1']['Merged into'], 'ibm-3740')
        self.assertIn('extent_factor', index['ADV1']['Master → Kraemer'])
        self.assertNotIn('XER7', aliases)
        review = {row['Source ID'] for row in read('investigate.csv')}
        self.assertTrue(all(k in review for k,v in index.items() if v['Master → Kraemer']))


if __name__ == '__main__':
    unittest.main()
