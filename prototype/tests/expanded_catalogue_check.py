# SPDX-License-Identifier: GPL-3.0-or-later
"""Expanded catalogue evidence and native-engine integration checks."""
import hashlib, json, os, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'prototype'))
sys.path.insert(0,str(ROOT/'tools'))
sys.path.insert(0,str(ROOT/'prototype/tests'))
import catalogue
from build_bundled_catalogue import build, check_raw_pairs, container_checks, raw_evidence
import catalogue_check

SHARED = {'zen9': 'ibm-3740', '22disk-trsc': 'morsddd',
          '22disk-cas2': '22disk-fuj2', '22disk-zeng': '22disk-osbb'}
PAIRS = [('22disk-mit2', '22disk-sei1'), ('22disk-ams1', '22disk-amsd'),
         ('amp3', 'amp5'), ('bettercpm-ccs-40ds', 'bettercpm-default')]


class EvidenceCheck(unittest.TestCase):
    def test_container_checks_are_revision_and_container_specific(self):
        fixtures = ROOT/'fixtures'
        controls = json.loads((fixtures/'final-track-manifest.json').read_bytes())
        record = json.loads((fixtures/'diskdefs-container-checks.json').read_bytes())['ibm-3740']
        entry = dict(executable=True, definition_sha256=record['definition_sha256'])

        def attach(**changes):
            target = entry.copy()
            container_checks({'ibm-3740': target}, {'ibm-3740': dict(record, **changes)}, controls)
            return target['container_checks']

        del record['imd']
        raw = record['raw']
        for changes in [dict(definition_sha256='0'*64), dict(fixture='wrong.raw'),
                        dict(raw=dict(raw, exported_sha256='f'*64)),
                        dict(raw=dict(raw, write_mapping='explicit_alt')),
                        dict(raw=dict(raw, saved_sha256=raw['source_sha256']))]:
            with self.assertRaises(ValueError):
                attach(**changes)
        del raw['saved_sha256']
        with self.assertRaises(ValueError):
            attach()
        del raw['write_mapping']
        self.assertEqual(attach(), {'raw': {'read': 'synthetic'}})
        self.assertIn('No save check recorded', catalogue.evidence_summary(
            dict(status='no_recorded_verification'), attach()))

    def test_public_raw_checks_survive_sync_and_stay_revision_bound(self):
        from sync_diskdefs_master import association_ledger
        path = ROOT/'fixtures/diskdefs-associations.json'
        ledger = json.loads(path.read_bytes())
        self.assertEqual(json.loads(association_ledger(path, {}))['external_raw'], ledger['external_raw'])
        master = catalogue.definitions((ROOT/'fixtures/diskdefs-master').read_text(encoding='utf-8'))
        entries = json.loads((ROOT/'fixtures/diskdefs-provenance.json').read_bytes())['entries']
        for name, count in [('p112', 2), ('p112-old', 1), ('oer-epc-702', 1), ('oer-epc-780', 3)]:
            rows = ledger['external_raw'][name]
            self.assertEqual(len(rows), count)
            self.assertEqual(entries[name]['status'], 'image_verified')
            self.assertEqual(entries[name]['evidence'], list(raw_evidence(master[name], rows)))
            self.assertFalse(list(raw_evidence(master[name]+'# different revision', rows)))
            required = ['raw_sha256', 'boot_sha256', 'verification_path', 'file_bytes']
            if name.startswith('oer-'):
                required.extend(['imd_sha256', 'manifest_sha256', 'collection_path'])
            for key in required:
                incomplete = {k:v for k,v in rows[0].items() if k != key}
                self.assertFalse(list(raw_evidence(master[name], [incomplete])))

    def test_only_a_complete_matching_pair_explains_a_raw_tie(self):
        def candidate(name, other):
            return dict(id=name, catalogue_status=dict(raw_peer=dict(id=other)),
                        evaluation=dict(layout=dict(kind='raw_extent', missing_bytes=0)))

        left, right = PAIRS[2]
        rows = [candidate(left, right), candidate(right, left)]
        self.assertTrue(catalogue.shared_raw_result(rows))
        self.assertFalse(catalogue.shared_raw_result(rows + [candidate('other', left)]))
        self.assertFalse(catalogue.shared_raw_result([rows[0], candidate(right, 'other')]))
        self.assertFalse(catalogue.shared_raw_result([rows[0], dict(rows[1], catalogue_status={})]))
        self.assertFalse(catalogue.shared_raw_result([dict(r, raw_layout={'order': 'outback'}) for r in rows]))
        for change in (dict(missing_bytes=10), dict(kind='physical_mapping'),
                       dict(source_view={'order': 'side_major'})):
            altered = [dict(r, evaluation=dict(layout=dict(r['evaluation']['layout'], **change))) for r in rows]
            self.assertFalse(catalogue.shared_raw_result(altered))
        rows[0]['evaluation']['content_evidence'] = {'matched_files': 1}
        self.assertFalse(catalogue.shared_raw_result(rows))

    def test_raw_peers_require_both_reviewed_revisions(self):
        pairs = json.loads((ROOT/'fixtures/diskdefs-raw-pairs.json').read_bytes())
        blocks = catalogue.definitions(catalogue.read_text(ROOT/'fixtures/diskdefs'))
        names = {name for pair in PAIRS for name in pair}
        self.assertEqual(check_raw_pairs(pairs, blocks), names)
        self.assertEqual(set(catalogue.raw_peers(pairs, blocks)), names)
        for left, right in PAIRS:
            changed = dict(blocks)
            changed[left] += '# other revision\n'
            with self.assertRaises(ValueError):
                check_raw_pairs(pairs, changed)
            self.assertFalse({left, right} & catalogue.raw_peers(pairs, changed).keys())
            del changed[left]
            self.assertFalse({left, right} & catalogue.raw_peers(pairs, changed).keys())
        # A matching fingerprint alone cannot override differing directives.
        blocks['amp5'] = blocks['amp5'].replace('seclen 1024', 'seclen 512')
        pairs[2]['members']['amp5']['definition_sha256'] = catalogue.digest(blocks['amp5'])
        with self.assertRaisesRegex(ValueError, 'Different RAW settings'):
            check_raw_pairs(pairs, blocks)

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
        self.assertEqual(len(blocks), 667)
        self.assertFalse(blocks.keys() & SHARED.keys())
        runtime = catalogue.read_text(ROOT/'fixtures/diskdefs')
        self.assertEqual(len(catalogue.definitions(runtime)), 367)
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
            json.loads((ROOT/'fixtures/diskdefs-associations.json').read_text(encoding='utf-8')),
            Path(os.environ['CPMIMAGE_HELPER']))
        self.assertEqual(runtime.encode('utf-8'), (ROOT/'fixtures/diskdefs').read_bytes())
        self.assertEqual(metadata['master_sha256'], hashlib.sha256((ROOT/'fixtures/diskdefs-master').read_bytes()).hexdigest())
        self.assertEqual(metadata,json.loads((ROOT/'fixtures/diskdefs-provenance.json').read_text(encoding='utf-8')))

