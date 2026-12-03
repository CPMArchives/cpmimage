# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional historical Bondwell capture: verify general side-major detection."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'prototype'))
from td02imd_cli import convert
from imd_inspection import decode_imd

CONFIG = ('CPMWB_BONDWELL_IMD', 'CPMWB_IMDU', 'CPMWB_CPMLS', 'CPMWB_CPMCP',
          'CPMIMAGE_ROOT', 'CPMIMAGE_HELPER')


@unittest.skipUnless(all(os.environ.get(key) for key in CONFIG), 'External Ampro capture and tools not configured')
class BondwellSideOrderCheck(unittest.TestCase):
    def test_all_files_and_both_heads_match_independent_extractions(self):
        sys.path.insert(0, str(ROOT / 'prototype/tests'))
        import catalogue_check
        client = catalogue_check.CatalogueCheck()
        client.setUp()
        try:
            expected = json.loads((ROOT / 'docs/validation/v2.4-bondwell/qualification.json').read_text())
            source = Path(os.environ['CPMWB_BONDWELL_IMD'])
            original = source.read_bytes()
            digest = lambda data: hashlib.sha256(data).hexdigest()
            self.assertEqual(digest(original), expected['source_sha256'])
            imd = client.directory / 'bondwell.IMD'
            imd.write_bytes(original)
            capture = imd.read_bytes()
            decoded = decode_imd(capture)
            self.assertFalse(decoded['reasons'])
            raw = client.directory / 'oracle.raw'
            independent = []
            for head in (0,1):
                part = client.directory / ('head'+str(head)+'.raw')
                subprocess.run([os.environ['CPMWB_IMDU'], str(imd), str(part), '-B', '-Q', f'-X{1-head}=0-255'], check=True, capture_output=True)
                independent.append(part.read_bytes())
            raw.write_bytes(b''.join(independent))
            payload = b''.join(s['payload'] for t in sorted(decoded['tracks'], key=lambda t:(t['head'], t['cylinder']))
                               for s in sorted(t['sectors'], key=lambda s:s['id']))
            self.assertEqual(raw.read_bytes(), payload)
            self.assertEqual(digest(payload), expected['raw_sha256'])
            self.assertFalse(imd.with_name(imd.name + '.mapping.json').exists())
            def result(op, **values):
                reply = client.request(op, **values)
                self.assertTrue(reply['ok'], reply)
                return reply['result']
            inspected = result('inspect', image=str(imd))
            candidate = next(row for row in inspected['candidates'] if row['id'] == 'bw14')
            self.assertEqual(candidate['evaluation']['layout']['mapping_source'], 'inferred')
            self.assertEqual(candidate['evaluation']['layout']['mapping_rule'], 'general_side_order')
            self.assertEqual(candidate['evaluation']['layout']['side_order'], 'side_major')
            opened = result('open', image=str(imd), format='bw14', container='imd')
            sector = result('inspect_bytes',session=opened['session'],sector=[0,1,0])
            self.assertEqual(sector['image_offset'],40*18*256)
            self.assertEqual(bytes.fromhex(sector['bytes']),payload[40*18*256:40*18*256+256])
            self.assertEqual(sorted(e['name'] for e in opened['entries']), sorted(e['name'] for e in expected['files']))
            env = dict(os.environ, CPMTOOLS_DISKDEFS=str(ROOT / 'fixtures/diskdefs'))
            listing = subprocess.run([os.environ['CPMWB_CPMLS'], '-f', 'bw14', str(raw)],
                                     env=env, check=True, capture_output=True, text=True).stdout
            names = sorted(line.strip().upper() for line in listing.splitlines() if line.strip() and not line.endswith(':'))
            self.assertEqual(names, sorted(e['name'][2:] for e in expected['files']))
            raw_only_cli = os.environ.get('CPMWB_CPMTOOLS_RAW_ONLY') == '1'
            if raw_only_cli:
                probe = subprocess.run([os.environ['CPMWB_CPMLS'], '-T', 'imd', '-f', 'bw14', str(imd)],
                                       env=env, capture_output=True, text=True)
                self.assertNotEqual(probe.returncode, 0)
                self.assertIn('build compiled without libdsk', probe.stderr)
                print('Independent CLI coverage: IMDU to RAW plus cpmtools; standalone CLI has no LibDsk.')
            for entry in expected['files']:
                name = entry['name']
                streams = []
                for path, flags, label in (((raw, [], 'raw'),)):
                    destination = client.directory / (label + '-' + name)
                    subprocess.run([os.environ['CPMWB_CPMCP'], *flags, '-f', 'bw14', str(path),
                                    '0:' + name[2:], str(destination)], env=env, check=True, capture_output=True)
                    streams.append(destination.read_bytes())
                destination = client.directory / ('wb-' + name)
                result('export', session=opened['session'], name=name, destination=str(destination))
                self.assertEqual(destination.read_bytes(), streams[0])

                self.assertEqual(digest(streams[0]), entry['sha256'])
                self.assertEqual(len(streams[0]), entry['bytes'])
            copy = client.directory / 'unchanged-copy.IMD'
            options = dict(session=opened['session'], destination=str(copy), container='imd')
            plan = result('save_plan', **options)
            result('save', plan=plan, confirm_sidecar=True, **options)
            self.assertEqual(copy.read_bytes(), capture)
            self.assertFalse(copy.with_name(copy.name + '.mapping.json').exists())
            copied = result('open', image=str(copy), format='bw14', container='imd')
            self.assertEqual(len(copied['entries']), 23)
            opened = result('open', image=str(imd), format='bw14', container='imd')
            # Save a private copy in place: original scan order, modes, maps and
            # unchanged sector encodings must survive an edit/save/reopen cycle.
            imported = client.directory / 'new.bin'
            imported.write_bytes(bytes(range(256)))
            result('edit', session=opened['session'], action='import', name='00V24TEST.BIN',
                   path=str(imported), confirmed=True)
            result('discard', session=opened['session'])
            self.assertEqual(imd.read_bytes(), capture)
            result('edit', session=opened['session'], action='import', name='00V24TEST.BIN',
                   path=str(imported), confirmed=True)
            options = dict(session=opened['session'], destination=str(imd), container='imd')
            plan = result('save_plan', **options)
            result('save', plan=plan, confirm_sidecar=True, **options)
            saved_capture = imd.read_bytes()
            saved_inventory = decode_imd(saved_capture)
            self.assertEqual(saved_inventory['comment'], decoded['comment'])
            self.assertEqual(saved_capture.split(b'\x1a', 1)[0], capture.split(b'\x1a', 1)[0])
            for old, new in zip(decoded['tracks'], saved_inventory['tracks']):
                self.assertEqual({k:v for k,v in old.items() if k != 'sectors'},
                                 {k:v for k,v in new.items() if k != 'sectors'})
                self.assertEqual([s['id'] for s in old['sectors']], [s['id'] for s in new['sectors']])
            reopened = result('open', image=str(imd), format='bw14', container='imd')
            saved_raw = client.directory / 'saved-oracle.raw'
            parts = []
            for head in (0,1):
                part = client.directory / ('saved-head'+str(head)+'.raw')
                subprocess.run([os.environ['CPMWB_IMDU'], str(imd), str(part), '-B', '-Q', f'-X{1-head}=0-255'], check=True, capture_output=True)
                parts.append(part.read_bytes())
            saved_raw.write_bytes(b''.join(parts))
            self.assertEqual(saved_raw.stat().st_size, 368640)
            for entry in expected['files'] + [dict(name='00V24TEST.BIN',sha256=digest(imported.read_bytes()))]:
                destination = client.directory / ('reopened-' + entry['name'])
                result('export', session=reopened['session'], name=entry['name'], destination=str(destination))
                self.assertEqual(digest(destination.read_bytes()), entry['sha256'])
                independent = client.directory / ('saved-imd-' + entry['name'])
                subprocess.run([os.environ['CPMWB_CPMCP'], '-f', 'bw14', str(saved_raw),
                                '0:' + entry['name'][2:], str(independent)], env=env, check=True, capture_output=True)
                self.assertEqual(independent.read_bytes(), destination.read_bytes())
            # Untouched physical sectors retain their complete decoded records.
            changed = sum(a != b for old,new in zip(decoded['tracks'],saved_inventory['tracks'])
                          for a,b in zip(old['sectors'],new['sectors']))
            self.assertGreater(changed, 0)
            self.assertLess(changed, 20)

            self.assertEqual(source.read_bytes(), original)
        finally:
            client.tearDown()
            client.doCleanups()


if __name__ == '__main__':
    unittest.main(verbosity=2)
