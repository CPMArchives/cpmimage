# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the public conversion module through the real native helper."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from collections import Counter

ROOT = Path(os.environ['CPMIMAGE_ROOT'])
HELPER = Path(os.environ['CPMIMAGE_HELPER'])
sys.path.insert(0, str(ROOT/'prototype'))
from imd_inspection import decode_imd
from teledisk_inspection_check import fixture

SCRIPT = ROOT/'prototype/td02imd_cli.py'


def evidence(path):
    return Counter((t['cylinder'], t['head'], t['mode'], s['id'], s['cylinder'], s['head'],
                    s['size'], bool(s['code']), s['code'] >= 5, s['code'] in (3,4,7,8), s['payload'])
                   for t in decode_imd(path.read_bytes())['tracks'] for s in t['sectors'])


class Td02ImdCheck(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.source = self.directory/'Disk ü.TD0'
        self.source.write_bytes(fixture([(1, 0, b'X'*128, 0)]))

    def run_cli(self, *args, **options):
        dispatch = os.environ.get('CPMIMAGE_DISPATCH_APP')
        command = [dispatch, '/td02imd'] if dispatch else [sys.executable, '-I', '-B', str(SCRIPT), '--helper', str(HELPER)]
        return subprocess.run([*command, *map(str,args)],
                              capture_output='stdout' not in options, timeout=120, **options)

    def test_comment_lines_survive_single_nul_double_nul_and_crlf(self):
        import struct
        from teledisk_check import td0_crc
        original=fixture([(1,0,b'X'*128,0)])
        for index,separator in enumerate((b'\0',b'\0\0',b'\r\n')):
            source=self.directory/('comment-'+str(index)+'.td0')
            header=bytearray(original[:10]);header[7]|=0x80
            text=b'First line'+separator+b'SSQD 256 byte sector, 1-17, 2:1'+separator+b'Third line'
            comment=struct.pack('<H',len(text))+bytes((95,0,17,22,9,13))+text
            data=bytes(header)+struct.pack('<H',td0_crc(header))+struct.pack('<H',td0_crc(comment))+comment+original[12:]
            source.write_bytes(data);result=self.run_cli(source);self.assertEqual(result.returncode,0,result.stderr)
            decoded=decode_imd(source.with_suffix('.IMD').read_bytes())
            self.assertIn(b'First line',decoded['comment']);self.assertIn(b'SSQD 256 byte sector, 1-17, 2:1',decoded['comment']);self.assertIn(b'Third line',decoded['comment']);self.assertIn(b'SSQD 256 byte sector, 1-17, 2:1',result.stdout)
            self.assertNotIn(b'\0',decoded['comment']);self.assertEqual(source.read_bytes(),data)
            self.assertEqual(evidence(source.with_suffix('.IMD')).popitem()[0][-1],b'X'*128)

    def test_exact_header_rate_and_per_track_fm_mode_survive(self):
        from teledisk_check import td0_crc
        import struct
        original=fixture([(1,0,b'X'*128,0)])
        for rate,base in ((0,2),(1,1),(2,0)):
            for fm in (False,True):
                for global_fm in (False,True):
                    source=self.directory/('mode-%s-%s-%s.td0'%(rate,fm,global_fm))
                    header=bytearray(original[:10]);header[5]=rate|(128 if global_fm else 0)
                    track=bytearray(original[12:15]);track[2]|=128 if fm else 0
                    data=bytes(header)+struct.pack('<H',td0_crc(header))+bytes(track)+bytes((td0_crc(track)&255,))+original[16:]
                    source.write_bytes(data);result=self.run_cli(source);self.assertEqual(result.returncode,0,result.stderr)
                    decoded=decode_imd(source.with_suffix('.IMD').read_bytes())
                    self.assertEqual(decoded['tracks'][0]['mode'],base+(0 if fm or global_fm else 3))
                    self.assertEqual(source.read_bytes(),data)

    def test_legacy_14_track_boundary_eof_is_warned_but_partial_records_fail(self):
        from teledisk_check import td0_crc
        import struct
        original=fixture([(1,0,b'X'*128,0)])
        header=bytearray(original[:10]);header[4]=0x14
        legacy=bytes(header)+struct.pack('<H',td0_crc(header))+original[12:-4]
        for label,data in (('plain',legacy),('commented',None)):
            if data is None:
                commented=bytearray(header);commented[7]|=0x80
                text=b'First\0Second';comment=struct.pack('<H',len(text))+bytes((95,0,1,0,0,0))+text
                data=bytes(commented)+struct.pack('<H',td0_crc(commented))+struct.pack('<H',td0_crc(comment))+comment+legacy[12:]
            source=self.directory/(label+'.td0');source.write_bytes(data);result=self.run_cli(source);self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(b'without its final marker',result.stdout);self.assertEqual(evidence(source.with_suffix('.IMD')).popitem()[0][-1],b'X'*128);self.assertEqual(source.read_bytes(),data)
        for label,data in (('partial-payload',legacy[:-1]),('partial-header',legacy+b'\1\2'),('empty',legacy[:12]),('newer',original[:-4])):
            source=self.directory/(label+'.td0');source.write_bytes(data);self.assertNotEqual(self.run_cli(source).returncode,0);self.assertFalse(source.with_suffix('.IMD').exists())

    def test_default_imd_and_txt_and_no_overwrite(self):
        original = self.source.read_bytes()
        result = self.run_cli(self.source)
        self.assertEqual(result.returncode, 0, result.stderr)
        image, text = self.source.with_suffix('.IMD'), self.source.with_suffix('.TXT')
        self.assertEqual(evidence(image).popitem()[0][-1], b'X'*128)
        self.assertEqual(result.stdout, text.read_bytes())
        self.assertIn(b'Verified:', result.stdout)
        retained = image.read_bytes(), text.read_bytes()
        self.assertNotEqual(self.run_cli(self.source).returncode, 0)
        self.assertEqual((image.read_bytes(),text.read_bytes()), retained)
        self.assertEqual(self.source.read_bytes(), original)

    def test_short_terminators_keep_complete_sectors_and_reject_truncation(self):
        original=fixture([(1,0,b'X'*128,0)])
        for suffix in (b'\xff',b'\xff\x27',b'\xff\0\0\0'):
            with self.subTest(terminator=suffix):
                source=self.directory/('ending-'+str(len(suffix))+'.td0')
                source.write_bytes(original[:-4]+suffix)
                result=self.run_cli(source)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertEqual(evidence(source.with_suffix('.IMD')).popitem()[0][-1],b'X'*128)
                self.assertEqual(source.read_bytes(),original[:-4]+suffix)
        for label,data in (('no marker',original[:-4]),('partial header',original[:-4]+b'\x01\x01'),
                           ('partial payload',original[:-5]+b'\xff'),('no tracks',original[:12]+b'\xff')):
            with self.subTest(rejected=label):
                source=self.directory/(label+'.td0');source.write_bytes(data)
                self.assertNotEqual(self.run_cli(source).returncode,0)
                self.assertFalse(source.with_suffix('.IMD').exists())
                self.assertFalse(source.with_suffix('.TXT').exists())

    def test_relative_paths_and_unusable_external_scratch_directory(self):
        env = dict(os.environ, TMPDIR=str(self.directory/'does-not-exist'))
        result = self.run_cli(self.source.name, cwd=self.directory, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.source.with_suffix('.IMD').exists())
        self.assertEqual(evidence(self.source.with_suffix('.IMD')).popitem()[0][-1], b'X'*128)
        self.assertFalse(any(self.directory.glob('.td02imd-*')))

    def test_recorded_errors_missing_and_deleted_data_survive(self):
        self.source.write_bytes(fixture([(1, 2, b'B'*128, 0), (2, 4, b'D'*128, 0),
            (3, 6, b'E'*128, 0), (4, 0x20, b'', 0), (5, 0x10, b'', 0), (100, 0x40, b'N'*128, 0)]))
        result = self.run_cli(self.source)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [s for t in decode_imd(self.source.with_suffix('.IMD').read_bytes())['tracks'] for s in t['sectors']]
        self.assertEqual(len(rows), 6)
        self.assertTrue(rows[0]['code'] >= 5)
        self.assertIn(rows[1]['code'], (3,4))
        self.assertIn(rows[2]['code'], (7,8))
        self.assertEqual([s['code'] for s in rows[3:5]], [0,0])
        self.assertIn(b'Data recorded without a sector ID', result.stdout)
        self.assertIn(b'cannot retain every TD0-specific flag', result.stdout)

    def test_corruption_truncation_and_report_collision_publish_nothing(self):
        valid = self.source.read_bytes()
        for blob in [valid[:-7], fixture([(1,0,b'X'*128,1)]), valid[:15]+bytes([valid[15]^1])+valid[16:]]:
            self.source.write_bytes(blob)
            self.assertNotEqual(self.run_cli(self.source).returncode, 0)
            self.assertFalse(self.source.with_suffix('.IMD').exists())
            self.assertFalse(self.source.with_suffix('.TXT').exists())
        self.source.write_bytes(valid)
        self.source.with_suffix('.TXT').write_bytes(b'retain me')
        self.assertNotEqual(self.run_cli(self.source).returncode, 0)
        self.assertFalse(self.source.with_suffix('.IMD').exists())
        self.assertEqual(self.source.with_suffix('.TXT').read_bytes(), b'retain me')

    def test_redirection_and_stdout_only(self):
        report = self.source.with_suffix('.TXT')
        with report.open('wb') as out:
            result = self.run_cli(self.source, stdout=out, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('TD02IMD', report.read_text(encoding='utf-8'))
        output = self.directory/'elsewhere.IMD'
        result = self.run_cli('--report','-',self.source,output)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(output.with_suffix('.TXT').exists())
        self.assertEqual(evidence(output), evidence(self.source.with_suffix('.IMD')))

    def test_larry_outputs_are_independent_sector_oracles(self):
        source_dir = os.environ.get('CPMWB_OSMO_DIR')
        if not source_dir:
            self.skipTest('Larry fixtures are external; set CPMWB_OSMO_DIR')
        for name in ('OSMOS-DD','OSMO-EMU'):
            with self.subTest(name=name):
                self.source.write_bytes((Path(source_dir)/(name+'.TD0')).read_bytes())
                output = self.directory/(name+'.IMD')
                result = self.run_cli(self.source,output)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(evidence(output), evidence(Path(source_dir)/(name+'.IMD')))


if __name__ == '__main__':
    unittest.main()
