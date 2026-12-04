# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import catalogue_check
from imd_inspection import decode_imd,export_mixed_boot_view,ImdError


def capture(raw):
    result=b'IMD 1.18: 02/12/2026 00:00:00\r\nMixed boot test derived from independently verified IBM3740 RAW bytes\x1a'
    for track in range(77):
        size=256 if track<2 else 128;count=3328//size
        ids=list(range(1,count+1))
        ids=ids[::2]+ids[1::2]
        result+=bytes((2 if track<2 else 5,track,0,count,1 if size==256 else 0))+bytes(ids)
        payload=raw[track*3328:(track+1)*3328]
        for sid in ids:result+=b'\x01'+payload[(sid-1)*size:sid*size]
    return result


class MixedBootCheck(unittest.TestCase):
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request
    def test_qualified_mixed_boot_preserves_all_payload_bytes_and_files(self):
        original=self.image.read_bytes();data=capture(original);source=self.directory/'mixed-boot.IMD';source.write_bytes(data)
        known=dict(sector_size=128,tracks=77,sectors_per_track=26,block_size=1024,directory_entries=64,boot_sectors=52,skew=6)
        info=self.request('investigate',image=str(source),known=known);self.assertTrue(info['ok'],info)
        page=self.request('investigation_page',token=info['result']['token']);self.assertTrue(page['ok'],page)
        row=next(row for row in page['result']['rows'] if row['id']=='ibm-3740')
        self.assertEqual(row['evaluation']['layout']['kind'],'read_only_filesystem_view')
        geometry=row['geometry'];self.assertEqual(export_mixed_boot_view(decode_imd(data),0,geometry),original)
        inspected=self.request('inspect',image=str(source));self.assertTrue(inspected['ok'],inspected)
        self.assertIn('ibm-3740',[row['id'] for row in inspected['result']['candidates']])
        opened=self.request('open',image=str(source),format='ibm-3740',container='imd')
        self.assertTrue(opened['ok'],opened)
        self.assertEqual(opened['result']['read_only_view']['kind'],'mixed_boot_prefix')
        self.assertEqual(source.read_bytes(),data)
        self.assertEqual(self.image.read_bytes(),original)
    def test_uniform_head_view_rejects_incomplete_or_uncertain_mapping(self):
        import copy
        from imd_inspection import export_filesystem_head_view
        def track(cylinder, head, size):
            return dict(cylinder=cylinder,head=head,size=size,mode=2,
                        sectors=[dict(id=1,cylinder=cylinder,head=head,code=1,payload=b'A'*size)])
        inventory=dict(tracks=[track(c,h,128 if h==0 else 256) for c in range(2) for h in (0,1)])
        geometry=dict(tracks=2,sector_size=128,sectors_per_track=1,boot_sectors=0,offset=0)
        payload,mode=export_filesystem_head_view(inventory,0,geometry)
        self.assertEqual(payload,b'A'*256)
        self.assertEqual(mode,'read_only_head_view')
        for broken in ('missing','duplicate','address','error','ids','size'):
            value=copy.deepcopy(inventory)
            first=value['tracks'][0]
            if broken=='missing':value['tracks'].pop(2)
            elif broken=='duplicate':value['tracks'][2]['cylinder']=0
            elif broken=='address':first['sectors'][0]['head']=1
            elif broken=='error':first['sectors'][0]['code']=5
            elif broken=='ids':first['sectors'][0]['id']=0
            else:first['size']=256
            with self.subTest(broken=broken),self.assertRaises(ImdError):
                export_filesystem_head_view(value,0,geometry)

    def test_no_padding_no_partial_boot_no_uncertain_bytes(self):
        raw=self.image.read_bytes();data=decode_imd(capture(raw))
        geo=dict(sector_size=128,tracks=77,sectors_per_track=26,boot_sectors=52)
        for broken in ('partial_boot','missing_payload','wrong_capacity','data_geometry','recorded_address'):
            value=decode_imd(capture(raw));geometry=geo.copy()
            if broken=='partial_boot':geometry['boot_sectors']=1
            elif broken=='missing_payload':value['tracks'][0]['sectors'][0]['code']=0
            elif broken=='wrong_capacity':value['tracks'][0]['sectors'].pop()
            elif broken=='data_geometry':value['tracks'][3]['size']=256
            else:value['tracks'][0]['sectors'][0]['cylinder']=7
            with self.subTest(broken=broken),self.assertRaises(ImdError):export_mixed_boot_view(value,0,geometry)

    def test_declared_prefix_retains_bytes_and_rejects_wrong_offsets(self):
        raw=self.image.read_bytes()
        value=decode_imd(capture(raw))
        # Remove half of the first physical track; retain it as an explicit prefix.
        first=value['tracks'][0]
        first['sectors']=first['sectors'][:6]
        for index,sector in enumerate(first['sectors'],1):sector['id']=index
        geo=dict(sector_size=128,tracks=75,sectors_per_track=26,boot_sectors=0,offset=6*256+3328)
        expected=b''.join(s['payload'] for s in first['sectors'])+raw[3328:]
        self.assertEqual(export_mixed_boot_view(value,0,geo),expected)
        for offset in (0,geo['offset']-1,geo['offset']+1):
            with self.subTest(offset=offset),self.assertRaises(ImdError):
                export_mixed_boot_view(value,0,dict(geo,offset=offset))
        value['tracks'][1]['sectors'][0]['code']=5
        with self.assertRaises(ImdError):export_mixed_boot_view(value,0,geo)

if __name__=='__main__':unittest.main()
