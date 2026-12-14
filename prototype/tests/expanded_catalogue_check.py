# SPDX-License-Identifier: GPL-3.0-or-later
"""Expanded catalogue evidence and native-engine integration checks."""
import hashlib, json, os, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'prototype'))
sys.path.insert(0,str(ROOT/'tools'))
import catalogue
from build_bundled_catalogue import build
import catalogue_check

SHARED = {'zen9': 'ibm-3740', '22disk-trsc': 'morsddd',
          '22disk-cas2': '22disk-fuj2', '22disk-zeng': '22disk-osbb'}


class EvidenceCheck(unittest.TestCase):
    def test_archived_revisions_and_sync(self):
        from catalogue_snapshot import before_layout_aliases
        from layout_aliases import reviewed
        from sync_diskdefs_master import merge
        self.assertEqual(hashlib.sha256(before_layout_aliases()).hexdigest(),
                         '41fbfc43c321151109109f26d1a58544a8c0e0466935189cffefb634f056b337')
        master = (ROOT/'fixtures/diskdefs-master').read_text(encoding='utf-8')
        blocks = catalogue.definitions(master)
        aliases = reviewed(master, blocks)
        self.assertEqual({k:v['target'] for k,v in aliases.items()}, SHARED)
        self.assertEqual(len(blocks), 656)
        self.assertFalse(blocks.keys() & SHARED.keys())
        runtime = catalogue.read_text(ROOT/'fixtures/diskdefs')
        self.assertEqual(len(catalogue.definitions(runtime)), 365)
        associations = json.loads((ROOT/'fixtures/diskdefs-associations.json').read_bytes())['associations']
        self.assertEqual(merge(master, runtime, associations, '2026-12-14'), (master, [], []))
        with self.assertRaises(ValueError):
            reviewed(master, dict(blocks, morsddd=blocks['morsddd']+'# changed'))
        with self.assertRaises(ValueError):
            reviewed(master.replace('#|diskdef zen9', '#|diskdef zen9x'), blocks)

    def test_every_master_entry_accounted_for_and_overrides_invalidate_status(self):
        master=catalogue.definitions((ROOT/'fixtures/diskdefs-master').read_text(encoding='utf-8'))
        runtime=catalogue.definitions(catalogue.read_text(ROOT/'fixtures/diskdefs'))
        metadata=json.loads((ROOT/'fixtures/diskdefs-provenance.json').read_text(encoding='utf-8'))
        self.assertEqual(set(master),set(metadata['entries']))
        self.assertEqual(set(runtime),{k for k,v in metadata['entries'].items() if v['executable']})
        for name,record in metadata['entries'].items():
            self.assertEqual(record['definition_sha256'],catalogue.digest(master[name]))
            self.assertEqual(catalogue.catalogue_status(master[name]+'# changed\n',record)['status'],'no_recorded_verification')
            if record['status']=='image_verified':
                self.assertTrue(record['evidence']);self.assertTrue(record['executable'])
            if not record['executable']:
                self.assertTrue(record['capability_findings']);self.assertEqual(record['definition'],master[name])

    def test_generator_is_reproducible_and_native_accepts_every_runtime_definition(self):
        runtime,metadata=build((ROOT/'fixtures/diskdefs-master').read_text(encoding='utf-8'),
            json.loads((ROOT/'fixtures/diskdefs-associations.json').read_text(encoding='utf-8'))['associations'],
            Path(os.environ['CPMIMAGE_HELPER']))
        self.assertEqual(runtime.encode('utf-8'), (ROOT/'fixtures/diskdefs').read_bytes())
        self.assertEqual(metadata['master_sha256'], hashlib.sha256((ROOT/'fixtures/diskdefs-master').read_bytes()).hexdigest())
        self.assertEqual(metadata,json.loads((ROOT/'fixtures/diskdefs-provenance.json').read_text(encoding='utf-8')))

