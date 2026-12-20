# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the December 20 decisions without the contributor's private files."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
from reconcile_kraemer_update import ADDED, CHANGED, UPDATE, catalogue

REPORT = ROOT/'docs/validation/v2.7-kraemer'
FIXTURES = ROOT/'fixtures'


class UpdateCheck(unittest.TestCase):
    def test_reading_profiles_use_reviewed_exports_and_exact_revisions(self):
        from build_bundled_catalogue import reading_profiles
        ledger = json.loads((FIXTURES/'diskdefs-reading-profiles.json').read_bytes())
        bundle = json.loads((FIXTURES/'diskdefs-provenance.json').read_bytes())
        self.assertEqual(bundle['reading_profiles'],ledger)
        evidence = json.loads((REPORT/'images.json').read_bytes())
        for name, profile in ledger.items():
            archived = [row for row in evidence if row['definition']==name and 'manifest_sha256' in row]
            self.assertTrue(archived)
            for row in archived:
                self.assertEqual(profile['order'],'outback' if 'outback_sha256' in row else 'alternating')
                self.assertEqual(profile['definition_sha256'],row['definition_sha256'])
            refs = profile['references']
            self.assertEqual({(r['boot_sha256'],r['boot_bytes'],r['files'],r['manifest_sha256'])
                              for r in refs if not r.get('equivalent_orders')},
                             {(r['boot_sha256'],r['boot_bytes'],r['files'],r['manifest_sha256']) for r in archived})
            with self.assertRaises(ValueError):
                reading_profiles(bundle['entries'],{name:dict(profile,definition_sha256='0'*64)})
        sparse, = [r for r in ledger['avatar-tc1']['references'] if r.get('equivalent_orders')]
        archive = REPORT.parent/'v2.4-recognition/short-checksum-qualification.json'
        prior, = [r for r in json.loads(archive.read_bytes()) if r['name']=='avtr-tc1']
        data = {'avatar.sys':[prior['gui_bytes'],prior['gui_sha256']]}
        self.assertEqual(sparse['manifest_sha256'],hashlib.sha256(json.dumps(data,separators=(',',':')).encode()).hexdigest())

    def test_inventory_and_holds(self):
        with (REPORT/'reconciliation.csv').open(encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows),590)
        self.assertEqual(len({r['ID'] for r in rows}),590)
        self.assertEqual(Counter(r['Disposition'] for r in rows),
                         dict(equivalent=214,research=248,conflict=64,raw_only=47,review=17))
        meta = json.loads((FIXTURES/'diskdefs-provenance.json').read_bytes())
        entries = meta['entries']
        blocks = catalogue.definitions((FIXTURES/'diskdefs-master').read_text(encoding='utf-8'))
        self.assertEqual(json.loads((FIXTURES/'diskdefs-kraemer-update.json').read_bytes())['source_sha256'],UPDATE)
        with (REPORT/'delta.csv').open(encoding='utf-8') as f:
            limits = {r['ID']: int(r['Maximum DSM']) for r in csv.DictReader(f)}
        self.assertEqual(limits.keys(),CHANGED | ADDED.keys())
        for r in rows:
            code = r['ID']
            target = r['Master or candidates']
            self.assertTrue(target,code)
            if r['Disposition']=='equivalent':
                aliases = entries[target].get('kraemer_aliases',[])[:]
                for item in meta['layout_aliases'].values():
                    if item['target']==target:
                        aliases.extend(item.get('kraemer_aliases',[]))
                self.assertIn(code,aliases)
            if r['Disposition']=='research':
                self.assertTrue(entries[target]['research_only'])
                self.assertFalse(entries[target]['executable'])
            if code in CHANGED:
                self.assertEqual(r['Delta'],'corrected')
                self.assertEqual(int(r['Prior DSM'])-1,int(r['DSM']))
                self.assertEqual(int(r['DSM']),limits[code])
            if code in ADDED or code=='OLY4':
                self.assertEqual(target,'22disk-'+code.lower())
                self.assertEqual(r['Disposition'],'research')
                self.assertIn('DSM='+r['DSM']+' ',blocks[target])
                self.assertIn('line '+r['Line']+', ID '+code,blocks[target])
                if code.startswith('KRA'):
                    self.assertIn('complement=True',blocks[target])
        self.assertEqual({r['ID'] for r in rows if r['Delta']=='added'},set(ADDED))
        self.assertEqual({r['ID'] for r in rows if r['ID'] in limits and int(r['DSM'])>limits[r['ID']]},
                         {'KRA2A','KRA3','PLY3'})
        self.assertIn('DSM=312 ',blocks['22disk-oly3'])

    def test_write_evidence_is_scoped_to_qualified_copies(self):
        from build_bundled_catalogue import historical_writes
        ledger = json.loads((FIXTURES/'diskdefs-historical-writes.json').read_bytes())
        entries = json.loads((FIXTURES/'diskdefs-provenance.json').read_bytes())['entries']
        records = {r['capture']:r for r in json.loads((REPORT/'images.json').read_bytes())}
        self.assertEqual(sum(len(proof['captures']) for proof in ledger.values()),6)
        for fmt, proof in ledger.items():
            entry = entries[fmt]
            self.assertEqual(entry['historical_writes']['captures'],sorted(proof['captures']))
            with self.assertRaises(ValueError):
                historical_writes(entries,{fmt:dict(proof,definition_sha256='0'*64)})
            for name, result in proof['captures'].items():
                row = records[name]
                self.assertEqual(row['definition'],fmt)
                self.assertEqual(proof['mapping'],'explicit_outback' if 'outback_sha256' in row else 'alternating')
                self.assertEqual(result['raw_sha256'],row.get('outback_sha256',row['raw_sha256']))
                self.assertEqual(result['imd_sha256'],row['imd_sha256'])
                self.assertEqual(result['full_rejection'],name in ('005.IMD','006.IMD'))
                self.assertTrue(result['blocks'])
            modified = catalogue.catalogue_status('changed',entry)
            self.assertNotIn('historical_writes',modified)

    def test_image_scope(self):
        rows = json.loads((REPORT/'images.json').read_bytes())
        self.assertEqual(len(rows),10)
        records = {r['capture']:r for r in rows}
        entries = json.loads((FIXTURES/'diskdefs-provenance.json').read_bytes())['entries']
        for row in rows:
            self.assertEqual(row['definition_sha256'],entries[row['definition']]['definition_sha256'])
        self.assertEqual(records['AVARTAR2.IMD']['matching_files'],dict(outback=19,side_major=4))
        self.assertEqual(records['AVATAR1A.IMD']['matching_files'],dict(outback=1,side_major=0))
        self.assertEqual(len({records[n+'.IMD']['manifest_sha256'] for n in ('001','004','005','009')}),1)
        for name in ('oer-epc-702','oer-epc-780'):
            images = [r for r in rows if r['definition']==name]
            proofs = entries[name]['evidence']
            self.assertEqual({r['raw_sha256'] for r in images},{r['raw_sha256'] for r in proofs})
            for proof in proofs:
                capture, = [r for r in images if r['raw_file']==proof['disk']]
                for field in ('manifest_sha256','imd_sha256','boot_sha256','file_bytes','files','boot_bytes'):
                    self.assertEqual(proof[field],capture[field])
        self.assertTrue(entries['scopy-pc8000-2']['research_only'])


if __name__=='__main__':
    unittest.main()
