# SPDX-License-Identifier: GPL-3.0-or-later
import base64
import hashlib
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import catalogue_check
from imd_inspection import decode_imd,export_mixed_boot_view,ImdError


def capture(raw, boot_tracks=2):
    result=b'IMD 1.18: 02/12/2026 00:00:00\r\nMixed boot test derived from independently verified IBM3740 RAW bytes\x1a'
    for track in range(77):
        size=256 if track<boot_tracks else 128;count=3328//size
        ids=list(range(1,count+1))
        ids=ids[::2]+ids[1::2]
        result+=bytes((2 if track<boot_tracks else 5,track,0,count,1 if size==256 else 0))+bytes(ids)
        payload=raw[track*3328:(track+1)*3328]
        for sid in ids:result+=b'\x01'+payload[(sid-1)*size:sid*size]
    return result



def cromemco_capture(heads, container, competing_directory=False):
    """Synthetic CRO6/7. The FM shape is a test choice, not a historical claim."""
    from teledisk_check import td0_crc
    boot = b'F' * 2304 + b'M' * 5120
    expected = b''.join(bytes([v])*512 for v in (65, 66, 67, 68))
    # Directory at physical track index 2. File block 2 crosses the next track.
    # SID sequence 1,4,7,10,3,6,9,2,5,8 from the source SIDE1/SIDE2 lists.
    entry = b'\0SKIP    BIN' + bytes([0, 0, 0, 16, 2]) + bytes(15)
    file_sectors = {(2, 5): 65, (2, 8): 66, (3, 1): 67, (3, 4): 68}
    if container == 'imd':
        data = bytearray(b'IMD 1.18: synthetic mixed boot\x1a')
    else:
        data = bytearray(b'TD' + bytes([0, 0, 21, 0, 1, 0, 0, heads]))
        data.extend(td0_crc(data).to_bytes(2, 'little'))
    for index in reversed(range(40*heads)):
        c, h = divmod(index, heads)
        count, shift = (18, 0) if index == 0 else (10, 2)
        ids = list(range(count, 0, -1))
        if container == 'imd':
            data.extend([2 if index == 0 else 5, c, h, count, shift])
            data.extend(ids)
        else:
            header = bytes([count, c, 128 if index == 0 else h])
            data.extend(header + bytes([td0_crc(header) & 255]))
        for sid in ids:
            value = 70 if index == 0 else 77 if index == 1 else file_sectors.get((index, sid), 229)
            payload = bytes([value]) * (128 << shift)
            if sid == 1 and (index == 2 or (competing_directory and index == 4)):
                payload = entry + payload[32:]
                if index == 4:
                    side = b'\0SIDE    BIN' + bytes([0, 0, 0, 16, 95]) + bytes(15)
                    payload = entry + side + payload[64:]
            if container == 'imd':
                data.append(1)
            else:
                data.extend([c, h, sid, shift, 0, td0_crc(payload) & 255])
                data.extend((len(payload)+1).to_bytes(2, 'little') + b'\0')
            data.extend(payload)
    if container == 'td0':
        data.extend(b'\xff\0\0\0')
    return bytes(data), boot, expected