class ProtocolCheck(catalogue_check.CatalogueCheck):
    def test_layout_aliases_are_explicit_and_revision_bound(self):
        from catalogue_snapshot import before_layout_aliases
        old = catalogue.definitions(before_layout_aliases().decode())
        rows = {r['id']:r for r in self.request('catalogue')['result']['formats']}
        console = catalogue.definitions(self.request('console_context')['result']['definitions'])
        for name, target in SHARED.items():
            self.assertNotIn(name, rows)
            self.assertEqual(console[name], old[name])
            status = 'no_recorded_verification' if name == 'zen9' else 'provisional'
            alias, = rows[target]['catalogue_status']['layout_aliases']
            self.assertEqual((alias['id'], alias['definition_sha256'], alias['status']),
                             (name, catalogue.digest(old[name]), status))
            imported = self.request('definition_import', catalogue_identifier=name)['result']
            self.assertEqual(imported['record']['identifier'], name)
            self.assertEqual(imported['catalogue_status']['layout_target'], target)
            self.assertEqual(imported['catalogue_status']['status'], status)
            self.assertFalse(imported['catalogue_status']['evidence'])
            self.assertTrue(self.request('inspect', image=str(self.image), explicit_format=name)['ok'])
        self.assertIn('CASIO (row 32)', ' '.join(rows['22disk-fuj2']['catalogue_status']['source_notes']))
        self.assertFalse(self.request('inspect', image=str(self.image), explicit_format='22disk-A1')['ok'])
        args = dict(image=str(self.image), format='zen9', container='raw')
        stale = self.request('open', **args, definition_sha256=rows['ibm-3740']['definition_sha256'])
        self.assertEqual(stale['error'], 'definition_changed')
        revision = catalogue.digest(old['zen9'])
        opened = self.request('open', **args, definition_sha256=revision)
        self.assertTrue(opened['ok'], opened)
        self.assertEqual(opened['result']['definition_sha256'], revision)
        self.image.with_suffix('.FDF').write_bytes(old['zen9'].encode())
        sidecar = self.request('inspect', image=str(self.image))['result']['sidecar']
        self.assertEqual(sidecar, dict(id='zen9', definition_sha256=revision))
        self.assertTrue(self.request('open', **args, sidecar=True, definition_sha256=revision)['ok'])
        external = self.directory/'external'
        external.write_bytes(old['ibm-3740'].encode())
        row, = self.request('catalogue', path=str(external))['result']['formats']
        self.assertNotIn('layout_aliases', row['catalogue_status'])
        self.assertEqual(self.request('open', **args)['error'], 'unknown_format')
        external.write_bytes(old['zen9'].replace('Zenith', 'External').encode())
        row, = self.request('catalogue', path=str(external))['result']['formats']
        self.assertNotIn('layout_target', row['catalogue_status'])
        self.assertEqual(self.request('open', **args)['result']['definition_sha256'], row['definition_sha256'])

    # Reuse setup/protocol without rerunning the unrelated parent suite.
    def test_catalogue_status_research_and_external_override(self):
        response=self.request('catalogue');self.assertTrue(response['ok'],response)
        rows={row['id']:row for row in response['result']['formats']}
        self.assertEqual(len(rows),657) # master + boot-derived Amstrad
        held=[row for row in rows.values() if row.get('research_only')]
        self.assertEqual(len(held), 286)
        scopy = [row for row in held if row['id'].startswith('scopy-')]
        self.assertEqual(len(scopy), 56)
        self.assertEqual(rows['scopy-video5']['display_name'], 'Video Genie III Format 5')
        self.assertTrue(all('SCopy340' in row['catalogue_status']['origin'] for row in scopy))
        self.assertEqual(self.request('open', image=str(self.image), format='scopy-adtec',
                                      container='raw')['error'], 'unknown_format')
        self.assertIn('VT180', rows['vt180']['catalogue_status']['scopy_aliases'])
        xerox = rows['22disk-xer7']['catalogue_status']
        self.assertNotIn('scopy_aliases', xerox)
        self.assertIn('XEROX (row 314)', ' '.join(xerox['source_notes']))
        aliases={alias: row['id'] for row in held for alias in row['catalogue_status'].get('kraemer_aliases', [])}
        self.assertEqual(len(aliases), 10)
        self.assertEqual(aliases['SEE2'], '22disk-ibm2')
        self.assertIn('TRSI', rows['22disk-trs9']['catalogue_status']['kraemer_aliases'])
        self.assertNotIn('TRSI', rows['trsi']['catalogue_status'].get('kraemer_aliases', []))
        for name, detail in [('zen8','EXM 0'), ('kpii','F000 reserves 4 blocks'), ('trsi','Matches 22disk-trs9')]:
            self.assertIn(detail, ' '.join(rows[name]['catalogue_status']['source_notes'][:4]))
        self.assertFalse(any('22disk-'+code.lower() in rows for code in aliases))
        self.assertIn('22disk-ama1', rows)
        self.assertIn('bps=512', ' '.join(rows['22disk-ama1']['catalogue_status']['capability_findings']))
        self.assertTrue(all(not row['executable'] and 'geometry' not in row for row in held))
        imported=self.request('definition_import',catalogue_identifier='22disk-hea4')['result']
        self.assertIn('Unknown directive secbase.', [d['message'] for d in imported['diagnostics']])
        self.assertEqual(imported['catalogue_status']['status'], 'provisional')
        self.assertIn('Larry Kraemer', imported['catalogue_status']['source_notes'][0])
        self.assertEqual(self.request('catalogue',path=str(ROOT/'fixtures/diskdefs-master'))['error'],'invalid_catalogue')
        self.assertFalse(rows['trsf']['executable'])
        self.assertTrue(rows['trsf']['catalogue_status']['capability_findings'])
        imported=self.request('definition_import',catalogue_identifier='trsf')
        self.assertTrue(imported['ok'],imported);self.assertTrue(imported['result']['diagnostics'])
        # Existing saved definitions survive new bundled identifiers without
        # inheriting their status or changing bytes in the stored record.
        imported=self.request('definition_import',catalogue_identifier='ibm-3740')['result']['record']
        imported['identifier']='vt180'
        saved=self.request('definition_save',record=imported)
        self.assertFalse(saved['ok'],saved)
        # New collisions are still refused by the editor. Simulate an existing
        # store produced before the expanded catalogue introduced this name.
        from disk_format_store import DefinitionStore
        DefinitionStore(self.directory/'disk-formats').save(imported, set(), lambda records: None)
        migrated=self.request('catalogue');self.assertTrue(migrated['ok'],migrated)
        override=next(r for r in migrated['result']['formats'] if r['id']=='vt180')
        self.assertEqual(override['catalogue_status']['status'],'no_recorded_verification')
        self.assertNotIn('scopy_aliases', override['catalogue_status'])
        self.assertNotIn('SCopy340', ' '.join(override['catalogue_status']['source_notes']))
        self.assertIn('overrides a bundled identifier',override['catalogue_status']['summary'])
        # A user override with the same identifier cannot inherit verification.
        custom=self.directory/'custom';custom.write_text('diskdef ibm-3740\n seclen 128\n tracks 77\n sectrk 26\n blocksize 2048\n maxdir 64\n boottrk 2\n os 2.2\nend\n')
        external=self.request('catalogue',path=str(custom));self.assertTrue(external['ok'],external)
        self.assertEqual(external['result']['formats'][0]['catalogue_status']['status'],'no_recorded_verification')

if __name__=='__main__':
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(EvidenceCheck))
    suite.addTest(ProtocolCheck('test_catalogue_status_research_and_external_override'))
    suite.addTest(ProtocolCheck('test_layout_aliases_are_explicit_and_revision_bound'))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(not result.wasSuccessful())
