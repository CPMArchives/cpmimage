# SPDX-License-Identifier: GPL-3.0-or-later
"""General side-order evidence, ambiguity, and transactional format changes."""
from pathlib import Path
import sys
import unittest
import json
import os
import hashlib
import subprocess
import tempfile
sys.path[:0] = [str(Path(__file__).resolve().parents[i]) for i in (1, 0)]
import catalogue_check

DEFINITION = """diskdef unfamiliar-format
 seclen 128
 tracks 8
 sectrk 8
 blocksize 1024
 maxdir 32
 boottrk BOOT
 skew 1
 os 2.2
end
"""


def capture(order, *, empty=False, ambiguous=False):
    raw = bytearray(b'\xe5'*8192)
    boot = 0 if ambiguous else 2
    if not empty:
        entry = bytearray(32)
        entry[1:12] = b'TEST    BIN'
        entry[15] = 1
        entry[16] = 1
        raw[boot*1024:boot*1024+32] = entry
        raw[(boot+1)*1024:(boot+1)*1024+128] = b'X'*128
    addresses = [(c,h) for c in range(4) for h in (0,1)] if order=='alternating' else [(c,h) for h in (0,1) for c in range(4)]
    slots = {address:bytes(raw[i*1024:(i+1)*1024]) for i,address in enumerate(addresses)}
    output = bytearray(b'IMD 1.18: 04/12/2026 10:00:00\r\nSynthetic unfamiliar layout\x1a')
    scan = (9,13,10,14,11,15,12,16)
    for c,h in [(c,h) for c in range(4) for h in (0,1)]:
        output.extend(bytes((5,c,h,8,0)) + bytes(scan))
        for sid in scan:
            chunk = slots[c,h][(sid-9)*128:(sid-8)*128]
            output.extend(bytes((1,)) + chunk)
    return bytes(output)


def interrupted_broker():
    """Run the real broker, interrupting only the competing side-major view."""
    import runpy
    root = catalogue_check.ROOT
    sys.path.insert(0, str(root/'experiments/process-comparison'))
    import adapters
    stage = sys.argv.pop(1)
    request, native = adapters.Adapter.request, adapters.Adapter.native

    def competing(image):
        # Only alternating puts the test file's X record on logical track 1.
        return Path(image).read_bytes()[1024:1152] != b'X'*128

    def listing(self, req, *args, **kwargs):
        if stage == 'list' and req['id'] == 'side-order' and competing(req['image']):
            return dict(ok=False, error='timeout', message='simulated timeout')
        return request(self, req, *args, **kwargs)

    def consistency(self, cwd, op, image, *args, **kwargs):
        if stage == 'check' and op == 'filesystem-check' and competing(image):
            raise adapters.Failure('timeout')
        return native(self, cwd, op, image, *args, **kwargs)

    adapters.Adapter.request, adapters.Adapter.native = listing, consistency
    runpy.run_path(str(root/'prototype/broker.py'), run_name='__main__')


class InterruptedOrderCheck(unittest.TestCase):
    request = catalogue_check.CatalogueCheck.request

    def test_interrupted_order_cannot_open_through_fallback(self):
        original = capture('alternating', ambiguous=True)
        for stage in ('list', 'check'):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as temp:
                path = Path(temp)/'ambiguous.imd'
                path.write_bytes(original)
                definitions = Path(temp)/'diskdefs'
                definitions.write_text(DEFINITION.replace('BOOT', '0'))
                args = [sys.executable, '-I', '-B', '-u', __file__, '--interrupt', stage,
                        '--root', str(catalogue_check.ROOT), '--helper', str(catalogue_check.HELPER),
                        '--definition-store', str(Path(temp)/'formats')]
                with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as self.broker:
                    self.assertTrue(self.request('catalogue', path=str(definitions))['ok'])
                    report = self.request('investigate', image=str(path), known=dict(boot_sectors=0))['result']
                    self.assertEqual((report['candidate_count'], report['rejected_count']), (0, 1))
                    reply = self.request('open', image=str(path), format='unfamiliar-format', container='imd')
                    self.assertFalse(reply['ok'])
                    self.assertIn('incomplete', reply['message'])
                self.assertEqual(path.read_bytes(), original)


