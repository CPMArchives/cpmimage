# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile the two remaining December queues against frozen local inputs."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import tempfile

from assemble_kraemer_master import COMPARISON, INPUTS, REPORT, SOURCE, checked
from compare_kraemer_catalogue import (ROOT, canonical, catalogue, consistency, differences,
                                      geometry, master_sources, records, write_csv)
from reconcile_kraemer_peers import historical, secondary
from review_kraemer_conflicts import SNAPSHOT
from imd_inspection import decode_imd

# The alias target must contain the named historical record itself. A SEE
# destination or another definition with the same RAW layout is insufficient.
LINKS = {'JET1': '22disk-cal1', 'JET2': '22disk-jet2', 'TRSE': '22disk-haz2'}
# Each comment is scoped to this immutable source/master pair. No change
# to a machine, container, executable definition or verification record.
NOTES = {
    'ALL1': ('all1', 'reservation', 'SOFS 1 and the 512-byte export offset differ from one 4096-byte master track. Check the directory start on an original.'),
    'CDC1': ('cdc-110', 'capture', 'The CDC-110 Viking images support DSM 607 and IDs 0–15. The older record gives 608. cd110sys lacks sector 11 at cylinder 30, head 1.'),
    'EAG2': ('eagle-iii-dsqd', 'capture', 'EAGLE order and skew 2 fit eagliii. Preserve side-major order and read-only recovery pending interpretation of directory slot 2.'),
    'P110': ('p112-old', 'partial', 'The older SBC export agrees on one boot track and 128 directory entries. Confirm physical interleave 2 and head labels on a capture.'),
    'P112': ('p112', 'allocation', 'The 2005 Z-System disks use F000 for 256 entries after two tracks. The source uses C000 as on the 1996 disk with 128 entries after one track. Use p112 for the 2005 RAW images.'),
    'TRSF': ('trsf', 'reservation', 'Aton reserves 16384 bytes here versus the 11520-byte capture prefix. The primary requires 609 blocks where 608 fit.'),
    'TRSQ': ('trsq', 'identifier', 'The 40-cylinder two-sided layout resembles trsp. Bare trsq is 80 cylinders, one side. Check recorded heads.'),
    'TRSU': ('trsu', 'identifier', 'The two-sided EAGLE layout resembles trst. Bare trsu is single-sided. Resolve 220 versus 240 blocks.'),
    'TRSE': ('trse', 'exact link', 'The uniform Aton layout matches 22disk-haz2. Preserve the separate 11520-byte prefix on bare trse.'),
}
RAW_NOTES = {
    'BON2': ('22disk-bon3', 'BON2 has 40 cylinders and two sides versus 80 single-sided tracks in BON3. The tested bw14 has 64 directory entries versus 128 here.'),
    'BEE5': ('22disk-cro7', 'Sector numbering and SKIP differ. Check the Beehive head labels and skew separately.'),
    'TAT1': ('22disk-tel5', 'EAGLE traversal and recorded IDs differ from TEL5. Check both heads on a Tatung capture.'),
    'AVA1': ('avatar-tc1', 'The boot bytes require side 0 first. All side 1 tracks on avtr-tc1 are identical. Check OUTBACK with a populated second side.'),
    'DEC2': ('dec_pro', 'Rainbow samples contain DSM 194 versus 195 in the source. FlashFloppy gives 256-byte sectors where the primary specifies 512.'),
    'RML1': ('rm-sd', 'rml22c56 contains DSM 73 versus 74 in the source. Repeated IDs require inspection before normalization.'),
    'NEC6': ('22disk-ins1', 'Formatting interleave 3 is unspecified in INS1. The older NEC6 also used DSM 151 versus 155. Check a capture.'),
    'SOR2': ('22disk-nec3', 'NEC3 specifies formatting interleave 6. SOR2 leaves it unspecified. Check physical sector order.'),
    'TRSX': ('trsw', 'The 3.5-inch system description fits trsw. TRSM has matching parameters but describes 5.25-inch data media. Confirm recorded IDs.'),
    'WAL1': ('22disk-ins1', 'WAL1 uses 80 cylinders on one side. INS1 uses 40 cylinders on two sides.'),
    'FEA1': ('cpm86-144feat', 'CYLINDERS requires OUTBACK. Matching the RAW geometry and ibm1440 preset does not establish traversal.'),
    'COLA': ('22disk-zor1', 'COLUMBIA and complemented data need separate handling. The older COLA says CYLINDERS. Check recorded addresses.'),
    'IMSB': ('22disk-sie4', 'The source lacks a primary 22DISK record. Obtain the original layout before linking.'),
    'ZENB': ('22disk-zen2', 'The half-drive record specifies 156 blocks versus 316 in the export. Check its allocation boundary.'),
}


