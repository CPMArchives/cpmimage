# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit the original 69 conflicts against the peer snapshot and saved image evidence.

Use the local archive as input. Output is a new directory of reports and a
revision-bound overlay for the picker. No image or disk definition is edited.
"""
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

SNAPSHOT = '8f999e21d97bf13d1c7d5ef88d2d400f051a922b6152d8f57ce959453da8be5c'
# Prefer a documented source ID over a coincidentally identical layout.
EXACT = {
    'DIC1': ('22disk-dic1', 'Dictaphone 6000 with 128 directory entries and three reserved tracks.'),
    'DIC2': ('22disk-dic2', 'Dictaphone 6000 with 320 directory entries and six reserved tracks.'),
    'TRS5': ('22disk-com8', 'Uniform 77-track layout. Keep the mixed 11,520-byte prefix scoped to trs5 captures.'),
    'TRSI': ('22disk-trs9', 'Single-sided Montezuma 170K. The bare trsi identifier describes a double-sided system disk.'),
    'TRSO': ('22disk-trsd', 'Montezuma 800K data disk. The bare trso identifier describes a 190K system disk.'),
}
VARIANTS = {
    'ATR3': 'ATR2 uses alternate sides and four reserved tracks. ATR3 specifies EAGLE and two, with a capacity discrepancy.',
    'SPE2': 'Older SPE2 index 378 describes Spectravideo. Index 379 is Sperry, now SPE3. Keep the two machines separate.',
    'ALS1': '61kcpm3b has an 11,520-byte mixed prefix. ALS1 assumes 16,384 bytes and its block count needs review.',
    'MUL1': 'mic504_1 uses 80 combined tracks with two reserved. MUL1 specifies 160 side tracks and its DSM implies 357 blocks where 351 fit.',
    'NCR1': 'dm5-cpm uses a 64-entry directory in a side-major view. NCR1 specifies 128. Check a second image.',
    'OTR1': 'oattache uses a 76-track view. OTR1 specifies 80 tracks and a different capacity. Check the recorded boundary.',
}
# Historical catalogue labels can indicate a related RAW layout without
# documenting the recorded head labels or which side is traversed first.
TRS = {
    'TRSG': 'Pickles & Trout on 8-inch media differs from the Montezuma 170K disk called trsg.',
    'TRSH': 'Montezuma 256-byte system layout with EAGLE order. Bare trsh uses 512-byte data sectors.',
    'TRSJ': 'trsh', 'TRSK': 'trsj', 'TRSL': 'trsk', 'TRSM': 'trsl', 'TRSN': 'trsm',
    'TRSP': 'trso', 'TRSR': 'trsq', 'TRSS': 'trsr', 'TRST': 'trss', 'TRSV': 'trsu', 'TRSW': 'trsv',
}
SCOPED = {
    'IBX2': 'The Sanyo mbc3000 files are all below 48 KiB. Check an IBEX 7301 file above 48 KiB against known bytes. Both settings can give the right length.',
    'OLI6': 'lcpm30c uses 256-byte logical units on 512-byte sectors.',
    'KAY1': 'kii-ssdd and kpii-old contain the F0 directory mask for four blocks.',
    'TEL4': 'Keep the TeleVideo capture-tail view separate from the generic layout.',
    'ZOR1': 'The zorba-dsdd capture definition reserves a combined track without adding trailing capacity.',
}


def inspect_images(root, names, sources, associations):
    prior = ROOT/'docs/validation/v2.4-candidates/qualification.json'
    batch = {item['name']: item for item in json.loads(prior.read_bytes())}
    # Search only the affected samples for specific, complete parameter
    # blocks. A byte occurrence alone never promotes a format to verified.
    probes = {'zen8': ('ZEN8', 0), 'kpii': ('KAY1', 0), 'trsg': ('TRSI', 1)}
    result, confirmed = [], set()
    for name in sorted(names):
        for item in associations.get(name, []):
            disk = item['disk']
            path = root/item['collection_path']
            td0 = sha256(path.read_bytes()).hexdigest()
            raw = path.with_suffix('.raw').read_bytes()
            digest = sha256(raw).hexdigest()
            if td0 != item['td0_sha256']:
                raise ValueError('Changed image ' + disk)
            proof, label, proof_hash = None, 'Inventory only', ''
            if item['verification_path']:
                label = item['verification_path']
                proof_hash = item['verification_sha256']
                proof = json.loads(checked(root/label, proof_hash))
            elif disk in batch:
                label = prior.relative_to(ROOT).as_posix()
                proof_hash = sha256(prior.read_bytes()).hexdigest()
                proof = batch[disk]
            if proof:
                by_container = {entry['container']: entry['sha256'] for entry in proof['sources']}
                if (proof['format'] != name or proof['name'] != disk or
                        by_container.get('td0') != td0 or by_container.get('raw') != digest):
                    raise ValueError('Mismatched image evidence for ' + disk)
            offsets, signature, source_id = [], b'', ''
            if name in probes:
                source_id, exm = probes[name]
                p = sources[source_id][1]
                size = p['sectors']*p['size']//128
                signature = struct.pack('<HBBBHHBBHH', size, p['BSH'], p['BLM'], exm, p['DSM'],
                                        p['DRM'], p['AL0'], p['AL1'], (p['DRM']+1)//4, p['OFS'])
                offsets = [match.start() for match in re.finditer(re.escape(signature), raw)]
                if offsets:
                    confirmed.add(disk)
            views = sorted({view['view']['kind'] for view in item.get('observed_views') or [] if view.get('view')})
            result.append([name, disk, item['collection_path'], td0, digest, len(raw), label, proof_hash,
                           proof['files'] if proof else '', ', '.join(views), source_id, signature.hex(),
                           ', '.join(map(str, offsets))])
    if not {'z100cpm', 'kii-ssdd', 'kpii-old', 'monte-22'} <= confirmed:
        raise ValueError('Missing supporting parameter bytes')
    return result


def projection(p, master, exported):
    """Explain discrepancies in the generated cpmtools fields for a shared primary layout."""
    changed = set(differences(master, exported))
    unknown = changed - {'extent_factor', 'directory_blocks', 'sectors_per_track', 'skew_table',
                         'offset', 'boot_sectors', 'tracks'}
    if unknown:
        raise ValueError('Unexpected projection fields: ' + str(sorted(unknown)))
    checks = consistency(p, master)
    if checks and not (p['skip'] and checks == ['Requires explicit layout or transform']):
        raise ValueError('Master needs individual review: ' + str(checks))
    notes = []
    if 'extent_factor' in changed:
        count = master['extent_factor']
        unit = 'extent' if count == 1 else 'extents'
        notes.append(f"EXM {p['EXM']} gives {count} logical {unit} per entry. The export gives {exported['extent_factor']}.")
    if 'directory_blocks' in changed:
        notes.append(f"Allocation mask {p['AL0']:02X}{p['AL1']:02X} reserves {master['directory_blocks']} "
                     f"blocks. The export reserves {exported['directory_blocks']}.")
    if 'sectors_per_track' in changed:
        def span(g):
            return g['offset'] + g['sector_size']*g['tracks']*g['sectors_per_track']
        def start(g):
            return g['offset'] + g['sector_size']*g['boot_sectors']
        if (span(master) != p['size']*p['sectors']*p['sides']*p['cylinders']
                or start(master) != start(exported) or span(exported) <= span(master)):
            raise ValueError('Unexpected flattened projection')
        notes.append(f"Both start data at byte {start(master)}. The combined-track export extends "
                     f"{span(exported)-span(master)} bytes beyond the primary geometry.")
        pattern = master['skew_table'] + [n+p['sectors'] for n in master['skew_table']]
        if pattern != exported['skew_table']:
            notes.append('Combining both sides also changes sector order.')
    elif 'skew_table' in changed:
        notes.append('The explicit master skew follows the recorded SIDE list. The exported scalar skew changes its order.')
    elif 'offset' in changed:
        notes.append(f"The primary reserves {p['OFS']*p['size']*p['sectors']} bytes. The export uses offset {exported['offset']}.")
    elif 'tracks' in changed:
        notes.append(f"The primary has {master['tracks']} side tracks. The export gives {exported['tracks']}.")
    if p['skip']:
        notes.append('The initial SKIP track still needs a capture check.')
    if not notes:
        raise ValueError('Unclassified projection difference')
    return ' '.join(notes)


def review(root, helper, output):
    archive = root/'_SUPPORT/diskdefs-sources'
    originals = archive/'2026-12-14-kraemer/originals'
    blocks = catalogue.definitions(checked(archive/'2026-12-14-peers/diskdefs-master', SNAPSHOT))
    source = checked(originals/SOURCE, INPUTS[SOURCE]).replace('\r\n', '\n')
    old = checked(originals/'diskdefs.22disk', INPUTS['diskdefs.22disk'])
    sources = {k: (title, p, text, line) for k, title, line, p, text, *_ in records(source)}
    # Index records individually. SPE2 occurs twice and some unrelated
    # disabled entries do not encode a conventional boot-track count.
    prior = re.split(r'(?=^# Index [0-9]+; source offset )', old, flags=re.M)[1:]
    associations = json.loads((ROOT/'fixtures/diskdefs-associations.json').read_bytes())['associations']
    ledger = json.loads((ROOT/'fixtures/diskdefs-kraemer.json').read_bytes())
    rows = [r for r in csv.DictReader(checked(REPORT/'comparison.csv', COMPARISON).splitlines())
            if r['Decision'] == 'conflict']
    reviews, results = {}, []
    references = defaultdict(list)
    for name, item in ledger['entries'].items():
        for code in item['investigate']:
            references[code].append(name)

    def note(name, code, message, alias=False):
        entry = reviews.setdefault(name, dict(definition_sha256=catalogue.digest(blocks[name]),
                                             aliases=[], reviewed=[], notes=[]))
        if alias:
            entry['aliases'].append(code)
        if name in references[code]:
            entry['reviewed'].append(code)
        entry['notes'].append(f'Kraemer {code} — {message}')

    with tempfile.TemporaryDirectory() as tmp:
        cache = {}
        def native(text):
            if text not in cache:
                g, errors = geometry(text, helper, Path(tmp))
                if errors:
                    raise ValueError(errors)
                cache[text] = g
            return cache[text]

        for row in rows:
            code = row['Source ID']
            title, p, text, line = sources[code]
            if int(row['Line']) != line or not references[code]:
                raise ValueError('Stale comparison for ' + code)
            # Project only for comparison. Physical extensions remain in the archive.
            exported = native(re.sub(r'^[ \t]*(?:secbase|sides|datarate|fm)\b[^\n]*\n', '', text, flags=re.M))
            matches = list(filter(None, row['Same primary parameters'].split(', ')))
            for name in matches:
                if not any(canonical(params) == canonical(p) for _, params in master_sources(blocks[name])):
                    raise ValueError('No primary match for ' + code)
            earlier = []
            for section in prior:
                if not section.partition('\n')[0].endswith('source ID ' + code):
                    continue
                (_, params), = master_sources(section)
                if canonical(params) == canonical(p):
                    earlier.append(int(section.split()[2].rstrip(';')))
            names = references[code]
            targets = []
            if code in EXACT:
                target, message = EXACT[code]
                if target not in matches or native(blocks[target]) != exported or row['Source checks']:
                    raise ValueError('Insufficient alias evidence for ' + code)
                decision = 'exact link'
                targets = [target]
                if row['Secondary cylinder warnings']:
                    message += ' The LibDsk and FlashFloppy exports count side tracks as cylinders.'
                note(target, code, message, alias=True)
            elif code in VARIANTS:
                decision = 'separate layout'
                message = VARIANTS[code]
                if code == 'SPE2' and (earlier != [378] or prior[378].splitlines()[0].split()[-1] != 'SPE2'
                        or dict(master_sources(prior[378]))['SPE2'] != sources['SPE3'][1]):
                    raise ValueError('Sperry and Spectravideo identifiers need review')
            elif code in TRS:
                decision = 'identifier collision'
                message = TRS[code]
                if message in blocks:
                    if native(blocks[message]) != exported:
                        raise ValueError('Unexpected RAW match for ' + code)
                    message = (f"RAW parameters match {message} while the bare {code.lower()} code describes "
                               "another layout. Verify physical ordering before linking.")
                if row['Source checks']:
                    message += ' ' + row['Source checks'].replace(' | ', '. ') + '.'
            elif code == 'ZEN8':
                decision = 'retain image correction'
                message = 'The z100cpm parameter block at byte 13 records EXM 0. Keep logicalextents 1 for that sample. The source assumes EXM 1.'
                targets = ['zen8']
            else:
                decision = 'retain master projection'
                targets = matches
                findings = {projection(p, native(blocks[name]), exported) for name in targets}
                if len(findings) != 1:
                    raise ValueError('Ambiguous ruling for ' + code)
                message = findings.pop()
                if code in SCOPED:
                    message += ' ' + SCOPED[code]
            for name in names:
                if name in targets and decision == 'exact link':
                    continue
                explanation = message
                if decision == 'exact link':
                    explanation = f'Matches {targets[0]}. ' + message
                elif code == 'TEL4' and name == 'televideo-802':
                    explanation = 'The 802 capture view combines both sides and excludes the unaddressed tail. Preserve that scope.'
                elif code == 'ZOR1' and name == 'zorba-dsdd':
                    explanation = 'The capture view reserves one combined track. Adding the same prefix to a full-size export inflates capacity.'
                note(name, code, explanation)
            results.append([code, line, title, decision, ', '.join(names), ', '.join(targets),
                            ', '.join(map(str, earlier)), message, row['Source checks']])
    if len(results) != 69 or len({r[0] for r in results}) != 69:
        raise ValueError('Incomplete review')
    evidence = inspect_images(root, reviews.keys(), sources, associations)
    output.mkdir(parents=True, exist_ok=False)
    write_csv(output/'conflicts.csv', ['ID','Line','Description','Decision','Flagged Workbench entries',
              'Supported Workbench entries','Older matching index','Reason','Original checks'], results)
    write_csv(output/'conflict-images.csv', ['Workbench','Disk','Source','TD0 SHA-256','RAW SHA-256','RAW bytes',
              'Saved evidence','Evidence SHA-256','Files','Scoped views','Parameter probe','Probe hex','RAW byte offsets'], evidence)
    overlay = dict(schema_version=1, source_sha256=INPUTS[SOURCE], master_sha256=SNAPSHOT,
                   comparison_sha256=COMPARISON, entries=reviews)
    (output/'diskdefs-kraemer-review.json').write_bytes((json.dumps(overlay,indent=2,sort_keys=True)+'\n').encode())
    print(Counter(row[3] for row in results), len(evidence), 'images')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collection', required=True, type=Path)
    parser.add_argument('--helper', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    review(args.collection, args.helper.resolve(), args.output)
