# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the checked-in comparison without redistributing the source file."""
from collections import Counter
import csv
import json
from pathlib import Path
import sys
import unittest
from catalogue_snapshot import before_test_cleanup

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
import compare_kraemer_catalogue as compare
import reconcile_kraemer_peers as peers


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

    def test_secondary_difference_and_complement_evidence(self):
        sample = ['[ama1]', 'description = AMA1', 'secsize = 1024', '[ama1]', 'bps = 512']
        self.assertNotEqual(peers.secondary(sample,'AMA1'), peers.secondary(sample[:-1]+['bps = 1024'],'AMA1'))
        historical = '''# 22disk-shl1 | Example
# Index 1; source offset 0x0; source ID SHL1
# SEE SUP2 (resolved; metadata inherited)
# Physical: 40 cylinders; 1 sides; 2 sectors/track; 512 bytes/sector; MFM,LOW; ORDER UNSPECIFIED
# DPB: BSH=4
# Boot: boottrk=2; 22Disk physical formatting interleave SKEW=unspecified
# SIDE1: {"head":0, "sectors":[1,2]}
# UNSUPPORTED/UNCERTAIN: complemented bytes require preprocessing
'''
        primary, ref, line = peers.historical(historical, 'SHL1')
        self.assertTrue(primary['complement'])
        self.assertEqual((ref, line), ('SUP2', 1))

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
        data = before_test_cleanup()
        original, marker, _ = data.partition(b'\n# Workbench assembly 2026-12-14.')
        self.assertTrue(marker)
        self.assertEqual(compare.sha256(original).hexdigest(), manifest['originals']['diskdefs-master'])
        with (folder/'peers.csv').open(encoding='utf-8') as stream:
            decisions = {r['ID']: r for r in csv.DictReader(stream)}
        self.assertEqual(set(decisions), {r['22DISK ID'] for r in rows if r['Possible peers']})
        self.assertEqual(len(decisions), 27)
        self.assertEqual(len({r['Peer group'] for r in decisions.values()}), 11)
        aliases = {k:r['Workbench'] for k,r in decisions.items() if r['Decision']=='alias'}
        self.assertEqual((len(aliases),len(set(aliases.values()))), (10,8))
        self.assertEqual(decisions['AMA1']['Decision'], 'separate')
        self.assertIn('bps=512', decisions['AMA1']['Remaining question'])
        # Check the historical Kraemer snapshot, before the SCopy appendix.
        prefix, marker, _ = data.partition(b'\n# Workbench SCopy340 assembly 2026-12-14.')
        self.assertTrue(marker)
        blocks = compare.catalogue.definitions(prefix.decode('utf-8'))
        metadata = json.loads((ROOT/'fixtures/diskdefs-provenance.json').read_text(encoding='utf-8'))['entries']
        self.assertEqual(list(blocks), [row['Workbench'] for row in rows
                                       if row['22DISK ID'] not in aliases or row['Treatment']=='retained'])
        self.assertEqual(len(rows), 615)
        self.assertEqual({row['22DISK ID'] for row in rows[375:]}, set(unmatched))
        for i, row in enumerate(rows):
            name = row['Workbench']
            code = row['22DISK ID']
            peer = decisions.get(code) if i >= 375 else None
            current = peer['Workbench'] if peer else name
            block = blocks[current]
            if peer:
                self.assertEqual(peer['Before SHA-256'], row['Definition SHA-256'])
                self.assertEqual(peer['Kraemer line'], row['Original line'])
                self.assertEqual(peer['Peer group'].split(', '), sorted([code]+row['Possible peers'].split(', ')))
                self.assertEqual(compare.catalogue.digest(block), peer['After SHA-256'])
                if code in aliases:
                    self.assertEqual('22disk-'+peer['Older SEE'].lower(), current)
                    self.assertIn(code, metadata[current]['kraemer_aliases'])
                    self.assertIn(peer['Source description'], block)
                else:
                    self.assertEqual(current, name)
            else:
                self.assertEqual(compare.catalogue.digest(block), row['Definition SHA-256'])
            if i < 375:
                self.assertEqual(row['Treatment'], 'retained')
                self.assertEqual(original.decode().splitlines()[int(row['Original line'])-1], block.splitlines()[0])
                continue
            match = unmatched[code]
            self.assertEqual(name, '22disk-' + code.lower())
            self.assertEqual(row['Original line'], match['Line'])
            source = f"{row['Original file']} line {match['Line']}"
            self.assertIn(f"Source alias {code} | {source}" if code in aliases else f"{source}, ID {code}", block)
            record = metadata[current]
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
        self.assertEqual(baseline - master.keys(), {'ibm-3740-alias'})
        ledger = json.loads((ROOT/'fixtures/diskdefs-kraemer.json').read_text(encoding='utf-8'))
        provenance = json.loads((ROOT/'fixtures/diskdefs-provenance.json').read_text(encoding='utf-8'))
        manifest = json.loads((folder/'assembly.json').read_text(encoding='utf-8'))
        self.assertEqual(ledger['master_sha256'], manifest['originals']['diskdefs-master'])
        self.assertEqual(ledger['source_sha256'], manifest['originals'][ledger['source']])
        decisions = json.loads((ROOT/'fixtures/diskdefs-kraemer-review.json').read_bytes())['entries']
        matches = json.loads((ROOT/'fixtures/diskdefs-kraemer-matches.json').read_bytes())['entries']
        aliases = set()
        for name, group in ledger['entries'].items():
            self.assertEqual(group['definition_sha256'], compare.catalogue.digest(master[name]))
            added = [code for d in (decisions, matches) for code in d.get(name, {}).get('aliases', [])]
            self.assertEqual(sorted(group['aliases'] + added), provenance['entries'][name].get('kraemer_aliases', []))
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

    def test_conflict_decisions_preserve_unrelated_findings(self):
        folder = ROOT/'docs/validation/v2.6-catalogue/kraemer'
        def read(name):
            with (folder/name).open(encoding='utf-8') as stream:
                return list(csv.DictReader(stream))
        def fixture(name):
            return json.loads((ROOT/'fixtures'/name).read_bytes())
        original = {r['Source ID']: r for r in read('comparison.csv') if r['Decision']=='conflict'}
        rows = read('conflicts.csv')
        self.assertCountEqual([r['ID'] for r in rows], list(original))
        self.assertEqual(Counter(r['Decision'] for r in rows), {
            'exact link': 5, 'separate layout': 6, 'retain master projection': 44,
            'identifier collision': 13, 'retain image correction': 1})
        crosswalk = fixture('diskdefs-kraemer.json')
        overlay = fixture('diskdefs-kraemer-review.json')
        metadata = fixture('diskdefs-provenance.json')['entries']
        self.assertEqual(overlay['source_sha256'], crosswalk['source_sha256'])
        self.assertEqual(overlay['comparison_sha256'], compare.sha256((folder/'comparison.csv').read_bytes()).hexdigest())
        entries = overlay['entries']
        for name, group in crosswalk['entries'].items():
            flags = set(group['investigate'])
            self.assertEqual(flags & original.keys(), set(entries.get(name, {}).get('reviewed', [])))
            for code in flags - original.keys():
                self.assertIn('differs for ' + code, ' '.join(metadata[name]['source_notes']))
        links = []
        for name, decision in entries.items():
            self.assertEqual(decision['definition_sha256'], metadata[name]['definition_sha256'])
            for note in decision['notes']:
                self.assertIn(note, metadata[name]['source_notes'])
            for code in decision['aliases']:
                links.append((code, name))
                self.assertIn(code, metadata[name]['kraemer_aliases'])
                self.assertFalse(original[code]['Source checks'])
                for field in ('Same primary parameters', 'Same RAW parameters'):
                    self.assertIn(name, original[code][field].split(', '))
        self.assertCountEqual(links, [('DIC1','22disk-dic1'), ('DIC2','22disk-dic2'),
                                    ('TRS5','22disk-com8'), ('TRSI','22disk-trs9'), ('TRSO','22disk-trsd')])
        self.assertCountEqual(links, [(r['ID'],r['Supported Workbench entries'])
                                     for r in rows if r['Decision']=='exact link'])
        for row in rows:
            self.assertEqual(row['Line'], original[row['ID']]['Line'])
            self.assertEqual(row['Original checks'], original[row['ID']]['Source checks'])
            for name in row['Flagged Workbench entries'].split(', '):
                self.assertIn(row['ID'], entries[name]['reviewed'])

    def test_remaining_matches_and_image_requests(self):
        folder = ROOT/'docs/validation/v2.6-catalogue/kraemer'
        def read(name):
            with (folder/name).open(encoding='utf-8') as stream:
                return list(csv.DictReader(stream))
        original = {r['Source ID']: r for r in read('comparison.csv') if r['Decision'] in ('review','raw_only')}
        rows = read('matches.csv')
        self.assertCountEqual([r['ID'] for r in rows], list(original))
        self.assertEqual(Counter(r['Original queue'] for r in rows), {'review':20, 'raw_only':48})
        metadata = json.loads((ROOT/'fixtures/diskdefs-provenance.json').read_bytes())['entries']
        overlay = json.loads((ROOT/'fixtures/diskdefs-kraemer-matches.json').read_bytes())
        self.assertEqual(overlay['comparison_sha256'], compare.sha256((folder/'comparison.csv').read_bytes()).hexdigest())
        links = {'JET1':'22disk-cal1', 'JET2':'22disk-jet2', 'TRSE':'22disk-haz2'}
        self.assertCountEqual([(k, n) for n,v in overlay['entries'].items() for k in v['aliases']], list(links.items()))
        self.assertCountEqual([(k, n) for n,v in metadata.items() for k in v.get('kraemer_aliases', [])
                               if k in original], list(links.items()))
        for name, decision in overlay['entries'].items():
            self.assertEqual(decision['definition_sha256'], metadata[name]['definition_sha256'])
            for note in decision['notes']:
                self.assertIn(note, metadata[name]['source_notes'][:4])
        for r in rows:
            code = r['ID']
            before = original[code]
            self.assertEqual(r['Original queue'], before['Decision'])
            self.assertEqual(r['Original checks'], before['Source checks'])
            self.assertEqual(r['Line'], before['Line'])
            self.assertTrue(r['Finding'])
            if r['Decision']=='exact link':
                self.assertEqual(links[code], r['Reviewed entry'])
                for key in ('Same RAW parameters','Same primary parameters'):
                    self.assertIn(links[code], before[key].split(', '))
            if r['Original queue']=='raw_only':
                self.assertFalse(r['Reviewed entry'])
            if r['Peer assessment'].startswith('Shared research'):
                self.assertIn(r['Older SEE'],r['Source peers'].split(', '))
                self.assertEqual(r['Older primary differences'], 'Same')
        pairs = read('raw-pairs.csv')
        self.assertCountEqual([(r['ID'],r['Workbench']) for r in pairs],
                              [(k,n) for k,r in original.items() if r['Decision']=='raw_only'
                               for n in r['Same RAW parameters'].split(', ')])
        for pair in pairs:
            self.assertEqual(pair['Definition SHA-256'], metadata[pair['Workbench']]['definition_sha256'])
        requests = read('image-requests.csv')
        self.assertCountEqual([(r['ID'],r['Image request']) for r in rows if r['Image request']],
                              [(k,r['Priority']) for r in requests for k in r['Alternative IDs (one sample)'].split()])
        self.assertEqual(Counter(r['Priority'] for r in requests), {'First':6,'Follow-up':8})
        images = {r['Disk']:r for r in read('match-images.csv')}
        self.assertEqual(len(images),41)
        self.assertIn('OUTOUT, OUTBACK',images['avtr-tc1']['Observation'])
        self.assertIn('ID 11',images['cd110sys']['Observation'])
        self.assertEqual(images['eagliii']['RAW byte offsets'],'13483')
        self.assertEqual(sum(bool(r['RAW byte offsets']) for r in images.values() if r['Probe ID']=='DEC2'),13)

    def test_conflict_image_evidence_is_scoped(self):
        path = ROOT/'docs/validation/v2.6-catalogue/kraemer/conflict-images.csv'
        with path.open(encoding='utf-8') as stream:
            images = {r['Disk']: r for r in csv.DictReader(stream)}
        associations = json.loads((ROOT/'fixtures/diskdefs-associations.json').read_bytes())['associations']
        self.assertEqual(len(images), 25)
        self.assertEqual({disk for disk, row in images.items() if not row['Evidence SHA-256']},
                         {'kii-6085','monte-22'})
        for disk, row in images.items():
            item = next(a for a in associations[row['Workbench']] if a['disk']==disk)
            self.assertEqual(row['Source'], item['collection_path'])
            self.assertEqual(row['TD0 SHA-256'], item['td0_sha256'])
            if item['verification_path']:
                self.assertEqual(row['Evidence SHA-256'], item['verification_sha256'])
            if not row['Evidence SHA-256']:
                self.assertEqual(row['Files'], '')
        self.assertEqual(images['z100cpm']['RAW byte offsets'], '13, 104017')
        self.assertEqual(bytes.fromhex(images['z100cpm']['Probe hex'])[4], 0)
        for disk in ('kii-ssdd','kpii-old'):
            self.assertTrue(images[disk]['RAW byte offsets'])
            self.assertEqual(bytes.fromhex(images[disk]['Probe hex'])[9:11], bytes.fromhex('f000'))
        self.assertEqual(images['monte-22']['Parameter probe'], 'TRSI')


if __name__ == '__main__':
    unittest.main()