# A populated example or an on-disk parameter table can distinguish these
# hypotheses. Alternatives in one row are requests for ONE example.
REQUESTS = [
    ('First', 'ALL1', 'Allen-Bradley Advisor+', 'System disk with track zero intact', 'Does the directory start at 512 or 4096 bytes?'),
    ('First', 'P112', 'P112 CP/M', 'Bootable 1.44 MB disk, preferably with over 128 directory entries', 'Do two or four allocation blocks belong to the directory?'),
    ('First', 'AVA1', 'Avatar TC1', 'Files extending well into side 1, preferably with one known file', 'Does side 1 run inward or back toward cylinder zero? Our sample repeats one track throughout side 1.'),
    ('First', 'COLA', 'Columbia Commander 964', 'Original IMD or TD0 with recorded addresses on both heads', 'Are tracks numbered continuously across heads? Check complementation and the allocation limit.'),
    ('First', 'HCL1 JCI1 MC1 NDR1', 'HCL System 2 or a related system', 'One system disk with a BIOS parameter block or files near the end', 'Does the format address 389 or 390 blocks?'),
    ('First', 'COI1 DOM1 ESP1', 'Coin, Domino or Esprit DBS 16', 'One two-sided system disk with recorded head IDs and files on side 1', 'Check the repeated head label, EAGLE order and 393 versus 392 blocks.'),
    ('Follow-up', 'CRO7', 'Cromemco CP/M', 'Double-sided 5.25-inch image, 10 sectors of 512 bytes on data tracks', 'How does the initial single-density track relate to the two reserved tracks?'),
    ('Follow-up', 'TRSF', 'TRS-80 Aton CP/M', 'Double-sided 8-inch system disk including track zero', 'Check the 11520 versus 16384 byte prefix and the final block.'),
    ('Follow-up', 'BIG4', 'Big Board SWP', '8-inch IMD preserving recorded head maps and mode', 'Does the single side carry head label 18? What data rate is recorded?'),
    ('Follow-up', 'IMSB', 'IMS 5000', 'Original 8-inch IMD or TD0 and any controller notes', 'Can we recover the missing primary geometry and recorded IDs?'),
    ('Follow-up', 'BON2', 'Bondwell 14', 'System disk known to use 128 directory entries', 'Does this variant differ from the 64-entry bw14 sample?'),
    ('Follow-up', 'RML1', 'Research Machines 380Z', 'Clean 16-sector FM capture with system tracks', 'Check the allocation limit without the repeated IDs in our copy.'),
    ('Follow-up', 'MIC7 FG1', 'Michels and Kleberhoff or F & G', 'One original two-sided image before byte inversion', 'Test complemented data and EAGLE traversal together.'),
    ('Follow-up', 'TRSU', 'TRS-80 Montezuma Super Data 440K', 'Two-sided 40-cylinder image with files near the end', 'Check EAGLE order and the 220 versus 240 block boundary.'),
]