class SideOrderCheck(unittest.TestCase):
    setUp = catalogue_check.CatalogueCheck.setUp
    tearDown = catalogue_check.CatalogueCheck.tearDown
    request = catalogue_check.CatalogueCheck.request

    def result(self, op, **values):
        reply = self.request(op, **values)
        self.assertTrue(reply['ok'], reply)
        return reply['result']

    def test_machine_independent_orders_and_ambiguous_empty_rejection(self):
        path = self.directory/'unfamiliar.IMD'
        definitions = self.directory/'diskdefs'
        for order in ('alternating','side_major'):
            definitions.write_text(DEFINITION.replace('BOOT','2'))
            self.result('catalogue',path=str(definitions))
            original = capture(order)
            path.write_bytes(original)
            found = self.result('inspect',image=str(path))['candidates']
            self.assertEqual(len(found),1)
            layout = found[0]['evaluation']['layout']
            self.assertEqual(layout['side_order'],order)
            self.assertEqual(len(layout['side_order_trials']),2)
            self.assertEqual(sum(t['accepted'] for t in layout['side_order_trials']),1)
            opened = self.result('open',image=str(path),format='unfamiliar-format',container='imd')
            destination = self.directory/(order+'.bin')
            self.result('export',session=opened['session'],name='00TEST.BIN',destination=str(destination))
            self.assertEqual(destination.read_bytes(),b'X'*128)
            self.assertEqual(path.read_bytes(),original)
        for empty,ambiguous in ((True,False),(False,True)):
            definitions.write_text(DEFINITION.replace('BOOT','0' if ambiguous else '2'))
            self.result('catalogue',path=str(definitions))
            original = capture('alternating',empty=empty,ambiguous=ambiguous)
            path.write_bytes(original)
            found = self.result('inspect',image=str(path))
            self.assertEqual(found['candidates'],[])
            rejected = self.request('open',image=str(path),format='unfamiliar-format',container='imd')
            self.assertFalse(rejected['ok'])
            self.assertIn('Ambiguous' if ambiguous else 'empty directory',rejected['message'])
            self.assertEqual(path.read_bytes(),original)
        # An explicit reviewed profile still overrides an ambiguous inference.
        profile = dict(track_order=[[c,h] for c in range(4) for h in (0,1)],
                       default=dict(mode=5,size=128,sectors=list(range(9,17))))
        path.with_name(path.name+'.mapping.json').write_text(json.dumps(profile))
        opened = self.result('open',image=str(path),format='unfamiliar-format',container='imd')
        self.assertEqual(len(opened['entries']),1)

    def test_logical_tracks_can_span_both_physical_heads(self):
        definition=DEFINITION.replace('tracks 8','tracks 4').replace('sectrk 8','sectrk 16').replace('boottrk BOOT','bootsec 16')
        definitions=self.directory/'diskdefs';definitions.write_text(definition)
        self.result('catalogue',path=str(definitions))
        path=self.directory/'combined.IMD'
        for order in ('alternating','side_major'):
            original=capture(order);path.write_bytes(original)
            inspected=self.result('inspect',image=str(path))
            self.assertEqual(len(inspected['candidates']),1)
            self.assertEqual(inspected['candidates'][0]['evaluation']['layout']['side_order'],order)
            opened=self.result('open',image=str(path),format='unfamiliar-format',container='imd')
            dest=self.directory/(order+'.bin')
            self.result('export',session=opened['session'],name='00TEST.BIN',destination=str(dest))
            self.assertEqual(dest.read_bytes(),b'X'*128)
            # Link a physical sector by its cumulative payload slot, not logical-track width.
            chosen=self.result('inspect_bytes',session=opened['session'],sector=[0,1,9])
            index=1 if order=='alternating' else 4
            self.assertEqual(chosen['image_offset'],index*1024)
            saved=self.directory/(order+'-saved.IMD')
            kw=dict(session=opened['session'],destination=str(saved),container='imd')
            plan=self.result('save_plan',**kw);self.result('save',plan=plan,confirm_sidecar=True,**kw)
            self.assertEqual(saved.read_bytes(),original)
            self.assertEqual(len(self.result('open',image=str(saved),format='unfamiliar-format',container='imd')['entries']),1)

    def test_failed_format_change_keeps_unsaved_work_and_session(self):
        original = self.image.read_bytes()
        opened = self.result('open',image=str(self.image),format='ibm-3740',container='raw')
        token = opened['session']
        imported = self.directory/'new.bin';imported.write_bytes(b'unsaved bytes'+bytes(115))
        self.result('edit',session=token,action='import',name='00UNSAVED.BIN',path=str(imported),confirmed=True)
        failed = self.request('change_format',session=token,format='apple-do')
        self.assertFalse(failed['ok'])
        exported = self.directory/'retained.bin'
        self.result('export',session=token,name='00UNSAVED.BIN',destination=str(exported))
        self.assertEqual(exported.read_bytes(),imported.read_bytes())
        self.assertEqual(self.image.read_bytes(),original)
        # Compatible reinterpretation also preserves the working bytes and dirty flag.
        changed = self.result('change_format',session=token,format='ibm-3740')
        self.assertTrue(changed['dirty'])
        self.assertEqual(changed['format'],'ibm-3740')
        self.assertEqual(changed['session'],token)
        self.result('discard',session=token)
        rejected = self.request('export',session=token,name='00UNSAVED.BIN',destination=str(self.directory/'gone.bin'))
        self.assertFalse(rejected['ok'])
        self.assertEqual(self.image.read_bytes(),original)


