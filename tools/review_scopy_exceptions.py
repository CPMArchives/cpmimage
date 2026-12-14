# SPDX-License-Identifier: GPL-3.0-or-later
"""Review the frozen 80 SCopy exceptions and census the 661-entry RAW projections."""
import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile

from assemble_kraemer_master import checked
from assemble_scopy_master import COMPARISON, RESEARCH, render
from compare_kraemer_catalogue import catalogue, geometry, write_csv
from reconcile_scopy import ZIP, decode, project, worksheet
from container_mapping import PhysicalMapping, side_track_orders

MASTER = 'd5a52aa641e9b20fa10886971314e6b1942a854334b0b467afcda597e6d4991c'
META = 'd27b1220a80369e61abe085ea81f3b4f39c6ad77858e2cabda604db65a89c270'
# Pin the supporting notes quoted in the manual comparisons.
SUPPLEMENTS = {
    'Oettle&Reichler.txt': '954d391ccc37f9a49b49aab813e828831968b41a3151c564ec44d0f017685d38',
    'formate.txt': '15cf8b87ed497b239fd8c97e913aa75c7422f390228b7db2ac1238976df667d9',
    'Definition': 'b785418b631cb6f51fdede41b1422cb01c0cf38e587545bce55c42cce226b948',
    'Definition1': 'cd8ff9665d7466db78dcf7a0bdeee8fd03cc2414354aecfa58d14b4efe4e763d',
}
FIRST = {
    'PC8000': 'Oettle & Reichler Format 1 (Robert_99 if available). Does the BIOS give DSM 193 or 194?',
    'JK82': 'JK82 fast, 80 cylinders. Does the BIOS give DSM 393 or 394? Please identify the drive size.',
    'SANCO2': 'Ibex 7102/2. Need the BIOS block size, extent mask and DSM to settle the 257-block claim.',
    'TEXASS': 'Alphatronic P2 TexAss. Locate the directory after one or two tracks and check for 256 entries.',
    'TRS-M3': 'Model III FEC CP/M. Need the boot track sizes, reserved area and final usable block.',
    'SHARP2': '40-cylinder EOS. Preserve head IDs, density changes and both sector lists. Need DSM and translation table.',
    'CANON': 'AS-100. Check CP/M version, directory offset and odd/even order with known data from both sides.',
    'PROF80-6': 'Format 6. Does side two start with even IDs? A file spanning both sides or a BIOS table would help.',
}
NOTES = {
    'PC8000': 'Oettle&Reichler.txt OR01 and XDPB1 support DSM 194 for Format 1. Identity with PC8000 remains open.',
    'JK82': 'DISK-MANAGER 026 gives DSM 394 and a matching combined sequence. Check the media size.',
    'TEXASS': 'DSM 151 would match DS2069 parameters. P2 and DISK-MANAGER 005 have a smaller directory.',
    'TRS-M3': '166.5 KiB available. DSM 165 would fit whole blocks under this reservation.',
    'SANCO2': 'DSM 255 would fit byte pointers. A larger block size would change the DPB.',
    'SHARP2': 'DISK-MANAGER 066 suggests odd then even IDs and changing density. DSM differs by one.',
    'CANON': 'CAN1 test notes disagree on capacity and offset. DISK-MANAGER 013 has a conflicting sector count.',
    'PROF80-6': 'Kraemer ECH1 differs on the second side sequence.',
    'PEP1': 'DISK-MANAGER 058 corroborates the DPB and sequence. Confirm side order.',
    'TYCOM': 'OFFS is 42 sectors (21504 bytes). Check CP/M-86 directory handling.',
    'NCR2': 'Local dm5-cpm is 40 cylinders of 8 x 512 per side. Seek the 80-cylinder variant.',
    'HP125-SS': 'Despite the SS suffix the worksheet specifies two sides. Check both.',
    'DOLCH': 'Atlas MP/M II in title. Confirm directory semantics separately.',
}


def allocation(p):
    unit = 128 << p['BSH']
    free = (p['cylinders']*p['sides']*p['sectors'] - p['reserved']) * p['size']
    full, tail = divmod(free, unit)
    given = p['DSM'] + 1
    mask = (p['AL0'] << 8) | p['AL1']
    reserved = bin(mask).count('1')
    minimum = ((p['DRM']+1)*32 + unit-1)//unit
    if not minimum <= reserved <= min(16, given) or mask != 65536 - (1 << (16-reserved)):
        raise ValueError('Invalid allocation mask')
    if given > full:
        result = 'over capacity'
    elif p['EXM']+1 != unit // (1024 if given <= 256 else 2048):
        result = 'extent conflict'
    elif given == full:
        result = 'fits'
    elif given == 256:
        result = 'possible byte pointer limit'
    elif given == full-1:
        result = 'one block short'
    else:
        result = 'other unused blocks'
    return result, full, tail, minimum, reserved


