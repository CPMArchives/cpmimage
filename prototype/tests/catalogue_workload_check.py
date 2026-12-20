# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with target Python, CPMIMAGE_ROOT, CPMIMAGE_HELPER and CPMWB_SIGM_DIR.

Use an isolated image directory and the actual staged broker. Timings include
the protocol round trip. No machine-dependent speed threshold is imposed.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

# Source and listing controls from docs/validation/sigm-picker-regression.
SIGM = {
    '001': (132992, 11, '5ca5e90dcace28c3a8274d3d9fe761c70dfb71c87f1698bf72822f864af54348'),
    '006': (256128, 20, '73cb0db67dd02f4b8fda0df91a1e4d9008cadf9d76b2cd4a024d5a78564ea829'),
    '008': (256256, 25, '4b0216d28485006a6086b165ebde0b46a820c10b6a6d96a546e3c71481ed38fc'),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CatalogueWorkload(unittest.TestCase):
    def setUp(self):
        self.root = Path(os.environ['CPMIMAGE_ROOT']).resolve()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.start = time.perf_counter()
        self.broker = subprocess.Popen(
            [sys.executable, '-I', '-B', '-u', self.root/'prototype/broker.py',
             '--root', self.root, '--helper', os.environ['CPMIMAGE_HELPER'],
             '--definition-store', self.folder/'definitions'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(self.close)
        self.serial = 0

    def close(self):
        self.broker.stdin.close()
        try:
            self.broker.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.broker.kill()
            self.broker.wait()
            raise
        finally:
            self.broker.stdout.close()

    def send(self, op, **fields):
        self.serial += 1
        request = dict(v=1, id=str(self.serial), op=op, **fields)
        self.broker.stdin.write((json.dumps(request)+'\n').encode())
        self.broker.stdin.flush()
        return request['id']

    def receive(self, expected):
        line = self.broker.stdout.readline()
        self.size = len(line)
        reply = json.loads(line)
        self.assertEqual(reply['id'], expected)
        return reply

    def request(self, op, **fields):
        start = time.perf_counter()
        reply = self.receive(self.send(op, **fields))
        self.elapsed = round(1000*(time.perf_counter()-start), 1)
        self.assertTrue(reply['ok'], reply.get('message'))
        return reply['result']

    def record(self, case, **fields):
        print(json.dumps(dict(case=case, **fields)), flush=True)

    def test_cancellation_empty_and_competing_formats(self):
        rows = self.request('catalogue')['formats']
        self.assertEqual(len(rows), 668)
        self.assertLess(self.size, 2*1024*1024)
        self.record('startup', ms=round(1000*(time.perf_counter()-self.start), 1),
                    response_bytes=self.size, rows=len(rows))
        image = self.folder/'empty.raw'
        image.write_bytes((self.root/'fixtures/ibm3740-empty.raw').read_bytes())
        before = digest(image)
        target = self.send('inspect', image=str(image))
        time.sleep(0.05)
        start = time.perf_counter()
        self.send('cancel', target=target)
        reply = self.receive(target)
        self.assertEqual(reply.get('error'), 'cancelled')
        elapsed = round(1000*(time.perf_counter()-start), 1)
        self.assertEqual(self.request('catalogue')['formats'], rows)
        self.record('cancel', ms=elapsed, reload_ms=self.elapsed)
        empty = self.request('inspect', image=str(image))
        self.assertTrue(empty['candidates'])
        self.assertFalse(any(row['evaluation']['directory']['entries'] for row in empty['candidates']))
        self.assertIn('Format not identified', empty['detection_warning'])
        self.assertEqual(digest(image), before)
        self.record('empty', ms=self.elapsed, weak=len(empty['candidates']))

        # A blank 100 KiB side fits hundreds of definitions. Its explanation
        # must still reach the desktop.
        image.write_bytes(bytes([0xe5]) * 102400)
        broad = self.request('inspect', image=str(image))
        self.assertLessEqual(self.size, 256 * 1024)
        self.assertIn('Format not identified', broad['detection_warning'])
        self.assertGreater(len(broad['candidates']), 100)
        self.assertFalse(any(row['evaluation']['directory']['entries'] for row in broad['candidates']))
        rejected = [row['id'] for row in broad['rejected']]
        rejected.extend(i for group in broad.get('rejection_groups', []) for i in group['ids'])
        self.assertEqual(len(set(rejected)), broad['rejected_count'])
        self.record('blank_side', ms=self.elapsed, weak=len(broad['candidates']), response_bytes=self.size)

        # Deliberately reverse the two equal definitions to check the tie-break.
        external = self.folder/'custom'
        external.write_text(''.join(
            f'diskdef {name}\n seclen 128\n tracks 77\n sectrk 26\n blocksize 1024\n'
            ' maxdir 64\n skew 6\n boottrk 2\n os 2.2\nend\n' for name in ['beta', 'alpha']))
        self.request('catalogue', path=str(external))
        image.write_bytes((self.root/'fixtures/ibm3740-independent.raw').read_bytes())
        before = digest(image)
        for _ in range(2):
            result = self.request('inspect', image=str(image))
            self.assertEqual([row['id'] for row in result['candidates']], ['alpha','beta'])
            self.assertIn('Format ambiguous', result['detection_warning'])
        self.assertEqual(digest(image), before)
        self.record('tie', order=['alpha', 'beta'], repeats=2)

    def test_raw_probes_match_single_mounts_and_keep_populated_listings(self):
        # The same short image has an invalid, populated, erased or missing
        # directory depending on the definition's boot offset.
        data = bytearray(b'\xe5' * (104 * 128))
        data[0] = 0xfe
        data[26*128:26*128+32] = b'\0SAMPLE  TXT' + bytes(20)
        image = self.folder/'trial.raw'
        image.write_bytes(data)
        formats = dict(invalid=0, populated=26, erased=52, missing=104)
        defs = self.folder/'diskdefs'
        defs.write_text(''.join(
            f'diskdef {name}\n seclen 128\n tracks 77\n sectrk 26\n blocksize 1024\n'
            f' maxdir 64\n skew 6\n bootsec {boot}\n os 2.2\nend\n'
            for name, boot in formats.items()))

        def native(*args):
            result = subprocess.run([os.environ['CPMIMAGE_HELPER'], *args], cwd=self.folder,
                                    stdout=subprocess.PIPE, timeout=10)
            return json.loads(result.stdout)

        for order in (list(formats), list(reversed(formats))):
            rows = native('probe-catalogue', image.name, *order)['probes']
            self.assertEqual([r['format'] for r in rows], order)
            for row in rows:
                name, probe = row['format'], row['probe']
                single = native('list', image.name, name, 'raw')
                if name == 'populated':
                    self.assertIsNone(probe)
                    self.assertEqual(len(single['entries']), 1)
                elif name == 'erased':
                    self.assertTrue(probe['erased'])
                    self.assertEqual(single['entries'], [])
                else:
                    self.assertFalse(single['ok'])
                    self.assertEqual(probe, single)

        self.request('catalogue', path=str(defs))
        result = self.request('inspect', image=str(image), catalogue_only=True)
        self.assertEqual([(c['id'], c['evaluation']['directory']['entries'])
                          for c in result['candidates']], [('populated', 1), ('erased', 0)])
        self.assertEqual({r['id'] for r in result['rejected']}, {'invalid', 'missing'})
        self.assertEqual(image.read_bytes(), data)

    @unittest.skipUnless(os.environ.get('CPMWB_SIGM_DIR'), 'external SIGM controls')
    def test_sigm_recognition_and_exports(self):
        refs = Path(__file__).resolve().parents[2]/'docs/validation/2026-11-10/final-track-corpus.json'
        cases = json.loads(refs.read_bytes())['cases']
        self.request('catalogue')
        for number, (size, count, sha) in SIGM.items():
            name = f'SIGMV{number}.DSK'
            source = Path(os.environ['CPMWB_SIGM_DIR'])/name
            image = self.folder/'anonymous.dsk'
            image.write_bytes(source.read_bytes())
            self.assertEqual(digest(image), sha)
            self.assertEqual(image.stat().st_size, size)
            result = self.request('inspect', image=str(image))
            elapsed = self.elapsed
            rows = result['candidates']
            self.assertEqual(result['source_sha256'], sha)
            self.assertEqual(len(rows)+result['rejected_count'], 367)
            extra = [i for group in result['rejection_groups'] for i in group['ids']]
            self.assertEqual(len(set(extra)) + len(result['rejected']), result['rejected_count'])
            self.assertEqual(rows[0]['id'], 'ibm-3740')
            self.assertEqual([row['id'] for row in rows if row['evaluation']['directory']['entries']],
                             ['ibm-3740'])
            self.assertNotIn('amstrad', [row['id'] for row in rows])
            ev = rows[0]['evaluation']
            self.assertEqual(ev['directory']['entries'], count)
            self.assertEqual(ev['layout']['missing_bytes'], 256256-size)
            self.assertEqual(ev['consistency']['status'], 'clean')
            args = dict(image=str(image), format='ibm-3740', container='raw')
            preview = self.request('directory_preview', **args)
            preview_ms = self.elapsed
            self.assertEqual(preview['file_count'], count)
            opened = self.request('open', **args)
            self.assertEqual(len(opened['entries']), count)
            exports = {}
            for ref in cases:
                if ref['image'] != name:
                    continue
                entry, = [e['name'] for e in opened['entries'] if e['name'].lower()==ref['name'].lower()]
                destination = self.folder/f'export-{number}-{len(exports)}'
                self.request('export', session=opened['session'], name=entry, destination=str(destination))
                self.assertEqual(destination.stat().st_size, ref['bytes'])
                self.assertEqual(digest(destination), ref['sha256'])
                exports[entry] = ref['sha256']
            self.assertEqual(len(exports), int(number in ('006','008')))
            self.assertEqual(digest(image), sha)
            self.assertEqual(digest(source), sha)
            self.record(name, ms=elapsed, preview_ms=preview_ms, files=count, source_sha256=sha,
                        missing=256256-size, candidates=[r['id'] for r in rows], exports=exports)


if __name__ == '__main__':
    unittest.main(verbosity=2)