SECONDARY_ISSUES = {
    'ACT3': 'FlashFloppy heading says ACT1',
    'AMI2': 'Malformed FlashFloppy heading and different interleave from MAG1',
    'IMSB': 'Incomplete device exports',
    'DEC2': 'FlashFloppy bps=256, primary=512',
}


def names(value):
    return value.split(', ') if value else []


def uncertain(code, row, p, blocks, exported, native, past, extensions):
    if code in LINKS:
        target = LINKS[code]
        primary = dict(master_sources(blocks[target]))[code]
        expected = ['sides = alt'] if code.startswith('JET') else []
        if (extensions != expected or (expected and p['order'] != 'SIDES')
                or canonical(p) != canonical(primary) or past != p or consistency(p, exported)
                or target not in names(row['Same primary parameters']) or native(blocks[target]) != exported):
            raise ValueError('Insufficient evidence for ' + code)
        message = (NOTES[code][2] if code == 'TRSE' else
                   'Jet-80 sides = alt agrees with ORDER SIDES. The secondary exports count side tracks as cylinders.')
        return target, 'exact link', message
    if p['skip'] or code in ('BIG3', 'BIG4'):
        target = '22disk-' + code.lower()
        if (past != p or dict(master_sources(blocks[target]))[code] != p
                or native(blocks[target]) != exported):
            raise ValueError('Partial match changed for ' + code)
    if p['skip']:
        return (target, 'SKIP',
                f"Both catalogues agree on the primary and RAW fields. Check how SKIP affects the initial track and OFS {p['OFS']} on the original.")
    if code in ('BIG3', 'BIG4'):
        head = p['side1']['head']
        return (target, 'rate',
                f"Recorded head {head}. Resolve datarate ED against HIGH and the 500 kbps export. Keep BIG3 and BIG4 distinct.")
    return NOTES[code]


def raw_decision(code, row):
    if 'DSM gives' in row['Source checks']:
        return 'allocation'
    if code in ('NEC6', 'SOR2'):
        return 'interleave'
    if code in ('IMSB', 'TRSX'):
        return 'incomplete evidence'
    return 'physical layout'


def peer_check(code, ref, primary, source, exports, past, older):
    """Identify historical synonyms within Larry's source, independently of Workbench."""
    peers = sorted(k for k, other in source.items()
                   if k != code and primary and canonical(other) == canonical(primary))
    if not peers:
        return '', ''
    if ref in peers and past == primary and historical(older, ref)[0] == primary:
        if exports[code] and exports[code] == exports[ref]:
            return ', '.join(peers), 'Shared research record with ' + ref
        return ', '.join(peers), 'Check secondary exports against ' + ref
    return ', '.join(peers), 'No confirmed older SEE link'


def physical_delta(p, block):
    if not p:
        return 'No source primary'
    variants = list(master_sources(block))
    if not variants:
        return 'No complete master primary'
    details = []
    for name, params in variants:
        delta = differences(canonical(p), canonical(params))
        changes = []
        for key, (left, right) in delta.items():
            if key.startswith('side') and key != 'sides':
                changes.append(key + ' head or ID list')
            else:
                changes.append(f'{key} {left} → {right}')
        if not changes:
            raise ValueError('RAW-only row has an exact primary match')
        details.append(name + ' (' + ', '.join(changes) + ')')
    return ' | '.join(details)