class HistoricalTd0SideOrderCheck(unittest.TestCase):
    # Keep external captures optional; synthetic coverage above is unconditional.
    setUp = SideOrderCheck.setUp
    tearDown = SideOrderCheck.tearDown
    request = SideOrderCheck.request
    result = SideOrderCheck.result

    @unittest.skipUnless(os.environ.get('CPMWB_BONDWELL_TD0') and os.environ.get('CPMWB_AMPRO_TD0'),
                         'Historical TD0 captures not configured')
    def test_direct_td0_imports_match_verified_imd_files_and_raw(self):
        root = Path(os.environ['CPMIMAGE_ROOT'])
        digest = lambda data: hashlib.sha256(data).hexdigest()
        cases = [('CPMWB_BONDWELL_TD0','v2.4-bondwell','bw14','side_major'),
                 ('CPMWB_AMPRO_TD0','v2.4-ampro','ampro400d','alternating')]
        for variable,folder,fmt,order in cases:
            with self.subTest(format=fmt):
                source = Path(os.environ[variable]);original = source.read_bytes()
                expected = json.loads((root/'docs/validation'/folder/'qualification.json').read_text())
                self.assertEqual(digest(original),expected.get('td0_sha256',expected['source_sha256']))
                path = self.directory/(fmt+'.td0');path.write_bytes(original)
                self.assertFalse(path.with_name(path.name+'.mapping.json').exists())
                found = self.result('inspect',image=str(path))
                candidate = next(row for row in found['candidates'] if row['id']==fmt)
                self.assertEqual(candidate['evaluation']['layout']['side_order'],order)
                if fmt == 'bw14':
                    # The recorded DPB disagrees with bw14. Check the complete
                    # working view via export evidence without permitting Save.
                    investigation = self.result('investigate', image=str(path),
                        known=dict(tracks=80, sector_size=256, sectors_per_track=18))
                opened = self.result('open',image=str(path),format=fmt,container='td0')
                self.assertEqual(len(opened['entries']),len(expected['files']))
                token = opened['session']
                for entry in expected['files']:
                    destination = self.directory/(fmt+'-'+entry['name'])
                    self.result('export',session=token,name=entry['name'],destination=str(destination))
                    self.assertEqual(digest(destination.read_bytes()),entry['sha256'])
                output = self.directory/(fmt+'-view.raw')
                options = dict(session=token,destination=str(output),container='raw')
                if fmt == 'bw14':
                    view = opened['read_only_view']
                    self.assertEqual(view['kind'], 'recorded_parameter_conflict')
                    self.assertEqual(view['recorded_parameter_conflicts'][0]['differences'],
                                     {'directory_entries': {'recorded': 128, 'interpretation': 64}})
                    self.assertEqual(self.request('save_plan', **options)['error'], 'read_only')
                    self.assertFalse(output.exists())
                    report = self.directory / 'bondwell-report.json'
                    self.result('investigation_report', token=investigation['token'], destination=str(report))
                    exports = json.loads(report.read_text())['extraction_results']
                    self.assertEqual(len(exports), len(expected['files']))
                    self.assertEqual({row['working_snapshot_sha256'] for row in exports},
                                     {expected['raw_sha256']})
                else:
                    plan = self.result('save_plan',**options)
                    self.result('save',plan=plan,confirm_sidecar=True,**options)
                    self.assertEqual(digest(output.read_bytes()),expected['raw_sha256'])
                self.assertFalse(self.request('save_plan',session=token,destination=str(path))['ok'])
                self.assertEqual(path.read_bytes(),original)
                self.assertEqual(source.read_bytes(),original)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--interrupt']:
        sys.argv.pop(1)
        interrupted_broker()
    else:
        unittest.main(verbosity=2)