class ProtocolCheck(catalogue_check.CatalogueCheck):
    def test_media_and_presets_remain_independently_selectable(self):
        rows = {r['id']: r for r in self.request('catalogue')['result']['formats']}
        self.assertIn('Seiko · 5.25-inch', rows['22disk-sei1']['catalogue_status']['raw_peer']['label'])
        for left, right in PAIRS:
            self.assertEqual(rows[left]['geometry'], rows[right]['geometry'])
            self.assertNotEqual(rows[left]['definition_sha256'], rows[right]['definition_sha256'])
            for name, other in ((left, right), (right, left)):
                status = rows[name]['catalogue_status']
                self.assertEqual(status['raw_peer']['id'], other)
                self.assertNotIn('layout_target', status)
                self.assertEqual(self.request('definition_import', catalogue_identifier=name)
                                 ['result']['record']['identifier'], name)
        self.assertEqual(rows['amp3']['catalogue_status']['status'], 'image_verified')
        self.assertEqual(rows['amp5']['catalogue_status']['status'], 'provisional')
        self.assertIn('disputed', rows['amp3']['catalogue_status']['raw_peer']['note'])
        self.assertIn('JOYCE-2', rows['22disk-amsd']['catalogue_status']['raw_peer']['note'])
        for name in ('scp624', '22disk-cal1', '22disk-ccs1'):
            self.assertNotIn('raw_peer', rows[name]['catalogue_status'])
        # Keep a review link out of an external catalogue, even with unmodified blocks.
        blocks = catalogue.definitions(catalogue.read_text(ROOT/'fixtures/diskdefs'))
        external = self.directory/'external'
        external.write_bytes((blocks['amp3'] + blocks['amp5']).encode())
        custom = self.request('catalogue', path=str(external))['result']['formats']
        self.assertTrue(all('raw_peer' not in row['catalogue_status'] for row in custom))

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
            self.assertNotIn('container_checks', imported['catalogue_status'])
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
        pasted = self.request('definition_import', text=old['ibm-3740'])['result']
        self.assertNotIn('container_checks', pasted['catalogue_status'])
        external = self.directory/'external'
        external.write_bytes(old['ibm-3740'].encode())
        row, = self.request('catalogue', path=str(external))['result']['formats']
        self.assertNotIn('layout_aliases', row['catalogue_status'])
        self.assertNotIn('container_checks', row['catalogue_status'])
        external_entry = self.request('definition_import', catalogue_identifier='ibm-3740')['result']
        self.assertNotIn('container_checks', external_entry['catalogue_status'])
        self.assertEqual(self.request('open', **args)['error'], 'unknown_format')
        external.write_bytes(old['zen9'].replace('Zenith', 'External').encode())
        row, = self.request('catalogue', path=str(external))['result']['formats']
        self.assertNotIn('layout_target', row['catalogue_status'])
        self.assertEqual(self.request('open', **args)['result']['definition_sha256'], row['definition_sha256'])

    # Reuse setup/protocol without rerunning the unrelated parent suite.
    def test_catalogue_status_research_and_external_override(self):
        response=self.request('catalogue');self.assertTrue(response['ok'],response)
        rows={row['id']:row for row in response['result']['formats']}
        self.assertEqual(len(rows),668) # master + boot-derived Amstrad
        tested = {name: row['catalogue_status']['container_checks'] for name, row in rows.items()
                  if 'container_checks' in row.get('catalogue_status', {})}
        self.assertEqual(set(tested), {'ibm-3740', 'bettercpm-default', 'bcm2ss',
                                       'bettercpm-ampro-little-board', 'bettercpm-mm-80t-ds-data',
                                       'osb1sssd', 'kpii', 'morsddd', '22disk-hea1', '22disk-mon1',
                                       'amp3', 'sanyo-mbc1200', 'p112'})
        self.assertIn('6 TD0 images', rows['ibm-3740']['catalogue_status']['summary'])
        self.assertIn('2 RAW images', rows['p112']['catalogue_status']['summary'])
        for kind in ('raw', 'imd'):
            self.assertIn('Synthetic ' + kind.upper(), rows['p112']['catalogue_status']['summary'])
            self.assertEqual(tested['p112'][kind], dict(read='synthetic', write='default'))
        self.assertIn('No RAW or IMD save test', rows['p112-old']['catalogue_status']['summary'])
        name = 'bettercpm-mm-80t-ds-data'
        detail = self.request('definition_import', catalogue_identifier=name)['result']['catalogue_status']
        self.assertEqual(detail['status'], 'no_recorded_verification')
        self.assertEqual(detail['container_checks'], tested[name])
        self.assertEqual(tested[name]['raw']['write'], 'default')
        self.assertEqual(tested[name]['imd']['write'], 'explicit_alt')
        self.assertIn('read-only by default', detail['summary'])
        held=[row for row in rows.values() if row.get('research_only')]
        self.assertEqual(len(held), 295)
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
        self.assertEqual(len(aliases), 9)
        self.assertNotIn('OLY4', aliases)
        self.assertIn('ADV7', rows['22disk-dav1']['catalogue_status']['kraemer_aliases'])
        self.assertIn('OUTBACK', rows['avatar-tc1']['catalogue_status']['source_notes'][0])
        for name in ('oer-epc-702','oer-epc-780'):
            self.assertEqual(rows[name]['manufacturer'], 'Oettle & Reichler')
            summary = rows[name]['catalogue_status']['summary']
            self.assertIn('IMD image', summary)
            self.assertIn('Save and reopen passed', summary)
            self.assertIn('alternating-side RAW', summary)
        avatar = rows['avatar-tc1']['catalogue_status']['summary']
        self.assertIn('explicit OUTBACK', avatar)
        self.assertIn('AVARTAR2.IMD', avatar)
        self.assertNotIn('AVTR-TC1.IMD', avatar)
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
        self.assertNotIn('container_checks', external['result']['formats'][0]['catalogue_status'])

if __name__=='__main__':
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(EvidenceCheck))
    suite.addTest(ProtocolCheck('test_catalogue_status_research_and_external_override'))
    suite.addTest(ProtocolCheck('test_layout_aliases_are_explicit_and_revision_bound'))
    suite.addTest(ProtocolCheck('test_media_and_presets_remain_independently_selectable'))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(not result.wasSuccessful())