class MixedBootCheck(unittest.TestCase):
    def test_mixed_block_round_trip_crosses_heads_and_tracks(self):
        for container in ('imd', 'td0'):
            data, boot, expected = cromemco_capture(2, container)
            path = self.directory / ('linked.' + container)
            path.write_bytes(data)
            def result(op, **fields):
                reply = self.request(op, **fields)
                self.assertTrue(reply['ok'], str(reply)[:200])
                return reply['result']
            session = result('open', image=str(path), container=container, format='22disk-cro7')['session']
            page = result('filesystem_structure', session=session, view='blocks')
            self.assertTrue(page['physical_links'])
            request = dict(session=session, revision=page['revision'])
            linked = result('source_metadata', block=2, **request)
            self.assertEqual(linked['mixed_blocks'], page['block_count'])
            rows = linked['block_sectors']
            self.assertEqual([(s['cylinder'], s['head'], s['id']) for s in rows],
                             [(1, 0, 5), (1, 0, 8), (1, 1, 1), (1, 1, 4)])
            payload = bytearray()
            for i, link in enumerate(rows):
                fields = dict(request, track_index=link['track_index'], sector_index=link['sector_index'])
                record = result('source_metadata', **fields)
                fs = record['filesystem']
                self.assertEqual((fs['region'], fs['block'], fs['block_offset']), ('data', 2, i * 512))
                self.assertEqual(fs['logical_sector'], 8 + i)
                self.assertEqual(fs['payload_offset'], link['payload_offset'])
                sector = base64.b64decode(record['data'])
                payload.extend(sector)
                viewer = result('inspect_bytes', sector=record['id'], **fields)
                self.assertEqual(bytes.fromhex(viewer['bytes']), sector)
                self.assertEqual(viewer['image_offset'], fs['payload_offset'])
                self.assertEqual(self.request('inspect_bytes', sector=[1, 0, 99], **fields)['error'], 'physical_mapping')
            self.assertEqual(payload, expected)
            prefix = result('inspect_bytes', sector=[0, 0, 1], track_index=79, sector_index=17, **request)
            self.assertEqual(bytes.fromhex(prefix['bytes']), boot[:128])
            self.assertEqual(prefix['image_offset'], 0)
            self.assertEqual(self.request('source_metadata', block=page['block_count'], **request)['error'], 'unknown_block')
            self.assertEqual(self.request('source_metadata', block=True, **request)['error'], 'invalid_request')
            self.assertEqual(self.request('source_metadata', block=2, session=session, revision='stale')['error'], 'stale_revision')
            self.assertEqual(self.request('edit', session=session)['error'], 'read_only')
            self.assertEqual(self.request('save_plan', session=session)['error'], 'read_only')
            self.assertEqual(path.read_bytes(), data)
            path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
            self.assertEqual(self.request('source_metadata', block=2, **request)['error'], 'source_changed')
            self.assertEqual(self.request('inspect_bytes', sector=record['id'], **fields)['error'], 'source_changed')
            self.assertFalse(result('filesystem_structure', view='blocks', **request)['physical_links'])

    def test_mixed_map_distinguishes_directory_padding_limits_and_identical_sides(self):
        from physical_comparison import inventory, mixed_physical_map
        data, _, _ = cromemco_capture(2, 'imd')
        tracks = inventory(data, 'imd', self.directory, None)[-4:]
        view = dict(kind='mixed_boot_prefix', order='side_major', prefix_bytes=2304)
        geometry = dict(sector_size=512, sectors_per_track=10, offset=2304, boot_sectors=0,
                        tracks=3, block_size=2048, directory_blocks=1, directory_entries=24,
                        allocation_blocks=6, skew_table=[3, 0, 1, 2, 4, 5, 6, 7, 8, 9])
        def mapping(g):
            raw = b''.join(s['payload'] for i in (3, 1, 2, 0) for s in reversed(tracks[i]['sectors']))
            return mixed_physical_map(tracks, view, g, raw)
        layout = mapping(geometry)
        self.assertEqual(layout.describe(3, 1)['region'], 'prefix')
        self.assertEqual(layout.describe(1, 4)['first_slot'], 0)
        self.assertEqual(layout.describe(1, 1)['last_slot'], 23)
        self.assertEqual(layout.describe(1, 2)['region'], 'directory_padding')
        self.assertEqual(layout.describe(0, 10)['region'], 'tail')
        self.assertIsNone(layout.block(6))
        for number in range(6):
            for i, link in enumerate(layout.block(number)):
                fs = layout.describe(link['track_index'], link['id'])
                self.assertEqual((fs['block'], fs['block_offset']), (number, i * 512))
        for left, right in zip(tracks[1]['sectors'], tracks[2]['sectors']):
            left['payload'] = right['payload']
        # Both orders place the directory on the last track but disagree elsewhere.
        ambiguous = mapping(dict(geometry, boot_sectors=20, allocation_blocks=2))
        self.assertEqual(ambiguous.directory()['track_index'], 0)
        self.assertIsNone(ambiguous.block(0))

    def test_directory_link_requires_one_physical_observation_after_skew(self):
        import copy
        from physical_comparison import inventory, mixed_physical_map
        data, _, _ = cromemco_capture(2, 'imd')
        tracks = inventory(data, 'imd', self.directory, None)[-4:]
        # In scan order these four tracks are 1/1, 1/0, 0/1, 0/0.
        view = dict(kind='mixed_boot_prefix', order='side_major', prefix_bytes=2304)
        geometry = dict(sector_size=512, sectors_per_track=10, offset=2304, boot_sectors=0,
                        tracks=3, skew_table=[3, 0, 1, 2, 4, 5, 6, 7, 8, 9])
        def decoded():
            return b''.join(s['payload'] for i in (3, 1, 2, 0) for s in reversed(tracks[i]['sectors']))
        raw = decoded()
        location = mixed_physical_map(tracks, view, geometry, raw).directory()
        self.assertEqual((location['track_index'], location['sector_index'], location['sector_id']), (1, 6, 4))
        self.assertEqual((location['directory_offset'], location['payload_offset']), (2304, 3840))
        self.assertIsNone(mixed_physical_map(tracks, dict(view, order='alternating'), geometry, raw))
        self.assertIsNone(mixed_physical_map(tracks, view, geometry, raw[:-1] + b'!'))
        for change in (dict(boot_sectors=1), dict(skew_table=[0]*10)):
            self.assertIsNone(mixed_physical_map(tracks, view, dict(geometry, **change), raw))
        for change in (dict(directory_completeness_confirmed=False), dict(recorded_sector_units=[256])):
            self.assertIsNone(mixed_physical_map(tracks, dict(view, **change), geometry, raw))
        for change in (lambda t: t[1].update(ambiguous_track=True),
                       lambda t: t[0]['sectors'][1].update(crc_error=True),
                       lambda t: t[1]['sectors'][6].update(id=[1, 0, 5])):
            damaged = copy.deepcopy(tracks)
            change(damaged)
            self.assertIsNone(mixed_physical_map(damaged, view, geometry, raw))
        # Equal data on 1/0 and 0/1 conceals two distinct directory locations.
        for left, right in zip(tracks[1]['sectors'], tracks[2]['sectors']):
            left['payload'] = right['payload']
        self.assertIsNone(mixed_physical_map(tracks, view, geometry, decoded()))

    def test_skip_requires_one_intact_fm_track_and_a_consistent_mfm_body(self):
        import copy
        from physical_comparison import inventory, mixed_density_prefix
        tracks = inventory(capture(self.image.read_bytes(), boot_tracks=1), 'imd', self.directory, None)[:5]
        before = copy.deepcopy(tracks)
        self.assertEqual(mixed_density_prefix(tracks[::-1])['body_tracks'], 4)
        self.assertEqual(tracks, before)
        for change in (
                lambda t: t[0].update(encoding='MFM'),
                lambda t: t[1].update(encoding='FM'),
                lambda t: t[1].update(rate_kbps=500),
                lambda t: t[0].update(encoding=None),
                lambda t: t[0].update(ambiguous_track=True),
                lambda t: t[0]['sectors'][1].update(archive_checksum='Mismatch'),
                lambda t: t[0]['sectors'][1].update(id=[1, 0, 3]),
                lambda t: t[0]['sectors'][1].update(id=[0, 0, 1]),
                lambda t: t[0]['sectors'][1].update(available=False),
                lambda t: t[3]['sectors'][0].update(deleted=True),
                lambda t: t[3]['sectors'][0].update(crc_error=True),
                lambda t: t[2]['sectors'].pop(),
                lambda t: t.pop(1),
                lambda t: t.append(t[0])):
            with self.subTest(line=change.__code__.co_firstlineno):
                bad = copy.deepcopy(tracks)
                change(bad)
                self.assertIsNone(mixed_density_prefix(bad))

    def test_skip_cannot_choose_between_two_readable_side_orders(self):
        # ALT reaches the directory at 1/0, side-major at 2/0. The file data differ.
        source = self.directory / 'ambiguous.imd'
        data, _, _ = cromemco_capture(2, 'imd', competing_directory=True)
        source.write_bytes(data)
        reply = self.request('open', image=str(source), container='imd', format='22disk-cro7')
        self.assertFalse(reply['ok'])
        self.assertEqual(reply['error'], 'physical_mapping')
        self.assertEqual(source.read_bytes(), data)

    def test_skip_counts_first_track_once_in_cro6_and_cro7(self):
        for heads, fmt in [(1, '22disk-cro6'), (2, '22disk-cro7')]:
            for container in ('imd', 'td0'):
                with self.subTest(fmt=fmt, container=container):
                    data, boot, expected = cromemco_capture(heads, container)
                    path = self.directory / (fmt + '.' + container)
                    path.write_bytes(data)
                    fields = dict(image=str(path), source_sha256=hashlib.sha256(data).hexdigest())
                    observed = self.request('capture_inspector', **fields)
                    self.assertTrue(observed['ok'], str(observed)[:300])
                    self.assertNotIn('directory_location', observed['result'])
                    density = observed['result']['mixed_density']
                    self.assertEqual(density['body_tracks'], heads*40-1)
                    self.assertEqual(density['fm']['track_bytes'], 2304)
                    reply = self.request('open', image=str(path), container=container, format=fmt)
                    self.assertTrue(reply['ok'], str(reply)[:300])
                    opened = reply['result']
                    view = opened['read_only_view']
                    self.assertEqual(view['order'], 'alternating')
                    self.assertEqual(view['skip_hypothesis']['directory_offset'], len(boot))
                    self.assertIn('7,424', opened['interpretation_notice'])
                    metadata = self.request('source_metadata', session=opened['session'])['result']
                    self.assertEqual(metadata['skip_hypothesis'], view['skip_hypothesis'])
                    self.assertEqual(metadata['tracks'][-1]['sector_count'], 18)
                    location = metadata['directory_location']
                    self.assertEqual((location['cylinder'], location['head']), divmod(2, heads))
                    self.assertEqual((location['sector_id'], location['sector_index']), (1, 9))
                    self.assertEqual(location['payload_offset'], len(boot))
                    sector = self.request('source_metadata', session=opened['session'],
                                          track_index=location['track_index'], sector_index=location['sector_index'])
                    self.assertEqual(base64.b64decode(sector['result']['data'])[:12], b'\x00SKIP    BIN')
                    self.assertEqual(self.request('systems_import', session=opened['session'])['error'], 'read_only')
                    target = str(path) + '.bin'
                    self.assertTrue(self.request('export', session=opened['session'], name='00SKIP.BIN', destination=target)['ok'])
                    self.assertEqual(Path(target).read_bytes(), expected)
                    self.assertTrue(self.request('systems_export', session=opened['session'], path=target+'.boot')['ok'])
                    self.assertEqual(Path(target+'.boot').read_bytes(), boot)
                    self.assertEqual(path.read_bytes(), data)


    def test_record_spaced_sector_ids_preserve_mixed_track_payloads(self):
        import copy,struct
        from teledisk_check import td0_crc
        from capture_extent import mixed_boot_shape
        raw=self.image.read_bytes();decoded=decode_imd(capture(raw));imd=bytearray(b'IMD record-spaced IDs\x1a')
        header=b'TD'+bytes((0,0,21,0,1,0,0,1));td=bytearray(header+struct.pack('<H',td0_crc(header)));records=[]
        for t in decoded['tracks']:
            c=t['cylinder'];rows=sorted(t['sectors'],key=lambda r:r['id']);size=rows[0]['size'];code=(size//128).bit_length()-1
            ids=[i*(size//128) for i in range(len(rows))];head=bytes((len(rows),c,0));td.extend(head+bytes((td0_crc(head)&255,)));imd.extend(bytes((t['mode'],c,0,len(rows),code))+bytes(ids));track=[]
            for sid,r in zip(ids,rows):
                payload=r['payload'];imd.extend(b'\1'+payload);td.extend(bytes((c,0,sid,code,0,td0_crc(payload)&255))+struct.pack('<H',len(payload)+1)+b'\0'+payload)
                track.append(dict(id=sid,size=size,payload=payload,identified=True,payload_healthy=True,healthy=True,recorded_cylinder=c,recorded_head=0))
            records.append(dict(cylinder=c,head=0,sectors=track))
        td.extend(b'\xff');before=copy.deepcopy(records);shape=mixed_boot_shape(records)
        self.assertEqual(len(shape['sector_id_units']['tracks']),2);self.assertEqual(records,before)
        for fault in ('wrong_stride','missing_slot','bad_payload'):
            bad=copy.deepcopy(records)
            if fault=='wrong_stride':bad[0]['sectors'][2]['id']=5
            elif fault=='missing_slot':bad[10]['sectors'].pop(3)
            else:bad[2]['sectors'][0]['healthy']=False
            with self.subTest(fault=fault):self.assertIsNone(mixed_boot_shape(bad))
        defs=self.directory/'record-units.defs';defs.write_text(catalogue_check.CUSTOM);self.assertTrue(self.request('catalogue',path=str(defs))['ok'])
        normal=self.request('open',image=str(self.image),format='custom-3740',container='raw')['result']
        expected=self.directory/'expected';self.assertTrue(self.request('export',session=normal['session'],name='00BINARY.BIN',destination=str(expected))['ok'])
        for ext,data in (('td0',bytes(td)),('imd',bytes(imd)),('raw',raw)):
            source=self.directory/('record-units.'+ext);source.write_bytes(data)
            opened=self.request('open',image=str(source),format='custom-3740',container=ext);self.assertTrue(opened['ok'],opened);opened=opened['result']
            self.assertIn('sector_id_units',opened['read_only_view']);self.assertEqual(len(opened['entries']),3)
            out=self.directory/(ext+'-binary');self.assertTrue(self.request('export',session=opened['session'],name='00BINARY.BIN',destination=str(out))['ok']);self.assertEqual(out.read_bytes(),expected.read_bytes())
            boot=self.directory/(ext+'-boot');self.assertTrue(self.request('systems_export',session=opened['session'],path=str(boot))['ok']);self.assertEqual(boot.read_bytes(),raw[:6656]);self.assertEqual(source.read_bytes(),data)
    def test_mixed_prefix_keeps_all_identified_bytes_and_retains_unaddressed_observations(self):
        import struct,copy
        from teledisk_check import td0_crc
        from capture_extent import mixed_boot_shape
        raw=self.image.read_bytes();decoded=decode_imd(capture(raw));header=b'TD'+bytes((0,0,21,0,1,0,0,1))
        td=bytearray(header+struct.pack('<H',td0_crc(header)));imd=bytearray(b'IMD unaddressed observations regression\x1a');flat=bytearray();records=[]
        for t in decoded['tracks']:
            c,h=t['cylinder'],t['head'];known=sorted(t['sectors'],key=lambda s:s['id']);size=known[0]['size'];code=(size//128).bit_length()-1
            rows=[(r['id'],r['payload'],0) for r in known]+[(100,b'?'*size,64)]
            head=bytes((len(rows),c,h));td.extend(head+bytes((td0_crc(head)&255,)));imd.extend(bytes((t['mode'],c,h,len(rows),code))+bytes(r[0] for r in rows));track=[]
            for sid,payload,flags in rows:
                td.extend(bytes((c,h,sid,code,flags,td0_crc(payload)&255))+struct.pack('<H',len(payload)+1)+b'\0'+payload)
                imd.extend(b'\1'+payload);flat.extend(payload)
                track.append(dict(id=sid,size=size,payload=payload,identified=not flags,payload_healthy=True,healthy=not flags,recorded_cylinder=c,recorded_head=h))
            records.append(dict(cylinder=c,head=h,sectors=track))
        td.extend(b'\xff');before=copy.deepcopy(records);evidence=mixed_boot_shape(records)
        self.assertIsNotNone(evidence);self.assertEqual(len(evidence['excluded_observations']),77);self.assertEqual(records,before)
        for fault in ('missing_identified_slot','unhealthy_record','identified_extra','wrong_address'):
            broken=copy.deepcopy(records)
            if fault=='missing_identified_slot':broken[10]['sectors'].pop(0)
            elif fault=='unhealthy_record':broken[10]['sectors'][-1]['payload_healthy']=False
            elif fault=='identified_extra':broken[10]['sectors'][-1]['identified']=True
            else:broken[10]['sectors'][0]['recorded_cylinder']=11
            with self.subTest(fault=fault):self.assertIsNone(mixed_boot_shape(broken))
        self.assertTrue(self.request('catalogue',path=str(self.directory/'not-present'))['ok'] is False)
        definitions=self.directory/'only.defs';definitions.write_text(catalogue_check.CUSTOM.replace('custom-3740','ibm-3740'))
        self.assertTrue(self.request('catalogue',path=str(definitions))['ok'])
        normal=self.request('open',image=str(self.image),format='ibm-3740',container='raw')['result'];expected=self.directory/'expected'
        self.assertTrue(self.request('export',session=normal['session'],name='00BINARY.BIN',destination=str(expected))['ok'])
        for ext,data in (('td0',bytes(td)),('imd',bytes(imd)),('raw',bytes(flat))):
            source=self.directory/('observed.'+ext);source.write_bytes(data)
            opened=self.request('open',image=str(source),format='ibm-3740',container=ext);self.assertTrue(opened['ok'],opened);view=opened['result']['read_only_view']
            self.assertEqual(len(view['excluded_observations']),77);self.assertEqual(view['prefix_bytes'],6656)
            session = opened['result']['session']
            metadata = self.request('source_metadata', session=session)['result']
            self.assertNotIn('directory_location', metadata)
            self.assertIn('excludes', metadata['mapping_notice'])
            self.assertEqual(self.request('source_metadata', session=session, block=0)['error'], 'physical_mapping')
            out=self.directory/(ext+'-binary');self.assertTrue(self.request('export',session=opened['result']['session'],name='00BINARY.BIN',destination=str(out))['ok']);self.assertEqual(out.read_bytes(),expected.read_bytes())
            boot=self.directory/(ext+'-boot');self.assertTrue(self.request('systems_export',session=opened['result']['session'],path=str(boot))['ok']);self.assertEqual(boot.read_bytes(),raw[:6656])
            self.assertEqual(source.read_bytes(),data)
    setUp=catalogue_check.CatalogueCheck.setUp
    tearDown=catalogue_check.CatalogueCheck.tearDown
    request=catalogue_check.CatalogueCheck.request
    def test_explicit_prefix_keeps_reserved_logical_tracks_in_td0_and_imd(self):
        import struct
        from teledisk_check import td0_crc
        original=self.image.read_bytes()
        normal=self.request('open',image=str(self.image),format='ibm-3740',container='raw');self.assertTrue(normal['ok'],normal)
        expected={}
        for index,entry in enumerate(normal['result']['entries']):
            path=self.directory/f'original-{index}.bin';reply=self.request('export',session=normal['result']['session'],name=entry['name'],destination=str(path));self.assertTrue(reply['ok'],reply);expected[entry['name']]=path.read_bytes()
        for prefix_sizes,boot in (((256,),1),((512,256),2)):
            removed=(2-boot)*3328;body=original[removed:];tracks=len(body)//3328
            prefix=sum(4*size for size in prefix_sizes)
            text=catalogue_check.CUSTOM.replace('custom-3740','prefix-reserved').replace('tracks 77',f'tracks {tracks}').replace('bootsec 52',f'bootsec {boot*26}').replace('end',f' offset {prefix}\nend')
            definitions=self.directory/'prefix.diskdefs';definitions.write_text(text);self.assertTrue(self.request('catalogue',path=str(definitions))['ok'])
            header=b'TD'+bytes((0,0,21,0,1,0,0,1));td=bytearray(header+struct.pack('<H',td0_crc(header)));imd=bytearray(b'IMD generic prefix plus logical reserved tracks\x1a');payloads=[]
            physical=[(size,[bytes([65+i])*size for _ in range(4)]) for i,size in enumerate(prefix_sizes)]
            physical += [(128,[body[t*3328+s*128:t*3328+(s+1)*128] for s in range(26)]) for t in range(tracks)]
            for cylinder,(size,rows) in enumerate(physical):
                code=(size//128).bit_length()-1;ids=list(range(1,len(rows)+1));th=bytes((len(rows),cylinder,0));td+=th+bytes((td0_crc(th)&255,));imd+=bytes((3,cylinder,0,len(rows),code))+bytes(ids)
                for sid,payload in zip(ids,rows):td+=bytes((cylinder,0,sid,code,0,td0_crc(payload)&255))+struct.pack('<H',len(payload)+1)+b'\0'+payload;imd+=b'\1'+payload;payloads.append(payload)
            td+=b'\xff'
            for extension,data in (('td0',bytes(td)),('imd',bytes(imd))):
                with self.subTest(prefix_sizes=prefix_sizes,boot=boot,container=extension):
                    source=self.directory/f'prefix-{boot}.{extension}';source.write_bytes(data)
                    reply=self.request('open',image=str(source),format='prefix-reserved',container=extension);self.assertTrue(reply['ok'],reply)
                    opened=reply['result'];self.assertEqual(opened['read_only_view']['prefix_bytes'],prefix);self.assertEqual(opened['geometry']['boot_sectors'],boot*26);self.assertEqual(opened['geometry']['offset'],prefix)
                    location = self.request('source_metadata', session=opened['session'])['result']['directory_location']
                    self.assertEqual((location['prefix_bytes'], location['reserved_bytes']), (prefix, boot * 3328))
                    self.assertEqual(location['directory_offset'], prefix + boot * 3328)
                    self.assertEqual(location['track_index'], len(prefix_sizes) + boot)
                    reserved = self.request('source_metadata', session=opened['session'],
                                            track_index=len(prefix_sizes), sector_index=0)['result']['filesystem']
                    self.assertEqual((reserved['region'], reserved['payload_offset']), ('reserved', prefix))
                    self.assertNotIn('block', reserved)
                    sector = self.request('source_metadata', session=opened['session'],
                                          track_index=location['track_index'], sector_index=0)['result']['filesystem']
                    self.assertEqual((sector['region'], sector['first_slot'], sector['last_slot']), ('directory', 0, 3))
                    for index,entry in enumerate(opened['entries']):
                        target=self.directory/f'{extension}-{boot}-{index}.bin';out=self.request('export',session=opened['session'],name=entry['name'],destination=str(target));self.assertTrue(out['ok'],out);self.assertEqual(target.read_bytes(),expected[entry['name']])
                    self.assertEqual(source.read_bytes(),data)
        self.assertEqual(self.image.read_bytes(),original)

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
        session = opened['result']['session']
        location = self.request('source_metadata', session=session)['result']['directory_location']
        source.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        stale = self.request('source_metadata', session=session, track_index=location['track_index'],
                             sector_index=location['sector_index'])
        self.assertEqual(stale['error'], 'source_changed')
    def test_mixed_prefix_near_search_uses_effective_definition_in_all_containers(self):
        import struct
        from teledisk_check import td0_crc
        from capture_extent import mixed_boot_shape
        from scoped_view import candidates
        original=self.image.read_bytes();imd=capture(original);decoded=decode_imd(imd)
        header=b'TD'+bytes((0,0,21,0,1,0,0,1));td0=bytearray(header+struct.pack('<H',td0_crc(header)))
        for t in decoded['tracks']:
            c,h=t['cylinder'],t['head'];rows=t['sectors'];head=bytes((len(rows),c,h));td0.extend(head+bytes((td0_crc(head)&255,)))
            for row in rows:
                payload=row['payload'];code=(len(payload)//128).bit_length()-1
                td0.extend(bytes((c,h,row['id'],code,0,td0_crc(payload)&255))+struct.pack('<H',len(payload)+1)+b'\0'+payload)
        td0.extend(b'\xff')
        definitions=self.directory/'mixed.diskdefs';definitions.write_text(catalogue_check.CUSTOM.replace('bootsec 52','bootsec 78'))
        self.assertTrue(self.request('catalogue',path=str(definitions))['ok'])
        for ext,data in (('td0',bytes(td0)),('imd',imd),('raw',original)):
            path=self.directory/('mixed.'+ext);path.write_bytes(data)
            inspected=self.request('inspect',image=str(path));self.assertTrue(inspected['ok'],inspected)
            found=[r for r in inspected['result']['proposed'] if r.get('change')==dict(field='boot_sectors',before=78,after=52)]
            self.assertEqual(len(found),1,(ext,inspected))
            row=found[0];self.assertEqual(row['geometry']['offset'],6656);self.assertEqual(row['geometry']['tracks'],75)
            self.assertEqual(row['geometry']['boot_sectors'],0);self.assertEqual(row['evaluation']['file_verification']['status'],'complete')
            self.assertIn('offset 6656',row['definition']);self.assertEqual(path.read_bytes(),data)
        # An unaligned byte prefix is permitted only with explicit observed evidence.
        geo=dict(tracks=10,sectors_per_track=8,sector_size=1024,boot_sectors=16,offset=0)
        raw=b'X'*(8*8*1024+3328)
        self.assertEqual(candidates(raw,'raw',geo,'definition'),[])
        self.assertTrue(candidates(raw,'raw',geo,'definition',observed_mixed=dict(shape=(10,8,1024),prefix_boundaries=[3328])))
        records=[dict(cylinder=t['cylinder'],head=t['head'],sectors=[dict(id=r['id'],size=len(r['payload']),payload=r['payload'],healthy=True) for r in t['sectors']]) for t in decoded['tracks']]
        self.assertIsNotNone(mixed_boot_shape(records))
        import copy
        for fault in ('gap','duplicate','error','internal-change'):
            broken=copy.deepcopy(records)
            if fault=='gap':broken.pop(10)
            elif fault=='duplicate':broken.append(copy.deepcopy(broken[10]))
            elif fault=='error':broken[0]['sectors'][0]['healthy']=False
            else:broken[10]['sectors'].pop()
            with self.subTest(fault=fault):self.assertIsNone(mixed_boot_shape(broken))

    def test_generated_prefix_definition_works_with_stock_cpmtools(self):
        import os,subprocess
        from scoped_view import definition_for_view
        cli=os.environ.get('CPMWB_STOCK_CPMCP')
        if not cli:self.skipTest('Independent stock cpmtools binary not configured')
        definition=definition_for_view(catalogue_check.CUSTOM,75,6656)
        self.assertIn('boottrk 0',definition);self.assertNotIn('bootsec 0',definition)
        (self.directory/'diskdefs').write_text(definition)
        destination=self.directory/'stock.bin'
        completed=subprocess.run([cli,'-f','custom-3740',str(self.image),'0:BINARY.BIN',str(destination)],cwd=self.directory,capture_output=True)
        self.assertEqual(completed.returncode,0,completed.stderr)
        opened=self.request('open',image=str(self.image),format='ibm-3740',container='raw');self.assertTrue(opened['ok'],opened)
        expected=self.directory/'workbench.bin'
        exported=self.request('export',session=opened['result']['session'],name='00BINARY.BIN',destination=str(expected));self.assertTrue(exported['ok'],exported)
        self.assertEqual(destination.read_bytes(),expected.read_bytes())
        definitions=self.directory/'prefix.defs';definitions.write_text(definition)
        self.assertTrue(self.request('catalogue',path=str(definitions))['ok'])
        opened=self.request('open',image=str(self.image),format='custom-3740',container='raw');self.assertTrue(opened['ok'],opened)
        prefix=self.directory/'boot-prefix.bin';token=opened['result']['session']
        exported=self.request('systems_export',session=token,path=str(prefix));self.assertTrue(exported['ok'],exported)
        self.assertEqual(prefix.read_bytes(),self.image.read_bytes()[:6656])
        page=self.request('inspect_bytes',session=token);self.assertTrue(page['ok'],page)
        self.assertEqual(page['result']['size'],6656);self.assertEqual(page['result']['image_offset'],0)
        self.assertFalse(self.request('systems_import',session=token,path=str(prefix),confirmed=True)['ok'])

    def test_large_but_fully_recorded_boot_tracks_are_preserved(self):
        raw=self.image.read_bytes();data=bytearray(b'IMD larger physical boot tracks\x1a');prefix=b''
        for c in range(77):
            if c<2:
                rows=[bytes([c+sid])*1024 for sid in range(1,10)];data.extend(bytes((2,c,0,9,3))+bytes(range(1,10)));prefix+=b''.join(rows)
            else:
                rows=[raw[c*3328+i*128:c*3328+(i+1)*128] for i in range(26)];data.extend(bytes((2,c,0,26,0))+bytes(range(1,27)))
            for payload in rows:data.extend(b'\1'+payload)
        source=self.directory/'large-boot.imd';source.write_bytes(data)
        found=self.request('inspect',image=str(source));self.assertTrue(found['ok'],found)
        self.assertIn('ibm-3740',[row['id'] for row in found['result']['candidates']])
        opened=self.request('open',image=str(source),format='ibm-3740',container='imd');self.assertTrue(opened['ok'],opened)
        self.assertEqual(opened['result']['read_only_view']['prefix_bytes'],18432)
        boot=self.directory/'whole-boot.bin';reply=self.request('systems_export',session=opened['result']['session'],path=str(boot));self.assertTrue(reply['ok'],reply)
        self.assertEqual(boot.read_bytes(),prefix);self.assertEqual(source.read_bytes(),data)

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