def evidence(root, targets, source):
    """Reuse saved file checks. Probe only the disputed DPBs and track orders."""
    associations = json.loads((ROOT/'fixtures/diskdefs-associations.json').read_bytes())['associations']
    report = ROOT/'docs/validation/v2.4-recognition/eagle-reading-layouts-2026-12-05.json'
    eagle = next(d for d in json.loads(report.read_bytes())['disks'] if d['name'] == 'eagliii')
    rows = []
    for name in sorted(targets):
        for item in associations.get(name, []):
            path = root/item['collection_path']
            label = item['verification_path']
            proof = json.loads(checked(root/label, item['verification_sha256'])) if label else None
            hashes = {s['container']: s['sha256'] for s in proof['sources']} if proof else {}
            if (proof and (proof['name'] != item['disk'] or proof['format'] != name
                           or hashes['td0'] != item['td0_sha256'])):
                raise ValueError('Saved evidence mismatch for ' + item['disk'])
            hashes['td0'] = item['td0_sha256']
            rows.append(probe(path, name, hashes, label or 'Inventory only', item.get('verification_sha256', ''),
                              proof, source))
    if eagle['format'] != 'eagle-iii-dsqd' or eagle['track_order'] != 'side_major':
        raise ValueError('Eagle evidence changed')
    rows.append(probe(root/'_UNVERIFIED/eagliii/eagliii.td0', eagle['format'], eagle['source_sha256'],
                      report.relative_to(ROOT).as_posix(), sha256(report.read_bytes()).hexdigest(), eagle, source))
    return rows


def probe(path, name, expected, label, proof_hash, proof, source):
    data = {k: path.with_suffix('.'+k).read_bytes() for k in ('td0', 'imd', 'raw')}
    hashes = {k: sha256(v).hexdigest() for k, v in data.items()}
    if not expected.items() <= hashes.items():
        raise ValueError('Image changed for ' + path.stem)
    inv = decode_imd(data['imd'])
    tracks = sorted(inv['tracks'], key=lambda t: (t['cylinder'], t['head']))
    code = {'cdc-110':'CDC1', 'eagle-iii-dsqd':'EAG2', 'avatar-tc1':'AVA1',
            'rm-sd':'RML1', 'dec_pro':'DEC2'}.get(name)
    message, offsets, signature = '', [], b''
    if code:
        p = source[code]
        maximum = {'RML1':73, 'DEC2':194}.get(code, p['DSM'])
        cks = 16 if code == 'AVA1' else (p['DRM']+1)//4
        signature = struct.pack('<HBBBHHBBHH', p['sectors']*p['size']//128, p['BSH'], p['BLM'],
                                p['EXM'], maximum, p['DRM'], p['AL0'], p['AL1'], cks, p['OFS'])
        offsets = [m.start() for m in re.finditer(re.escape(signature), data['raw'])]
        if code == 'DEC2' and offsets and not any(t['size'] == 512 for t in tracks):
            raise ValueError('Check Rainbow sector size')
        if code != 'DEC2' and not offsets:
            raise ValueError('Missing parameter block for ' + path.stem)
        message = f'DSM {maximum} probe'
        if code in ('AVA1','EAG2','CDC1'):
            message = check_tracks(path.stem, tracks, data['raw'], proof, p)
    return [name, path.stem, *hashes.values(), label, proof_hash, len(tracks), inv['sector_count'],
            ' '.join(inv['reasons']), code, signature.hex(), ', '.join(map(str, offsets)), message]


