# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit RAW layout hypotheses: positive evidence and safe private views."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest
from raw_layout import checked_layout,layout_candidates
import side_order_check
from side_order_check import DEFINITION,capture
from imd_inspection import decode_imd

class RawLayoutCheck(side_order_check.SideOrderCheck):
    # Reuse only the broker harness, not the inherited cases.
    test_machine_independent_orders_and_ambiguous_empty_rejection = None
    test_failed_format_change_keeps_unsaved_work_and_session = None

    def test_multiple_populated_raw_interpretations_are_not_an_identification(self):
        definitions=self.directory/'diskdefs';definitions.write_text(DEFINITION.replace('BOOT','2')+DEFINITION.replace('unfamiliar-format','same-geometry-alias').replace('BOOT','2'))
        self.result('catalogue',path=str(definitions))
        path=self.directory/'ambiguous.raw';inv=decode_imd(capture('alternating'));path.write_bytes(b''.join(s['payload'] for t in inv['tracks'] for s in sorted(t['sectors'],key=lambda s:s['id'])))
        report=self.result('inspect',image=str(path));self.assertEqual(len(report['candidates']),2)
        self.assertIn('Format ambiguous',report['detection_warning']);self.assertIn('first row is not an identification',report['detection_warning'])

    def test_empty_only_results_explicitly_leave_format_unidentified(self):
        definitions=self.directory/'diskdefs';definitions.write_text(DEFINITION.replace('BOOT','2'))
        self.result('catalogue',path=str(definitions))
        path=self.directory/'empty.raw';path.write_bytes(b'\xe5'*8192)
        report=self.result('inspect',image=str(path))
        self.assertTrue(report['candidates']);self.assertTrue(all(row['evaluation']['directory']['entries']==0 for row in report['candidates']))
        self.assertIn('Format not identified',report['detection_warning'])
        self.assertIn('do not prove the disk is empty',report['detection_warning'])

    def test_raw_hypothesis_selects_order_and_preserves_original(self):
        h=dict(cylinders=4,heads=2,sectors_per_track=8,sector_size=128,source_order='alternating')
        definitions=self.directory/'diskdefs';definitions.write_text(DEFINITION.replace('BOOT','2'))
        self.result('catalogue',path=str(definitions))
        path=self.directory/'unknown.raw'
        inv=decode_imd(capture('side_major'))
        data=b''.join(s['payload'] for t in inv['tracks'] for s in sorted(t['sectors'],key=lambda s:s['id']))
        path.write_bytes(data)
        inspected=self.result('inspect',image=str(path),raw_layout=h)
        self.assertEqual(len(inspected['candidates']),1)
        row=inspected['candidates'][0]
        self.assertEqual(row['evaluation']['layout']['side_order'],'side_major')
        self.assertEqual(row['raw_layout'],h)
        opened=self.result('open',image=str(path),format='unfamiliar-format',container='raw',raw_layout=h)
        self.assertEqual(opened['suggested_name'],'unknown-interpreted.raw')
        dest=self.directory/'file.bin'
        self.result('export',session=opened['session'],name='00TEST.BIN',destination=str(dest))
        self.assertEqual(dest.read_bytes(),b'X'*128)
        blocked=self.request('save_plan',session=opened['session'],destination=str(path),container='raw')
        self.assertFalse(blocked['ok'])
        imported=self.directory/'new.bin';imported.write_bytes(b'Z'*128)
        self.result('edit',session=opened['session'],action='import',name='00NEW.BIN',path=str(imported),confirmed=True)
        self.result('discard',session=opened['session'])
        exported=self.directory/'discarded.bin'
        self.assertFalse(self.request('export',session=opened['session'],name='00NEW.BIN',destination=str(exported))['ok'])
        self.assertEqual(path.read_bytes(),data)
        self.assertFalse(self.request('inspect',image=str(path),raw_layout=dict(h,cylinders=3))['ok'])
        for empty,ambiguous in ((True,False),(False,True)):
            definitions.write_text(DEFINITION.replace('BOOT','0' if ambiguous else '2'))
            self.result('catalogue',path=str(definitions))
            inv=decode_imd(capture('side_major',empty=empty,ambiguous=ambiguous))
            path.write_bytes(b''.join(s['payload'] for t in inv['tracks'] for s in sorted(t['sectors'],key=lambda s:s['id'])))
            self.assertEqual(self.result('inspect',image=str(path),raw_layout=h)['candidates'],[])
            rejected=self.request('open',image=str(path),format='unfamiliar-format',container='raw',raw_layout=h)
            self.assertFalse(rejected['ok'])
            self.assertIn('Ambiguous' if ambiguous else 'empty directory',rejected['message'])

    def test_populated_evidence_precedes_empty_directory_matches(self):
        definitions=self.directory/'diskdefs'
        definitions.write_text(DEFINITION.replace('BOOT','2') +
                               DEFINITION.replace('unfamiliar-format','empty-match').replace('BOOT','0'))
        self.result('catalogue',path=str(definitions))
        inv=decode_imd(capture('side_major'))
        physical=b''.join(s['payload'] for t in inv['tracks'] for s in sorted(t['sectors'],key=lambda s:s['id']))
        h=dict(cylinders=4,heads=2,sectors_per_track=8,sector_size=128,source_order='alternating')
        geometry=dict(tracks=8,sectors_per_track=8,sector_size=128,offset=0)
        path=self.directory/'logical.raw';path.write_bytes(dict(layout_candidates(physical,h,geometry))['side_major'])
        rows=self.result('inspect',image=str(path))['candidates']
        self.assertEqual(rows[0]['id'],'unfamiliar-format')
        empty=next(r for r in rows if r['id']=='empty-match')
        self.assertIn('Weak match',empty['evidence'])
        self.assertIn('does not identify',empty['evidence'])
        self.assertEqual(empty['evaluation']['directory']['entries'],0)
        self.assertGreater(empty['evaluation']['rank'],rows[0]['evaluation']['rank'])

    def test_hypotheses_are_exact_bounded_and_reversible(self):
        h=dict(cylinders=4,heads=2,sectors_per_track=8,sector_size=128,source_order='alternating')
        g=dict(tracks=8,sectors_per_track=8,sector_size=128,offset=0)
        data=b''.join(bytes([i])*1024 for i in range(8))
        converted=dict(layout_candidates(data,h,g))['side_major']
        self.assertEqual(dict(layout_candidates(converted,dict(h,source_order='side_major'),g))['alternating'],data)
        for bad in (dict(h,heads=1),dict(h,sector_size=129),dict(h,cylinders=True),dict(h,source_order='guess'),dict(h,extra=1)):
            with self.assertRaises(ValueError):checked_layout(bad,len(data))
        for bad in (dict(g,offset=128),dict(g,tracks=4),dict(g,sectors_per_track=4)):
            with self.assertRaises(ValueError):layout_candidates(data,h,bad)
        with self.assertRaises(ValueError):checked_layout(h,len(data)-1)

if __name__=='__main__':unittest.main()
