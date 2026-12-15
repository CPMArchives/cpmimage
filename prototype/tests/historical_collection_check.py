# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional checks against the December 13 Kraemer export and SIG/M references."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import unittest

import catalogue_workload_check as workload

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools'))
from disk_format import render_definition
from historical_import import convert, index_blocks, ReviewOnly


# Newly representable records in the pinned source. No external definition
# text or disk contents are shipped with these controls.
ADDITIONAL = set("""ADV1 BMC1 CLX2 COMB EVE1 GNA1 KAY3 LEX2 LOB2 LOB3 MIC5 MOL2 MOR6 MOS1
                    NOR1 OCT1 OKI1 OLI6 OSB4 OSB5 OSB7 QDP2 TEL4 TRS4 TRSR ZEN3 ZEN6 ZENI""".split())


LIMITED = set("""ACT3 ADV3 ADV6 AMS8 AMS9 ARI1 ATR3 BIG5 BIG6 BIO1 BIT1 CAS1 COL9 DIG4 DIR1
                 DIR2 EPS2 EPS3 HCL1 HEW1 IBS1 ICL4 ITH3 ITT1 ITT2 JCI1 MAI1 MC1 NCR2 NDR1
                 OLI2 OTF1 OTR1 OTR2 P111 PHI3 RC70 RC71 RC72 SAN4 SDS1 SIN2 SPE7 TEK1 TOS1
                 TRS7 TRST TRSU TRSV TRSW XER1 ZEI1 ZENB""".split())


LABELLED = set("""ABD1 ACN1 ACN2 ACN3 ACN4 ACT2 ADV2 ADV5 ATR2 BEE4 BEE5 BEE6 BEE7 BIG4
                  CBM1 CCS1 CCS2 CCS3 COL2 COL3 COL7 COMF DIG1 FUT1 KAY2 KAY4 MIC6 PRO1
                  SDS2 SHA1 SPE2 TAT1 TOS4 VEC1 XER7 XER9 XERB XERC XERD XERE XERF XOR1 ZOR1 ZOR2""".split())
LABELLED_LIMITED = set('ABD1 BEE6 CBM1 COL2 COMF PRO1 SHA1 TOS4 XER7 ZOR2'.split())
PER_SIDE = {'SHA5'}