def check_tracks(disk, tracks, raw, proof, p):
    parts = []
    if [(t['cylinder'], t['head']) for t in tracks] != [(c,h) for c in range(p['cylinders']) for h in range(2)]:
        raise ValueError('Unexpected track inventory for ' + disk)
    for t in tracks:
        c, h = t['cylinder'], t['head']
        ids = sorted(p[f'side{h+1}']['sectors'])
        if disk == 'cd110sys' and (c,h) == (30,1):
            ids.remove(11)
        sectors = sorted(t['sectors'], key=lambda s:s['id'])
        if (t['mode'] != {'HIGH':3, 'LOW':5}[p['rate']] or t['size'] != p['size']
                or [s['id'] for s in sectors] != ids
                or any(s['cylinder'] != c or s['head'] != p[f'side{h+1}']['head']
                       or s['code'] not in (1,2) for s in sectors)):
            raise ValueError('Unexpected sector evidence for ' + disk)
        parts.append(b''.join(s['payload'] for s in sectors))
    if b''.join(parts) != raw:
        raise ValueError('Check stored RAW order for ' + disk)
    if disk == 'cd110sys':
        return 'Missing cylinder 30 head 1 ID 11. Intact files only.'
    orders = {'ALT': parts, 'OUTOUT': parts[::2]+parts[1::2], 'OUTBACK': parts[::2]+parts[::-2]}
    boot = proof['boot']
    compatible = [k for k,v in orders.items() if sha256(b''.join(v)[:boot['bytes']]).hexdigest() == boot['sha256']]
    if disk == 'avtr-tc1' and (len(set(parts[1::2])) != 1 or compatible != ['OUTOUT','OUTBACK']):
        raise ValueError('Avatar traversal needs reassessment')
    if {'SIDES':'ALT', 'EAGLE':'OUTOUT', 'CYLINDERS':'OUTBACK'}[p['order']] not in compatible:
        raise ValueError('Boot mismatch for ' + disk)
    return 'Saved boot matches ' + ', '.join(compatible)


