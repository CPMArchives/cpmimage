# SPDX-License-Identifier: GPL-3.0-or-later
"""Recorded lowercase names must export without rewriting the image."""
import hashlib,json,os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(os.environ['CPMIMAGE_ROOT']);HELPER=Path(os.environ['CPMIMAGE_HELPER'])
class LowercaseNamesCheck(unittest.TestCase):
    def test_lowercase_exports_and_case_collision_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'diskdefs').write_text('diskdef test\n seclen 128\n tracks 77\n sectrk 26\n blocksize 1024\n maxdir 64\n skew 6\n boottrk 2\n os 2.2\nend\n')
            data=bytearray((ROOT/'fixtures/ibm3740-independent.raw').read_bytes())
            pos=data.index(b'BINARY  BIN',6656,9984);slot=pos-1
            image=p/'image.raw';image.write_bytes(data)
            def request(*args):
                r=subprocess.run([str(HELPER),*args],cwd=d,capture_output=True,text=True,timeout=10)
                return json.loads(r.stdout)
            baseline=p/'baseline';self.assertTrue(request('export',str(image),'test','raw','00BINARY.BIN',str(baseline))['ok'])
            data[pos:pos+11]=b'binary  bin';image.write_bytes(data);before=hashlib.sha256(image.read_bytes()).hexdigest()
            listing=request('list',str(image),'test','raw');self.assertTrue(listing['ok'],listing)
            result=p/'result';self.assertTrue(request('export',str(image),'test','raw','00BINARY.BIN',str(result))['ok']);self.assertEqual(result.read_bytes(),baseline.read_bytes())
            self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(),before)
            duplicate=bytearray(data[slot:slot+32]);duplicate[1:12]=b'BINARY  BIN';duplicate[12:16]=bytes((0,0,0,1));duplicate[16:]=bytes((240,))+bytes(15)
            empty=next(i for i in range(6656,6784,32) if data[i]==229)
            data[empty:empty+32]=duplicate;image.write_bytes(data)
            reply=request('list',str(image),'test','raw');self.assertFalse(reply['ok']);self.assertEqual(reply['error'],'ambiguous_filename')
if __name__=='__main__':unittest.main()
