# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import json
from pathlib import Path
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import catalogue_check
from investigation import checked_known,proposals,observed_layout_hypothesis

class InvestigationCheck(unittest.TestCase):
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request
    def result(self,op,**kw):
        reply=self.request(op,**kw);self.assertTrue(reply['ok'],reply);return reply['result']
    def test_supplied_parameters_filter_hypotheses_without_saving(self):
        before=self.image.read_bytes()
        known=dict(sector_size=128,tracks=77,sectors_per_track=26,block_size=1024,directory_entries=64,boot_sectors=52,skew=6)
        info=self.result('investigate',image=str(self.image),known=known)
        self.assertGreater(info['candidate_count'],0)
        page=self.result('investigation_page',token=info['token'])
        self.assertIn('ibm-3740',[row['id'] for row in page['rows']])
        self.assertTrue(all(row['status']=='hypothesis' for row in page['rows']))
        self.assertTrue(all(row['geometry'][k]==v for row in page['rows'] for k,v in known.items()))
        rejected=self.result('investigation_page',token=info['token'],view='rejected')
        self.assertTrue(rejected['rows'])
        self.assertIn('known_parameters',{row['stage'] for row in rejected['rows']})
        opened=self.result('open',image=str(self.image),format='ibm-3740',container='raw')
        extracted=self.directory/'binary.bin'
        self.result('export',session=opened['session'],name=opened['entries'][0]['name'],destination=str(extracted))
        target=self.directory/'investigation.json'
        self.result('investigation_report',token=info['token'],selected='ibm-3740',destination=str(target))
        document=json.loads(target.read_text());self.assertEqual(document['selected_hypothesis'],'ibm-3740')
        self.assertEqual(document['source']['sha256'],hashlib.sha256(before).hexdigest())
        self.assertEqual(document['known_parameters'],known)
        self.assertEqual(document['extraction_results'][0]['status'],'exported')
        self.assertEqual(document['extraction_results'][0]['sha256'],hashlib.sha256(extracted.read_bytes()).hexdigest())
        self.assertTrue(document['tools']['helper_sha256'])
        self.assertEqual(self.image.read_bytes(),before)
        self.assertFalse(self.image.with_suffix('.FDF').exists())
        self.assertFalse(self.request('investigation_report',token=info['token'],destination=str(self.image))['ok'])
        self.assertFalse(self.request('investigation_report',token=info['token'],destination=str(target),selected='not-a-hypothesis')['ok'])
        self.image.write_bytes(before[:-1])
        self.assertFalse(self.request('investigation_report',token=info['token'],destination=str(target))['ok'])
    def test_no_known_parameters_reports_dynamic_geometry_instead_of_aborting(self):
        info=self.result('investigate',image=str(self.image))
        self.assertGreater(info['candidate_count'],0)
        rejected=self.result('investigation_page',token=info['token'],view='rejected')
        rows=list(rejected['rows'])
        while not any(row['id']=='amstrad' for row in rows) and len(rows)<rejected['total']:
            rejected=self.result('investigation_page',token=info['token'],view='rejected',start=len(rows))
            rows.extend(rejected['rows'])
        amstrad=next(row for row in rows if row['id']=='amstrad')
        self.assertEqual(amstrad['stage'],'layout')
        self.assertIn('boot-sector geometry',amstrad['detail'])

    def test_invalid_capture_findings_can_be_exported_without_claiming_a_filesystem(self):
        source=self.directory/'broken.IMD';source.write_bytes(b'IMD broken capture')
        info=self.result('investigate',image=str(source))
        self.assertEqual(info['candidate_count'],0)
        self.assertIn('decoder_finding',info['observations'])
        target=self.directory/'invalid-evidence.json'
        self.result('investigation_report',token=info['token'],destination=str(target))
        document=json.loads(target.read_text())
        self.assertTrue(document['observations']['decoder_finding'])
        self.assertEqual(document['candidates'],[])

    def test_known_parameters_are_bounded_and_do_not_infer_raw_geometry(self):
        for known in ({'tracks':True},{'sector_size':129},{'invented':7},{'tracks':513}):
            with self.assertRaises(ValueError):checked_known(known)
        self.assertEqual(proposals({}),[])
        self.assertLessEqual(len(proposals(dict(tracks=40,sector_size=512,sectors_per_track=9))),81)
        zero=proposals(dict(tracks=40,sector_size=512,sectors_per_track=9,boot_sectors=0))
        self.assertTrue(zero);self.assertTrue(all(' boottrk 0\n' in definition and ' bootsec 0\n' not in definition for _,definition in zero))
        self.assertFalse(self.request('investigate',image=str(self.image),known={'tracks':True})['ok'])
        info=self.result('investigate',image=str(self.image),known={'tracks':1})
        self.assertIn('file length',info['observations']['geometry_status'])
        self.assertFalse(self.request('investigation_page',token=info['token'],view='invalid')['ok'])
        self.assertFalse(self.request('investigation_page',token='stale')['ok'])

    def test_observed_layout_constraints_are_hypotheses_and_reject_uncertainty(self):
        from physical_comparison import inventory
        import tempfile
        source=Path(__file__).resolve().parents[2]/'fixtures/ibm3740-independent.raw'
        from mixed_boot_check import capture
        with tempfile.TemporaryDirectory() as directory:
            tracks=inventory(capture(source.read_bytes()),'imd',Path(directory),None)
        hint=observed_layout_hypothesis(tracks)
        self.assertEqual(hint,dict(sector_size=128,sectors_per_track=26,tracks=75,offset=6656))
        self.assertTrue(all(' offset 6656\n' in definition for _,definition in proposals(hint)))
        tracks[0]['sectors'][0]['crc_error']=True
        self.assertEqual(observed_layout_hypothesis(tracks),{})

    def test_skip_trials_keep_measured_offset_and_logical_reservation_separate(self):
        from mixed_boot_check import capture
        from investigation import skip_hypothesis
        # Same bytes and sector sizes on every track. Only the mode changes.
        data = bytearray(capture(self.image.read_bytes(), boot_tracks=0))
        data[data.index(26)+1] = 2
        source = self.directory / 'density.imd'
        source.write_bytes(data)
        defs = self.directory / 'test.defs'
        defs.write_text(catalogue_check.CUSTOM)
        self.result('catalogue', path=str(defs))
        known = dict(block_size=1024, directory_entries=64, boot_sectors=26, skew=6)
        result = self.result('investigate', image=str(source), known=known)
        facts = result['observations']
        self.assertEqual(facts['layout_hypothesis_constraints']['offset'], 0)
        self.assertEqual(facts['skip_hypothesis_constraints'],
                         dict(tracks=76, sector_size=128, sectors_per_track=26, offset=3328))
        for conflicting in (dict(offset=0), dict(tracks=77), dict(sector_size=512)):
            self.assertFalse(skip_hypothesis(facts['mixed_density'], conflicting))
        rows = self.result('investigation_page', token=result['token'])['rows']
        candidate = next(row for row in rows if row['geometry']['offset'] == 3328)
        self.assertFalse(any('comparison_id' in row for row in rows))
        self.assertEqual(candidate['files'], 3)
        self.assertEqual(candidate['status'], 'hypothesis')
        evaluation = candidate['evaluation']
        self.assertEqual(evaluation['consistency']['status'], 'clean')
        skip = evaluation['layout']['source_view']['skip_hypothesis']
        self.assertEqual((skip['fm_bytes'], skip['additional_prefix_bytes'], skip['reserved_bytes'],
                          skip['directory_offset']), (3328, 0, 3328, 6656))
        self.assertEqual(source.read_bytes(), data)
        raw = self.result('investigate', image=str(self.image), known=known)['observations']
        self.assertNotIn('mixed_density', raw)
        self.assertNotIn('skip_hypothesis_constraints', raw)

    def test_skip_two_sided_trial_without_matching_catalogue_entry(self):
        from mixed_boot_check import cromemco_capture
        defs = self.directory / 'test.defs'
        defs.write_text(catalogue_check.CUSTOM)
        self.result('catalogue', path=str(defs))
        known = dict(block_size=2048, directory_entries=128, boot_sectors=10, skew=3)
        for container in ('imd', 'td0'):
            with self.subTest(container=container):
                data, boot, expected = cromemco_capture(2, container)
                source = self.directory / ('mixed.' + container)
                source.write_bytes(data)
                result = self.result('investigate', image=str(source), known=known)
                self.assertNotIn('layout_hypothesis_constraints', result['observations'])
                self.assertEqual(result['observations']['skip_hypothesis_constraints']['tracks'], 79)
                rows = self.result('investigation_page', token=result['token'])['rows']
                # Both orders reach the same directory at 1/0 with different
                # counts. Do not discard the competing physical interpretation.
                by_order = {r['evaluation']['layout']['source_view']['order']: r for r in rows}
                self.assertEqual(len(rows), 2)
                self.assertEqual(by_order['side_major']['geometry']['offset'], 0)
                self.assertEqual(by_order['side_major']['status'], 'hypothesis')
                row = by_order['alternating']
                self.assertTrue(row['id'].startswith('hypothesis-'))
                self.assertEqual(row['files'], 1)
                view = row['evaluation']['layout']['source_view']
                self.assertEqual(view['order'], 'alternating')
                self.assertEqual(view['skip_hypothesis']['directory_offset'], len(boot))
                self.assertEqual(view['skip_hypothesis']['reserved_bytes'], 5120)
                args = dict(token=result['token'], comparison_id=row['comparison_id'])
                trial = self.result('investigation_compare_orders', **args)
                self.assertEqual(trial['skip_hypothesis'], dict(fm_in_boot=False, fm_bytes=2304,
                    additional_prefix_bytes=0, reserved_mfm_bytes=5120, directory_offset=len(boot), directory_track_index=2))
                self.assertEqual(trial['trials'][0]['boot_sha256'], hashlib.sha256(boot).hexdigest())
                self.assertEqual([t['directory_track'] for t in trial['trials']], [[1,0],[2,0],[2,0]])
                self.assertEqual(trial['trials'][0]['files']['00SKIP.BIN']['sha256'],
                                 hashlib.sha256(expected).hexdigest())
                self.assertEqual(self.request('investigation_compare_orders', **args,
                                              complement_data=True)['error'], 'invalid_request')
                other = self.result('investigation_compare_orders', token=result['token'],
                                    comparison_id=by_order['side_major']['comparison_id'])
                self.assertEqual(other['skip_hypothesis']['directory_offset'], 2304)
                self.assertEqual(other['trials'][1]['directory_track'], [1,0])
                # Reopen the proposal privately and check a file spanning heads.
                draft = self.directory / ('trial-' + container + '.defs')
                draft.write_text(row['definition'])
                self.result('catalogue', path=str(draft))
                opened = self.result('open', image=str(source), container=container, format=row['id'])
                target = self.directory / (container + '.bin')
                self.result('export', session=opened['session'], name='00SKIP.BIN', destination=str(target))
                self.assertEqual(target.read_bytes(), expected)
                self.assertEqual(source.read_bytes(), data)
                self.result('catalogue', path=str(defs))
                # Larry's OFS 2 includes the FM track. Reject a second subtraction.
                inclusive = dict(known, tracks=80, boot_sectors=20, sectors_per_track=10, sector_size=512)
                result = self.result('investigate', image=str(source), known=inclusive)
                self.assertNotIn('skip_hypothesis_constraints', result['observations'])
                row, = self.result('investigation_page', token=result['token'])['rows']
                self.assertEqual(row['geometry']['offset'], 0)
                self.assertEqual(row['evaluation']['consistency']['status'], 'clean')
                view = row['evaluation']['layout']['source_view']
                self.assertEqual(view['skip_hypothesis']['directory_offset'], len(boot))
                inclusive_trial = self.result('investigation_compare_orders', token=result['token'],
                                              comparison_id=row['comparison_id'])
                self.assertEqual(inclusive_trial['skip_hypothesis'], dict(trial['skip_hypothesis'], fm_in_boot=True))
                self.assertEqual(inclusive_trial['trials'], trial['trials'])

    def test_skip_comparison_requires_complete_tracks_and_consistent_counts(self):
        from investigation import skip_comparison_layout, skip_comparison_plan
        from mixed_boot_check import cromemco_capture
        from physical_comparison import inventory, mixed_density_prefix
        tracks = inventory(cromemco_capture(2, 'imd')[0], 'imd', self.directory, None)
        density = mixed_density_prefix(tracks)
        geo = dict(tracks=80, offset=0, boot_sectors=20, sectors_per_track=10, sector_size=512)
        self.assertIsNone(skip_comparison_plan(dict(density, heads=1), geo))
        self.assertIsNone(skip_comparison_plan(dict(density, mfm=dict(density['mfm'], first_id=0)), geo))
        for change in (dict(tracks=79), dict(offset=2304), dict(boot_sectors=0), dict(boot_sectors=15),
                       dict(boot_sectors=90), dict(sector_size=256, sectors_per_track=20),
                       dict(tracks=79, offset=2305), dict(tracks=79, offset=7424)):
            with self.subTest(change=change):
                self.assertIsNone(skip_comparison_plan(density, dict(geo, **change)))
        self.assertIsNone(skip_comparison_layout(tracks[:-1], density))
        tracks[0]['sectors'][0]['findings'] = ['uncertain sector']
        self.assertIsNone(skip_comparison_layout(tracks, density))
        tracks[0]['sectors'][0].update(findings=[], crc_error=True)
        self.assertIsNone(skip_comparison_layout(tracks, density))

    def test_skip_ambiguous_comparison_keeps_all_three_file_readings(self):
        from mixed_boot_check import cromemco_capture
        # A second directory at 2/0 makes the side-major orders readable.
        # Block 95 starts 380 sectors after that directory, at side 1.
        for kind in ('imd', 'td0'):
            with self.subTest(container=kind):
                image, boot, expected = cromemco_capture(2, kind, competing_directory=True)
                source = self.directory / ('ambiguous.' + kind)
                source.write_bytes(image)
                info = self.result('investigate', image=str(source), known=dict(
                    tracks=80, sector_size=512, sectors_per_track=10, boot_sectors=20,
                    block_size=2048, directory_entries=128))
                token = info['token']
                rows = self.result('investigation_page', token=token, view='rejected')['rows']
                row, = [r for r in rows if r['id']=='22disk-cro7']
                key = row['comparison_id']
                result = self.result('investigation_compare_orders', token=token, comparison_id=key)
                self.assertEqual(result['definition_sha256'], key)
                self.assertEqual(result['skip_hypothesis']['directory_offset'], len(boot))
                alt, out, back = result['trials']
                self.assertEqual(alt['files']['00SKIP.BIN']['sha256'], hashlib.sha256(expected).hexdigest())
                for t, marker in ((out, b'M'), (back, b'\xe5')):
                    self.assertEqual(t['files']['00SIDE.BIN']['sha256'], hashlib.sha256(marker*2048).hexdigest())
                self.assertIn(dict(name='00SIDE.BIN', reason='different_directory'), result['differences'])
                reference = self.directory/'boot.bin'
                reference.write_bytes(boot)
                args = dict(token=token, comparison_id=key, reference=str(reference))
                boot_check = self.result('investigation_check_reference', **args, target='boot')
                self.assertEqual(boot_check['outcomes'], dict(alternating='match', side_major='different',
                                                              outback='different'))
                reference.write_bytes(b'M'*2048)
                file_check = self.result('investigation_check_reference', **args, target='00SIDE.BIN',
                                         include_summary=True)
                self.assertEqual(file_check['outcomes'], dict(alternating='absent', side_major='match',
                                                              outback='different'))
                summary = file_check.pop('reference_summary')
                self.assertEqual(summary, dict(status='conflicting_orders', check_count=2, target_count=2,
                                               matching_orders=[], unresolved_orders=[], conflicting_targets=[]))
                result['reference_summary'] = summary
                result['reference_checks'] = [boot_check, file_check]
                report = self.directory / (kind+'.json')
                self.result('investigation_report', token=token, destination=str(report))
                saved = json.loads(report.read_bytes())
                self.assertIsNone(saved['selected_hypothesis'])
                self.assertIn(row, saved['rejected'])
                self.assertEqual(saved['side_order_comparisons'][key], result)
                self.assertEqual(source.read_bytes(), image)
                sidecar = source.with_name(source.name+'.mapping.json')
                self.assertFalse(sidecar.exists())
                sidecar.write_text('{}')
                self.assertEqual(self.request('investigation_compare_orders', token=token,
                                              comparison_id=key)['error'], 'physical_mapping')
                sidecar.unlink()
                source.write_bytes(image + b'\0')
                self.assertEqual(self.request('investigation_compare_orders', token=token,
                                              comparison_id=key)['error'], 'source_changed')

if __name__=='__main__':unittest.main()