def review(root, helper, output):
    archive = root/'_SUPPORT/diskdefs-sources'
    originals = archive/'2026-12-14-kraemer/originals'
    blocks = catalogue.definitions(checked(archive/'2026-12-14-peers/diskdefs-master', SNAPSHOT))
    text = checked(originals/SOURCE, INPUTS[SOURCE]).replace('\r\n','\n')
    older = checked(originals/'diskdefs.22disk', INPUTS['diskdefs.22disk'])
    original = list(csv.DictReader(checked(REPORT/'comparison.csv', COMPARISON).splitlines()))
    rows = [r for queue in ('review','raw_only') for r in original if r['Decision'] == queue]
    headings = list(records(text))
    source = {k:p for k,_,_,p,*_ in headings}
    sections = {r[0]: r for r in headings}
    priority = {c: rank for rank, group, *_ in REQUESTS for c in group.split()}
    queue = {r['Source ID'] for r in rows}
    if not priority.keys() <= queue or len(priority) != sum(len(r[1].split()) for r in REQUESTS):
        raise ValueError('Image requests must reference distinct IDs from this review')
    lines = text.splitlines()
    exports = {}
    for i, (code, _, line, _, block, *_) in enumerate(headings):
        if code not in queue:
            continue
        end = headings[i+1][2]-1 if i+1 < len(headings) else len(lines)
        try:
            exports[code] = (block.splitlines()[1:], *secondary(lines[line-1:end], code))
        except ValueError:
            # Missing, malformed or misnamed secondary sections stay unresolved.
            if code not in ('ACT3','AMI2','IMSB'):
                raise
            exports[code] = None
    notes, raw_notes = {}, defaultdict(list)
    def entry(name):
        return notes.setdefault(name, dict(definition_sha256=catalogue.digest(blocks[name]), aliases=[], notes=[]))
    findings, pairs, targets = [], [], set()
    with tempfile.TemporaryDirectory() as tmp:
        cache = {}
        def native(block):
            if block not in cache:
                g, errors = geometry(block, helper, Path(tmp))
                if errors:
                    raise ValueError(errors)
                cache[block] = g
            return cache[block]
        for row in rows:
            code = row['Source ID']
            _, title, line, p, block, extra, warnings = sections[code]
            if line != int(row['Line']) or title != row['Description'] or extra:
                raise ValueError('Stale source row ' + code)
            pattern = r'^[ \t]*(?:secbase|sides|datarate|fm)\b[^\n]*\n'
            extensions = [x.strip() for x in re.findall(pattern, block, re.M)]
            exported = native(re.sub(pattern, '', block, flags=re.M))
            candidates = names(row['Same RAW parameters'])
            if any(native(blocks[n]) != exported for n in candidates):
                raise ValueError('RAW geometry changed for ' + code)
            # ALL1 explicitly uses SOFS. Do not turn a sector into a track.
            if code == 'ALL1':
                if p.get('SOFS') != 1 or '# Boot: bootsec=1;' not in older.split('source ID ALL1\n',1)[1].split('# Index ',1)[0]:
                    raise ValueError('ALL1 sector reservation changed')
                past, ref, location, history = None, '', '', 'SOFS 1'
            else:
                past, ref, location = historical(older, code)
                history = 'Absent' if not past else (', '.join(differences(canonical(past),canonical(p))) or 'Same')
            peers = shared = ''
            if row['Decision'] == 'review':
                target, decision, message = uncertain(code, row, p, blocks, exported, native, past, extensions)
                if code in LINKS:
                    entry(target)['aliases'].append(code)
                if code == 'TRSE':
                    entry('trse')['notes'].append('Kraemer TRSE — ' + message)
                entry(target)['notes'].append(f'Kraemer {code} — {message}')
                targets.add(target)
            else:
                decision = raw_decision(code, row)
                peers, shared = peer_check(code, ref, p, source, exports, past, older)
                target = ''
                for name in candidates:
                    delta = physical_delta(p, blocks[name])
                    pairs.append([code, name, delta, catalogue.digest(blocks[name])])
                    targets.add(name)
                    raw_notes[name].append(code)
                message = row['Source checks']
                if code in RAW_NOTES:
                    focus, message = RAW_NOTES[code]
                    if focus not in candidates:
                        raise ValueError('Unexpected target for ' + code)
                    entry(focus)['notes'].append(f'RAW comparison only, Kraemer {code} — {message}')
            if code in SECONDARY_ISSUES:
                warnings = warnings + [SECONDARY_ISSUES[code]]
            findings.append([code, priority.get(code, ''), line, title, row['Decision'], decision, target, message,
                             row['Same RAW parameters'], row['Same primary parameters'], row['Source checks'],
                             ' | '.join(warnings), location, history, ref, peers, shared])
    for name, codes in raw_notes.items():
        remaining = [c for c in codes if c not in RAW_NOTES or RAW_NOTES[c][0] != name]
        if remaining:
            entry(name)['notes'].append('Kraemer ' + ', '.join(remaining) +
                                        ' — RAW parameters agree. Physical equivalence remains unconfirmed.')
    images = evidence(root, targets, source)
    if len(findings) != 68 or len(pairs) != 84:
        raise ValueError('Incomplete review')
    output.mkdir(parents=True, exist_ok=False)
    write_csv(output/'image-requests.csv', ['Priority','Alternative IDs (one sample)','Machine','Useful sample','Question'], REQUESTS)
    write_csv(output/'matches.csv', ['ID','Image request','Line','Description','Original queue','Decision','Reviewed entry',
              'Finding','RAW candidates','Primary matches','Original checks','Secondary warnings','Older line',
              'Older primary differences','Older SEE','Source peers','Peer assessment'], findings)
    write_csv(output/'raw-pairs.csv', ['ID','Workbench','Physical differences (Kraemer → Workbench)','Definition SHA-256'], pairs)
    write_csv(output/'match-images.csv', ['Workbench','Disk','TD0 SHA-256','IMD SHA-256','RAW SHA-256',
              'Saved evidence','Evidence SHA-256','Tracks','Sectors','IMD observations','Probe ID',
              'Probe hex','RAW byte offsets','Observation'], images)
    overlay = dict(schema_version=1, source_sha256=INPUTS[SOURCE], master_sha256=SNAPSHOT,
                   comparison_sha256=COMPARISON, entries=notes)
    (output/'diskdefs-kraemer-matches.json').write_bytes((json.dumps(overlay,indent=2,sort_keys=True)+'\n').encode())
    print(Counter((r[4], r[5]) for r in findings), len(images), 'images')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collection', required=True, type=Path)
    parser.add_argument('--helper', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    review(args.collection, args.helper.resolve(), args.output)
