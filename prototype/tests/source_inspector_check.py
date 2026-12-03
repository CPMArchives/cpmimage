# SPDX-License-Identifier: GPL-3.0-or-later
"""Original source bytes remain distinct from private working-image edits."""
import base64
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import catalogue_check

class SourceInspectorCheck(unittest.TestCase):
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request
    def result(self,op,**fields):
        value=self.request(op,**fields);self.assertTrue(value['ok'],value);return value['result']
    def test_raw_original_payload_survives_working_edits_and_checks_fingerprint(self):
        original=self.image.read_bytes();session=self.result('open',image=str(self.image),format='ibm-3740',container='raw')['session']
        fields=dict(session=session,include_raw=True,track=[0,0],track_index=0,sector_index=1)
        def read():return base64.b64decode(self.result('source_metadata',**fields)['data'])
        self.assertEqual(read(),original[128:256])
        replacement=self.directory/'boot.bin';replacement.write_bytes(b'Z'*(52*128))
        self.result('systems_import',session=session,path=str(replacement),confirmed=True)
        self.assertEqual(read(),original[128:256]);self.assertEqual(self.image.read_bytes(),original)
        self.image.write_bytes(b'Z'+original[1:]);self.assertEqual(self.request('source_metadata',**fields)['error'],'source_changed')
    def test_imd_original_inventory_and_scan_identity(self):
        raw=self.image.read_bytes();encoded=bytearray(b'IMD 1.18: original source test\r\n\x1a')
        for track in range(77):
            encoded.extend(bytes([5,track,0,26,0])+bytes(range(1,27)))
            for slot in range(26):
                data=raw[(track*26+slot)*128:(track*26+slot+1)*128]
                encoded.extend(bytes([1])+data)
        source=self.directory/'source.imd';source.write_bytes(encoded)
        session=self.result('open',image=str(source),format='ibm-3740',container='imd')['session']
        summary=self.result('source_metadata',session=session);self.assertEqual(len(summary['tracks']),77)
        self.assertEqual(len(summary['tracks'][0]['map_states']),26)
        rows=self.result('source_metadata',session=session,track=[0,0])['sectors'];self.assertEqual(rows[1]['recorded_id'],[0,0,2])
        result=self.result('source_metadata',session=session,track=[0,0],track_index=0,sector_index=1)
        self.assertTrue(result['available']);self.assertEqual(base64.b64decode(result['data']),raw[128:256])
        self.assertEqual(source.read_bytes(),bytes(encoded))
    def test_capture_inspector_keeps_duplicate_missing_and_error_records(self):
        import hashlib
        source=self.directory/'uncertain.imd'
        data=b'IMD 1.18: uncertain records\r\n\x1a'+bytes([5,0,0,3,0,1,1,2,2,65,6,66,0])
        source.write_bytes(data)
        fields=dict(image=str(source),source_sha256=hashlib.sha256(data).hexdigest())
        summary=self.result('capture_inspector',**fields)
        self.assertEqual(summary['tracks'][0]['map_states'],[1,2,3])
        rows=self.result('capture_inspector',track_index=0,**fields)['sectors']
        self.assertEqual([row['id'] for row in rows],[1,1,2])
        second=self.result('capture_inspector',track_index=0,sector_index=1,**fields)
        self.assertEqual(base64.b64decode(second['data']),b'B'*128)
        self.assertTrue(second['findings'])
        missing=self.result('capture_inspector',track_index=0,sector_index=2,**fields)
        self.assertFalse(missing['available']);self.assertEqual(missing['data'],'')
        source.write_bytes(data+b'X');self.assertEqual(self.request('capture_inspector',**fields)['error'],'source_changed')
if __name__=='__main__':unittest.main()