def two_entry_image(source):
    """Independently encode a file crossing a directory entry and reaching DSM."""
    from compare_kraemer_catalogue import physical
    p = physical(source)
    assert p['order'] in ('SIDES', 'UNSPECIFIED', 'CYLINDERS', 'EAGLE') and not p['skip']
    size, width = p['size'], p['sectors']
    block, capacity = 128 << p['BSH'], 16384 * (1 + p['EXM'])
    start = (p['OFS'] * width if 'OFS' in p else p['SOFS']) * size
    total = p['cylinders'] * p['sides'] * width * size
    logical = bytearray(b'\xe5' * total)
    logical[:start] = b'\x55' * start
    end = start + (p['DSM'] + 1) * block
    logical[end:] = b'\xa7' * (total - end)
    content = hashlib.shake_256(source.encode('ascii')).digest(capacity + 384)
    first = (p['AL0'] << 8 | p['AL1']).bit_count()
    pointer = 2 if p['DSM'] >= 256 else 1
    for i, (ex, rc, blocks) in enumerate([
            (p['EXM'], 128, range(first, first + capacity // block)),
            (p['EXM'] + 1, 3, [p['DSM']])]):
        pointers = b''.join(n.to_bytes(pointer, 'little') for n in blocks)
        entry = b'\0CROSS   BIN' + bytes([ex, 0, 0, rc]) + pointers.ljust(16, b'\0')
        logical[start + i*32:start + (i+1)*32] = entry
        chunk = content[i*capacity:(i+1)*capacity]
        pos = start + blocks[0]*block
        logical[pos:pos+len(chunk)] = chunk
    # Store the physical sectors in reverse scan order. Logical bytes are
    # assigned directly by SIDE sequence, independently of the imported skew.
    imd = bytearray(b'IMD 1.18: synthetic extent check\r\n\x1a')
    mode = (0 if p['encoding'] == 'FM' else 3) + (0 if p['rate'] == 'HIGH' else 2)
    raw = bytearray()
    tracks = {}
    cylinders = range(p['cylinders'])
    order = [(c,h) for c in cylinders for h in range(p['sides'])]
    if p['order'] in ('CYLINDERS', 'EAGLE'):
        second = reversed(cylinders) if p['order'] == 'CYLINDERS' else cylinders
        order = [(c,0) for c in cylinders] + [(c,1) for c in second]
    for cylinder, head in order:
        ids = p[f'side{head+1}']['sectors']
        pos = len(raw)
        data = {sid: logical[pos+j*size:pos+(j+1)*size] for j, sid in enumerate(ids)}
        tracks[cylinder,head] = data
        for sid in sorted(ids):
            raw.extend(data[sid])
    for (cylinder,head), data in sorted(tracks.items()):
        label = p[f'side{head+1}']['head']
        flag = 0x40 if label != head else 0
        imd.extend([mode, cylinder, head | flag, width, size.bit_length()-8, *reversed(data)])
        if flag:
            imd.extend([label] * width)
        for sid in reversed(data):
            imd.append(1)
            imd.extend(bytes(b ^ 255 for b in data[sid]) if p['complement'] else data[sid])
    return bytes(raw), bytes(imd), content


def collection():
    content = Path(os.environ['CPMWB_KRAEMER_FILE']).read_bytes()
    if hashlib.sha256(content).hexdigest() != '0c1803f56f6fdd10548becbe5d0bccddb5251e41a13bf58e3a3e5f7f90fe1481':
        raise ValueError('Use the December 13, 2026 Kraemer export for this regression.')
    return content.decode('ascii')


@unittest.skipUnless(os.environ.get('CPMWB_P112_DIR'), 'decompressed P112 kit images')
class P112KitCheck(unittest.TestCase):
    def test_boot_and_files_against_system_parameters(self):
        broker = workload.CatalogueWorkload()
        self.addCleanup(broker.doCleanups)
        broker.setUp()
        ledger = json.loads((broker.root/'fixtures/diskdefs-associations.json').read_bytes())
        for fmt in ('p112', 'p112-old'):
            for proof in ledger['external_raw'][fmt]:
                with self.subTest(disk=proof['disk']):
                    self.check_disk(broker, fmt, proof)

    def check_disk(self, broker, fmt, proof):
        data = (Path(os.environ['CPMWB_P112_DIR'])/proof['disk']).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), proof['raw_sha256'])
        pos = proof['dpb_offset']
        dpb = data[pos:pos+15]
        self.assertEqual(dpb.hex(), proof['dpb_hex'])
        spt, bsh, blm, exm, dsm, drm, al0, al1, cks, ofs = struct.unpack('<HBBBHHBBHH', dpb)
        self.assertEqual((spt, bsh, blm, exm, al1, cks), (72, 4, 15, 0, 0, (drm+1)//4))
        self.assertEqual((ofs, dsm, drm, al0), (2,710,255,240) if fmt == 'p112' else (1,714,127,192))
        start = ofs * spt * 128
        self.assertEqual(start, proof['boot_bytes'])
        block = 128 << bsh
        first = al0.bit_count()
        self.assertEqual(first * block, (drm+1)*32)
        # Reconstruct from the image DPB and directory, independently of the
        # catalogue, including the user number, attribute bits and final record.
        files = {}
        occupied = []
        used = set()
        for index in range(drm+1):
            offset = start + index*32
            entry = data[offset:offset+32]
            if entry[0] > 15:
                continue
            occupied.append(index)
            title = bytes(b & 127 for b in entry[1:12]).decode('ascii')
            name = f'{entry[0]:02d}' + title[:8].rstrip()
            if title[8:].strip():
                name += '.' + title[8:].rstrip()
            extent = entry[12] + 32*entry[14]
            parts = files.setdefault(name, {})
            self.assertNotIn(extent, parts)
            payload = bytearray()
            for n in struct.unpack('<8H', entry[16:]):
                if n:
                    self.assertTrue(first <= n <= dsm)
                    self.assertNotIn(n, used)
                    used.add(n)
                    payload.extend(data[start+n*block:start+(n+1)*block])
            length = entry[15]*128
            self.assertGreaterEqual(len(payload), length)
            parts[extent] = payload[:length]
        self.assertEqual(min(used), first)
        self.assertEqual(max(occupied) >= 128, fmt == 'p112')
        self.assertEqual(len(files), proof['files'])
        image = broker.folder/proof['disk']
        image.write_bytes(data)
        opened = broker.request('open', image=str(image), format=fmt, container='raw')
        self.assertEqual({e['name'] for e in opened['entries']}, set(files))
        token = opened['session']
        boot = image.with_suffix('.boot')
        broker.request('systems_export', session=token, path=str(boot))
        self.assertEqual(workload.digest(boot), proof['boot_sha256'])
        self.assertEqual(boot.read_bytes(), data[:start])
        total = 0
        for i, (name, parts) in enumerate(files.items()):
            dest = image.with_suffix(f'.{i}')
            broker.request('export', session=token, name=name, destination=str(dest))
            expected = b''.join(parts[j] for j in range(len(parts)))
            self.assertEqual(dest.read_bytes(), expected, name)
            total += len(expected)
        self.assertEqual(total, proof['file_bytes'])
        self.assertEqual(image.read_bytes(), data)


@unittest.skipUnless(os.environ.get('CPMWB_KRAEMER_FILE'), 'external 22DISK definitions')
class HistoricalCollectionCheck(unittest.TestCase):
    def test_disputed_sources_and_ibx2_boundary(self):
        text = collection()
        lines = text.splitlines(keepends=True)
        targets = {'JR01','P112','VAR1','IBX2'}
        sources = {i['name']: ''.join(lines[i['line']-1:i['end']]) for i in index_blocks(text)
                   if i['kind'] == '22DISK' and i['name'] in targets}
        self.assertEqual(set(sources), targets)
        broker = workload.CatalogueWorkload()
        self.addCleanup(broker.doCleanups)
        broker.setUp()
        request = broker.request
        for source in sources.values():
            review = request('definition_import', text=source)
            self.assertEqual(set(review), {'review_only', 'source'})
            self.assertEqual(review['source'], source)
        self.assertEqual(request('definition_list')['records'], [])

        # Test the existing arithmetic factor 3 and a synthetic factor 4
        # against both encodings. Neither trial establishes the IBEX layout.
        three = sources['IBX2']
        four = three.replace('EXM 2', 'EXM 3')
        trial = request('definition_import', text=four)['record']
        request('definition_save', record=dict(trial, identifier='trial-four'))
        for source, correct in [(three, '22disk-ibx2'), (four, 'trial-four')]:
            raw, _, expected = two_entry_image(source)
            image = broker.folder/(correct+'.raw')
            image.write_bytes(raw)
            for fmt in ('22disk-ibx2', 'trial-four'):
                opened = request('open', image=str(image), format=fmt, container='raw')
                out = broker.folder/(correct+'-'+fmt+'.bin')
                request('export', session=opened['session'], name='00CROSS.BIN', destination=str(out))
                self.assertEqual(out.read_bytes() == expected, fmt == correct)
            self.assertEqual(image.read_bytes(), raw)

    def test_native_validation_of_conversions(self):
        text = collection()
        lines = text.splitlines(keepends=True)
        counts = Counter()
        for item in index_blocks(text):
            if item['kind'] != '22DISK':
                continue
            if item['end'] is None:
                counts['incomplete'] += 1
                continue
            source = ''.join(lines[item['line']-1:item['end']])
            try:
                record = convert(source).record
            except ReviewOnly:
                counts['review'] += 1
                continue
            with self.subTest(identifier=item['name']):
                self.assertEqual(record['import_source']['diskdefs_text'], source)
                g = render_definition(record).describe(os.environ['CPMIMAGE_HELPER'])
                fields = record['definition']
                self.assertEqual(g['extent_factor'], fields['logicalextents'])
                self.assertEqual(g['directory_blocks'], fields['dirblks'])
                self.assertEqual(g['skew_table'], fields['skew']['slots'])
                if item['name'] in LIMITED | LABELLED_LIMITED:
                    from compare_kraemer_catalogue import physical
                    self.assertEqual(g['allocation_blocks'], physical(source)['DSM'] + 1)
                else:
                    self.assertNotIn('allocation_blocks', g)
                counts['draft'] += 1
        self.assertEqual(counts, dict(incomplete=8, review=166, draft=408))

    def test_additional_layouts_cross_entry_and_last_block(self):
        self.check_layouts(ADDITIONAL | LIMITED)

    def test_recorded_head_layouts(self):
        self.check_layouts(LABELLED)

    def test_independent_side_orders(self):
        self.check_layouts(PER_SIDE)

    def check_layouts(self, names):
        text = collection()
        lines = text.splitlines(keepends=True)
        broker = workload.CatalogueWorkload()
        self.addCleanup(broker.doCleanups)
        broker.setUp()
        request = broker.request
        seen = set()
        for item in index_blocks(text):
            name = item['name']
            if item['kind'] != '22DISK' or name not in names:
                continue
            with self.subTest(identifier=name):
                source = ''.join(lines[item['line']-1:item['end']])
                raw, imd, expected = two_entry_image(source)
                record = request('definition_import', text=source)['record']
                record['identifier'] = 'check-' + name.lower()
                request('definition_save', record=record)
                for kind, data in [('raw', raw), ('imd', imd)]:
                    path = broker.folder / f'{name}.{kind}'
                    path.write_bytes(data)
                    if kind == 'raw' and name == 'SHA1':
                        failed = broker.receive(broker.send('open', image=str(path), format=record['identifier'], container=kind))
                        self.assertEqual(failed.get('error'), 'unsupported_transform', failed)
                        continue
                    opened = request('open', image=str(path), format=record['identifier'], container=kind)
                    out = broker.folder / f'{name}-{kind}.bin'
                    request('export', session=opened['session'], name='00CROSS.BIN', destination=str(out))
                    self.assertEqual(out.read_bytes(), expected)
                    self.assertEqual(path.read_bytes(), data)
                seen.add(name)
        self.assertEqual(seen, names)

    @unittest.skipUnless(os.environ.get('CPMWB_SIGM_DIR'), 'external SIG/M volumes')
    def test_a1_against_sigm(self):
        broker = workload.CatalogueWorkload()
        self.addCleanup(broker.doCleanups)
        broker.setUp()
        request = broker.request
        text = collection()
        choices = request('definition_import', text=text)['choices']
        primary = [i for i, row in enumerate(choices) if row['kind'] == '22DISK']
        self.assertEqual(len(primary), 582)
        index, = [i for i in primary if choices[i]['name'] == 'A1']
        rec = request('definition_import', text=text, block_index=index)['record']
        origin = rec['import_source']['diskdefs_text']
        commas = origin.replace('FM HIGH','FM, HIGH').replace('26 128','26,128')
        self.assertNotEqual(commas, origin)
        original = request('definition_import', text=commas)['record']
        for field in ('definition', 'layout'):
            self.assertEqual(original[field], rec[field])
        request('definition_save', record=rec)
        refs = Path(__file__).resolve().parents[2]/'docs/validation/v2.6-catalogue/sigm-file-references.json'
        for image, files in json.loads(refs.read_bytes()).items():
            source = Path(os.environ['CPMWB_SIGM_DIR'])/image
            temp = broker.folder/'test.raw'
            temp.write_bytes(source.read_bytes())
            expected = workload.SIGM[Path(image).stem.removeprefix('SIGMV')][2]
            self.assertEqual(workload.digest(temp), expected)
            opened = request('open', image=str(temp), format=rec['identifier'], container='raw')
            self.assertEqual(set(files), {r['name'] for r in opened['entries']})
            for i, (name, meta) in enumerate(files.items()):
                with self.subTest(image=image, name=name):
                    dest = broker.folder/(image+str(i))
                    request('export', session=opened['session'], name=name, destination=str(dest))
                    self.assertEqual(dest.stat().st_size, meta['bytes'])
                    self.assertEqual(workload.digest(dest), meta['sha256'])
            self.assertEqual(workload.digest(temp), expected)
            self.assertEqual(workload.digest(source), expected)
        self.assertEqual(collection(), text)