def trial(p, cells, raw, reserved, helper, directory):
    """Test a conditional projection in memory. Never activate or export the diskdef."""
    n = p['sectors']
    sides = [p[f'side{i+1}']['sectors'] for i in range(p['sides'])]
    order = p['order']
    addresses = [(c, h) for c in range(p['cylinders']) for h in range(p['sides'])]
    if p['sides'] == 2:
        traversal = {'EAGLE': 'side_major', 'CYLINDERS': 'outback',
                     'SIDES': 'alternating', 'WRAP': 'alternating'}[order]
        addresses = dict(side_track_orders(addresses, include_outback=True))[traversal]
    if order == 'WRAP':
        # Test only the union, never infer an actual WRAP traversal from coverage.
        if sorted(sides[0]+sides[1]) != list(range(1, 2*n+1)):
            raise ValueError('Incomplete WRAP pair')
        return 'paired ID coverage only'
    if not raw:
        # Put each side into logical sector order in the map. Avoid a second skew.
        if any(sorted(ids) != list(range(1, n+1)) for ids in sides):
            raise ValueError('Unexpected sector IDs')
        raw, issues = project(dict(p, side2=p['side1']), cells[2])
        if issues or not raw:
            raise ValueError('Unexpected asymmetric projection')
        raw['skew_table'] = list(range(n))
        slots = sides
    else:
        slots = [sorted(ids) for ids in sides]
    raw = dict(raw, directory_blocks=reserved)
    # Addresses are physical locations, independent of the recorded ID labels.
    mode = {'MFM': 3, 'FM': 0}[p['encoding']] + {'LOW': 2, 'HIGH': 0}[p['rate']]
    profile = dict(track_order=addresses, complement_data=p['complement'],
                   default=dict(mode=mode, size=p['size'], sectors=slots[0]),
                   tracks={f'{c}/{h}': dict(sectors=slots[h]) for c, h in addresses if slots[h] != slots[0]})
    mapping = PhysicalMapping.from_profile(profile, raw)
    for track in mapping.tracks:
        if [track.sectors[i] for i in raw['skew_table']] != sides[track.head]:
            raise ValueError('Double or missing skew')
    sample = bytes(range(256))
    if mapping.interpret_payload(sample) != (sample[::-1] if p['complement'] else sample):
        raise ValueError('Wrong payload polarity')
    if allocation(p)[0] != 'fits' or 'track_offset' in p or not cells[27].endswith('T'):
        return 'mapping only'
    _, text = render('test', cells, {'row': 0, 'row_sha256': '', 'peers': ''}, p, raw)
    actual, errors = geometry(text, helper, directory)
    if errors or actual != raw:
        raise ValueError(f'Projection mismatch for {cells[0]} {errors} {actual} {raw}')
    return 'mapping and CP/M 2.2 arithmetic'


def review(archives, helper, directory):
    source = archives/'2026-12-14-scopy'
    original = archives/'2026-12-14-german/originals'
    for filename, digest in SUPPLEMENTS.items():
        if sha256((original/filename).read_bytes()).hexdigest() != digest:
            raise ValueError('Review supplementary evidence again for ' + filename)
    worksheet_rows = worksheet(original/ZIP)
    saved = json.loads(checked(source/'research.json', RESEARCH))['entries']
    comparison = csv.DictReader(io.StringIO(checked(source/'comparison.csv', COMPARISON)))
    report, requests = [], []
    for d in comparison:
        if d['decision'] != 'unmatched' or not d['issues']:
            continue
        code = d['SCopy']
        line, row = worksheet_rows[code]
        p = decode(row)
        raw, issues = project(p, row[2])
        digest = sha256(json.dumps(row, ensure_ascii=False).encode()).hexdigest()
        if (line != int(d['row']) or digest != d['row_sha256'] or p != saved[code]['primary']
                or raw != saved[code]['conditional_raw'] or saved[code]['executable']
                or ' | '.join(issues) != d['issues']):
            raise ValueError('Stale comparison for ' + code)
        result, full, tail, minimum, reserved = allocation(p)
        units = 128 << p['BSH']
        if [float(v.replace(',', '.'))*1024 for v in row[30:33]] != [
                units, reserved*units, (p['DSM']+1-reserved)*units]:
            raise ValueError('Worksheet totals disagree for ' + code)
        check = trial(p, row, raw, reserved, helper, directory)
        order = {'EAGLE': 'OUTOUT', 'CYLINDERS': 'OUTBACK', 'SIDES': 'ALT',
                 'single': 'single', 'WRAP': 'WRAP unresolved'}[p['order']]
        heads = [p[f'side{i+1}']['head'] for i in range(p['sides'])]
        questions = []
        if p['order'] == 'WRAP':
            questions.append('Need both head maps and BIOS sector translation.')
        if 'track_offset' in p or heads != list(range(p['sides'])):
            questions.append('Preserve recorded cylinder and head IDs on every track.')
        if 'Check OS variant' in issues or code == 'DOLCH':
            questions.append('Identify OS version and directory conventions.')
        if result != 'fits':
            questions.append(f'Check the BIOS limit of {p["DSM"]+1} blocks (DSM {p["DSM"]}) '
                             f'against {full} whole blocks after {row[27]}.')
        if reserved > minimum:
            questions.append(f'Check whether the BIOS reserves {reserved} blocks for a directory needing {minimum}.')
        if order in ('OUTOUT', 'OUTBACK'):
            if p['reserved'] >= p['cylinders']*p['sectors']:
                questions.append('Check for a directory two tracks into side two. Preserve both sides.')
            else:
                questions.append(f'Check {order} with known file bytes on side two.')
        if p['complement']:
            questions.append('Check inversion against a known file and original unconverted bytes.')
        if code not in FIRST and not questions:
            raise ValueError('Missing follow-up for ' + code)
        priority = 'first' if code in FIRST else 'follow-up' if result == 'fits' or len(questions)>1 else 'DPB first'
        media = f"{row[6]} {row[10]} cylinders x {row[11]} x {row[13]} x {row[14]}"
        requests.append([priority, code, row[2], media, FIRST.get(code) or ' '.join(questions)])
        report.append([code, line, row[2], priority, result, p['DSM']+1, full, tail, minimum, reserved,
                       order, row[27], '/'.join(map(str, heads)), check, NOTES.get(code, ''),
                       ' '.join(questions), d['issues'], digest])
    if len({r[0] for r in report}) != 80 or len(report) != 80 or not FIRST.keys() <= {r[0] for r in report}:
        raise ValueError('Unexpected exception set')
    requests.sort(key=lambda r: (['first', 'follow-up', 'DPB first'].index(r[0]), r[1]))
    return report, requests


def census(archives, helper, directory):
    result = archives/'2026-12-14-scopy-import/result'
    blocks = catalogue.definitions(checked(result/'diskdefs-master', MASTER))
    metadata = json.loads(checked(result/'diskdefs-provenance.json', META))['entries']
    groups = defaultdict(list)
    for name, block in blocks.items():
        if metadata[name]['definition_sha256'] != catalogue.digest(block):
            raise ValueError('Stale metadata')
        raw, problems = geometry(block, helper, directory)
        key = sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest() if raw else ''
        groups[key].append([name, metadata[name]['executable'], metadata[name]['status'], ' | '.join(problems)])
    for key, entries in sorted(groups.items()):
        for row in entries:
            yield [key, len(entries) if key else '', *row]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('archives', 'helper', 'output'):
        parser.add_argument('--'+name, required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        report, requests = review(args.archives, args.helper.resolve(), Path(temp))
        groups = list(census(args.archives, args.helper.resolve(), Path(temp)))
    args.output.mkdir(parents=True, exist_ok=False)
    write_csv(args.output/'review.csv', ['SCopy', 'Row', 'Description', 'Priority', 'Allocation',
              'Declared blocks', 'Whole blocks', 'Tail bytes', 'Minimum directory blocks', 'Reserved blocks',
              'Traversal', 'OFFS', 'Head labels', 'Structural test', 'Evidence', 'Open checks',
              'Original findings', 'Row SHA-256'], report)
    fields = ['SCopy', 'Description', 'Media', 'Evidence sought']
    write_csv(args.output/'image-requests.csv', ['Priority', *fields], requests)
    write_csv(args.output/'larry-shortlist.csv', fields, [r[1:] for r in requests if r[0] == 'first'])
    write_csv(args.output/'raw-groups.csv', ['RAW SHA-256', 'Group size', 'Workbench', 'Executable',
              'Status', 'Excluded reason'], groups)


if __name__ == '__main__':
    main()
