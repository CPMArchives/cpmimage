# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile the archived SCopy340 worksheet without installing worksheet data."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile

from assemble_kraemer_master import INPUTS, SOURCE, checked
from compare_kraemer_catalogue import (
    canonical, catalogue, differences, geometry, master_sources, number, records, write_csv,
)

ZIP = 'german_formatdefinitionen.zip'
ODS = 'scopy_diskdefs.ods'
HASHES = {
    ZIP: 'c35578feab530ab8132e847ee998edcb2fb55ba932f493f7c8da0c736ef5f29b',
    ODS: '911deb0dbed2ed5809f2569a57986ce1e9ac560692cd062f56f0bcdb47215be3',
    'diskdefs-master': '8f999e21d97bf13d1c7d5ef88d2d400f051a922b6152d8f57ce959453da8be5c',
    'diskdefs-provenance.json': 'dd4c53007ab1355142a1b3c06f1ca74c46643b467f176a77524c0f3cddf87119',
    SOURCE: INPUTS[SOURCE],
}
DPB = 'BSH BLM EXM DSM DRM AL0 AL1'.split()


def member(data, name):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read(name)


def worksheet(path):
    data = path.read_bytes()
    if sha256(data).hexdigest() != HASHES[ZIP]:
        raise ValueError('Unexpected German archive')
    data = member(data, ODS)
    if sha256(data).hexdigest() != HASHES[ODS]:
        raise ValueError('Unexpected SCopy worksheet')
    table = ET.fromstring(member(data, 'content.xml')).find('.//{*}table')
    if 'DISKDEF' not in table.attrib.values():
        raise ValueError('Unexpected first sheet')
    rows = {}
    for line, row in enumerate(table.findall('.//{*}table-row')[5:318], 6):
        cells = []
        for cell in row:
            repeat = next((int(v) for k, v in cell.attrib.items() if k.endswith('}number-columns-repeated')), 1)
            value = ' '.join(''.join(p.itertext()) for p in cell.findall('./{*}p')).strip()
            cells.extend([value] * min(repeat, 34 - len(cells)))
            if len(cells) == 34:
                break
        code = cells[0]
        if (not code or code in rows or cells[3:5] != ['CP/M', 'DSK'] or cells[33] != 'SCopy340'
                or cells[15] or cells[9] not in ('', 'INV')):
            raise ValueError(f'Unexpected DISKDEF row {line}')
        rows[code] = (line, cells)
    if len(rows) != 313:
        raise ValueError('Missing SCopy rows')
    return rows


def primary(p):
    """Keep the source spelling in the originals. Compare reservations in sectors."""
    result = canonical(p).copy()
    if 'OFS' in result:
        result['reserved'] = result.pop('OFS') * result['sectors']
    elif 'SOFS' in result:
        result['reserved'] = result.pop('SOFS')
    if result['interleave'] == 'unspecified':
        result['interleave'] = '1'  # 22DISK.DOC v1.40 p.15
    return result


def decode(row):
    n = int(row[13])
    p = dict(cylinders=int(row[10]), sides=int(row[11]), sectors=n, size=int(row[14]),
             encoding=row[7], rate=row[8], complement=row[9] == 'INV', skip=False,
             order=row[19] or 'UNSPECIFIED', interleave='1')
    p.update(zip(DPB, map(number, row[20:27]), strict=True))
    if row[27].endswith('T'):
        p['OFS'] = int(row[27][:-1])
    else:
        p['reserved'] = int(row[27])
    if int(row[12]):
        p['track_offset'] = int(row[12])
    if row[18]:
        p['system_side'] = row[18]
    for side in range(p['sides']):
        head, _, sector_list = row[16 + side].rpartition(':')
        ids = list(map(int, sector_list.split(','))) if sector_list else list(range(1, n + 1))
        p[f'side{side+1}'] = dict(head=int(head or side), sectors=ids)
    return primary(p)


def project(p, title):
    """Conditional CP/M 2.2 comparison in logical track order. Never a runnable definition."""
    issues = []
    if re.search(r'DOS|CP/M(?:\s*(?:3(?!,5)|1\.|86)|\+|-68)', title, re.I):
        issues.append('Check OS variant')
    if p['complement']:
        issues.append('Complemented bytes')
    if p['order'] not in ('single', 'SIDES'):
        issues.append('Review traversal ' + p['order'])
    if 'system_side' in p:
        issues.append('System side ' + p['system_side'])
    if 'track_offset' in p:
        issues.append('Track ID offset ' + str(p['track_offset']))
    n = p['sectors']
    tracks = p['cylinders'] * p['sides']
    block = 128 << p['BSH']
    count = (tracks*n - p['reserved']) * p['size'] // block
    if count != p['DSM'] + 1:
        issues.append(f"DSM gives {p['DSM']+1} blocks, uniform layout gives {count}")
    if p['BLM'] != (1 << p['BSH']) - 1:
        issues.append('BSH/BLM mismatch')
    if p['EXM'] + 1 != block // (1024 if p['DSM'] < 256 else 2048):
        issues.append('Check extent packing')
    entries = p['DRM'] + 1
    directory = (entries * 32 + block - 1) // block
    if not 1 <= directory <= 16 or p['AL0']*256 + p['AL1'] != 65536 - (1 << (16-directory)):
        issues.append('Check directory allocation mask')
    tables = []
    for side in range(1, p['sides'] + 1):
        data = p[f'side{side}']
        ids = data['sectors']
        if (not 0 <= data['head'] <= 255 or len(set(ids)) != n or len(ids) != n
                or min(ids) < 0 or max(ids) > 255):
            issues.append(f'Invalid or repeated ID on side {side}')
        elif max(ids) - min(ids) + 1 != n:
            issues.append(f'Noncontiguous sector IDs on side {side}')
        else:
            tables.append([i-min(ids) for i in ids])
    if len(tables) != p['sides']:
        return {}, issues
    if tables[0] != tables[-1]:
        return {}, issues + ['Different side permutations']
    return dict(sector_size=p['size'], tracks=tracks, sectors_per_track=n, offset=0,
                block_size=block, directory_entries=entries, directory_blocks=directory,
                boot_sectors=p['reserved'], extent_factor=p['EXM']+1, os_flags=1,
                libdsk_format='', cpm_plus=False, skew_table=tables[0]), issues


def inputs(root):
    def archive(name):
        return root / ('2026-12-14-' + name)
    rows = worksheet(archive('german')/'originals'/ZIP)
    master = checked(archive('peers')/'diskdefs-master', HASHES['diskdefs-master'])
    previous = json.loads(checked(archive('matches')/'diskdefs-provenance.json',
                                  HASHES['diskdefs-provenance.json']))['entries']
    text = checked(archive('kraemer')/'originals'/SOURCE, HASHES[SOURCE])
    kraemer = {k: primary(p) for k, _, _, p, *_ in records(text) if p}
    blocks = catalogue.definitions(master)
    sources = {}
    for name, block in blocks.items():
        meta = previous[name]
        if meta['definition_sha256'] != catalogue.digest(block):
            raise ValueError('Stale master metadata for ' + name)
        variants = {'1.44/' + k: primary(p) for k, p in master_sources(block)}
        codes = list(meta.get('kraemer_aliases', []))
        if meta.get('research_only'):
            codes.append(re.search(r'^# Source Larry .*?, ID (\S+)', block, re.M)[1])
        for code in codes:
            if code in kraemer:
                variants['1.45B/' + code] = kraemer[code]
        sources[name] = variants
    return rows, blocks, sources, kraemer, previous


# Machine and media leads reviewed against the archived descriptions. IDs
# belong to different namespaces (e.g. NCR2 means FirstStep in 22DISK).
# These can veto a link, never supply positive evidence for one.
RELATED = {
    'AVL': 'eag1', 'CPC-2': 'amsc', 'MOLECUL': 'mol1', 'TOPPER': 'bee1',
    'ROBOT-3': 'z9001', 'ROBOT-4': 'scp780', 'ROBOT-5': 'scp624',
    'SCP-1': 'scp780', 'SCP-4': 'scp624',
    'ALTOS': 'alt5', 'ICL-1': 'icl3', 'LANIER': 'lan1', 'MEMOTECH': 'mem2',
    'JOYCE': 'ams0 ams4', 'JOYCE-2': 'ams1', 'P3500': 'phi4',
    'ACORN': 'acn1 acn2', 'BONDW-12': 'bon1', 'BONDW-14': 'bw14', 'BONDW-2': 'bon3',
    'CASIO': 'cas2', 'CPC-1': 'sch1', 'CPC-3': 'sch1', 'CROMEMC2': 'cro3',
    'CROMEMCO': 'cro4', 'DEC': 'dec_pro', 'DRS20': 'icl1', 'DRS300': 'icl2',
    'ETV250': 'oli3', 'ETV250-2': 'oli6', 'ETV300': 'oli1', 'EX-100': 'oly1',
    'EXIDY2': 'exi1', 'FM7': 'fuj4', 'HP125': 'hew1', 'IBM3740': 'ibm-3740',
    'IBMDS': 'ibm2', 'IBMSS': 'ibm1', 'IF800': 'bmc1', 'ITTST': 'itt1',
    'KAYPRO8': 'kay4', 'KAYPROII': 'kpii', 'KAYPROIV': 'kay2 kay3', 'MBC2000': 'san3',
    'MC-FLO2': 'nkcmini', 'MORROW-1': 'morsddd', 'MORROW-2': 'mor2',
    'NCR1': 'ncr-dmv-cpm80', 'NEWBRAIN': 'new2 new3', 'OLYTEXT': 'oly3',
    'OSBORNE3': 'osb9', 'OSBORNE4': 'osb5', 'PX-8': 'eps3', 'QX10': 'eps2',
    'QX10-2': 'eps2', 'QX10-V': 'eps1', 'QX16': 'eps4', 'SHA3541': 'sha5',
    'SPERRY': 'spe2-2', 'SUPERBR': 'sup1', 'SUPERBR2': 'sup4', 'SV328': 'spe1',
    'SV328D': 'spe5', 'SVI738': 'spe7', 'TOSHIBA': 'tos1 tos4', 'TRS-M4.1': 'trs9',
    'TRS-M4.4': 'trsm', 'TRS-M4.5': 'trsb', 'TV1603': 'tel5', 'TV803': 'tel4',
    'VT180': 'vt180', 'XEROX': 'xer7', 'XEROX-2': 'xer9 xerg', 'Z90': 'zen5',
    'ZENITH': 'zen8', 'ZENITH2': 'zen2',
}
# Earlier comparison candidates that did not become physical aliases.
ADDITIONAL = {'BONDW-14': 'BON2', 'DEC': 'DEC2', 'KAYPROII': 'KAY1', 'MC-FLO2': 'MC1 NDR1',
              'MORROW-1': 'MOR1', 'NCR1': 'NCR1', 'NEC8000': 'NEC6', 'NEC8800': 'NEC7',
              'TRS-M4.4': 'TRSN', 'SHARP': 'SHA2', 'PEOPLE': 'OLY4'}


def media_sizes(block):
    titles = re.findall(r'^# (?:22disk-\S+ \| |Source description |Source alias .*? \| .*? \| )(.*)',
                        block, re.M | re.I)
    return set(re.findall(r'(?<![.\d])(?:3\.5|5\.25|8)"', ' '.join(titles)))


def delta(left, right):
    # Keep head-label differences visible even for long, identical ID lists.
    def fields(record):
        for key, value in record.items():
            if isinstance(value, dict):
                for part, subvalue in value.items():
                    yield f'{key}.{part}', subvalue
            else:
                yield key, value
    changes = differences(dict(fields(left)), dict(fields(right)))
    return ' | '.join(f'{key} {a} → {b}' for key, (a, b) in changes.items())


def describe(blocks, helper):
    layouts, diagnostics, partial = {}, {}, {}
    with tempfile.TemporaryDirectory() as folder:
        for name, block in blocks.items():
            layouts[name], diagnostics[name] = geometry(block, helper, Path(folder))
            if layouts[name]:
                continue
            # For investigation only, retain the removed directives alongside
            # the result. These never enter either RAW equality or aliases.
            stripped = re.sub(r'(?im)^[ \t]*(?:secbase|sides|datarate|fm|libdsk:format)[ \t]+[^\n]+',
                              '', block)
            if stripped != block:
                partial[name], _ = geometry(stripped, helper, Path(folder))
                removed = [s.strip() for s in block.splitlines() if s.strip() and s not in stripped.splitlines()]
                diagnostics[name].append('Projection excludes ' + ', '.join(removed))
    return layouts, diagnostics, partial


def compare(rows, blocks, sources, kraemer, previous, layouts, diagnostics, partial):
    report, pairs, secondary = {}, [], []
    ledger = defaultdict(lambda: dict(aliases=[], investigate=[]))
    physical = {code: decode(row) for code, (_, row) in rows.items()}
    if (set(RELATED) | set(ADDITIONAL)) - rows.keys():
        raise ValueError('Unknown SCopy reference')
    for code, (line, row) in rows.items():
        p = physical[code]
        g, issues = project(p, row[2])
        raw = {name for name, v in layouts.items() if g and g == v}
        incomplete = {name for name, v in partial.items() if g and g == v}
        same = {name for name, variants in sources.items() if p in variants.values()}
        related = {n if n in blocks else '22disk-' + n for n in RELATED.get(code, '').split()}
        peers = sorted(k for k, v in physical.items() if k != code and p == v)
        # Include every one-field lead for the investigator, independent of
        # machine name. A similar DPB alone cannot establish a conflict.
        near = {n for n, variants in sources.items() if any(
            len(differences(v, p)) == 1 for v in variants.values())}
        external = set(ADDITIONAL.get(code, '').split())
        if not related <= blocks.keys() or not external <= kraemer.keys():
            raise ValueError('Unresolved comparison reference for ' + code)
        corroboration = set()
        conflict = set()
        for k, v in kraemer.items():
            if p == v:
                corroboration.add(k)
            if k in external or len(differences(v, p)) <= 1:
                secondary.append([code, line, k, 'named' if k in external else 'parameters', delta(v, p)])
        for k in external:
            if kraemer[k] != p:
                conflict.add('Kraemer/' + k)
        holds = {name for name in same if (sizes := media_sizes(blocks[name])) and row[6] not in sizes}
        for name in sorted(raw | same | related | near | incomplete):
            variants = sources[name]
            raw_diff = delta(layouts[name], g) if g and layouts[name] else ''
            mismatch = name in related and (raw_diff or (variants and name not in same))
            if mismatch or (name in same and raw_diff):
                conflict.add(name)
            media = ''
            if name in holds:
                media = 'Diameter ' + '/'.join(sorted(media_sizes(blocks[name]))) + ' → ' + row[6]
                if name in related:
                    conflict.add(name)
            reasons = [label for label, group in [('model', related), ('primary', same),
                       ('RAW', raw), ('one field', near), ('partial', incomplete)] if name in group]
            for variant, v in sorted(variants.items()) or [('', {})]:
                pairs.append([code, line, name, ', '.join(reasons), variant,
                              delta(v, p) if v else 'Primary unavailable', media,
                              raw_diff if layouts[name] and g else 'Comparison unavailable',
                              ' | '.join(diagnostics[name])])
        targets = {n for n in (raw & same) - holds if not diagnostics[n]}
        if related:
            targets &= related
        if conflict:
            decision = 'conflict'
        elif targets and not issues:
            decision = 'merged'
        elif related or same or external or corroboration:
            decision = 'review'
        elif raw:
            decision = 'raw_only'
        elif incomplete:
            decision = 'review'
        else:
            decision = 'unmatched'
        linked = sorted(targets) if decision == 'merged' else []
        for name in linked:
            ledger[name]['aliases'].append(dict(id=code, row=line, description=row[2]))
        for name in sorted(conflict & blocks.keys()):
            ledger[name]['investigate'].append(dict(id=code, row=line))
        report[code] = dict(row=line, description=row[2], decision=decision, linked=linked,
                            conflicts=sorted(conflict), named=sorted(related), primary=sorted(same),
                            raw=sorted(raw), partial=sorted(incomplete), kraemer=sorted(corroboration), peers=peers,
                            media_review=sorted(holds), issues=' | '.join(issues), offset=row[27],
                            reserved=p['reserved'], order=p['order'], blocks=p['DSM']+1,
                            row_sha256=sha256(json.dumps(row, ensure_ascii=False).encode()).hexdigest())
    for name, entry in ledger.items():
        entry['definition_sha256'] = previous[name]['definition_sha256']
    return report, pairs, secondary, dict(sorted(ledger.items()))


def investigation(report, pairs, secondary):
    reasons = defaultdict(list)
    for code, _, name, _, _, primary_diff, media, raw_diff, _ in pairs:
        if name in report[code]['conflicts']:
            changes = [x for x in (primary_diff, media, raw_diff)
                       if x and x not in ('Primary unavailable', 'Comparison unavailable')]
            reasons[code].append(name + ' — ' + ' | '.join(changes))
    for code, _, key, _, changes in secondary:
        if 'Kraemer/' + key in report[code]['conflicts']:
            reasons[code].append('Kraemer/' + key + ' — ' + changes)
    for code, item in report.items():
        if item['decision'] not in ('review', 'conflict'):
            continue
        if item['media_review'] and not reasons[code]:
            reasons[code].append('Check disk diameter')
        if item['partial']:
            reasons[code].append('Partial projection only for ' + ', '.join(item['partial']))
        if item['decision'] == 'review':
            if item['named'] or item['primary']:
                reasons[code].append('Compare ' + ', '.join(sorted(set(item['named'] + item['primary']))))
            if item['kraemer']:
                reasons[code].append('Kraemer primary agrees for ' + ', '.join(item['kraemer']))
        if not reasons[code] and not item['issues']:
            reasons[code].append('No complete matching master primary and RAW layout')
        yield [code, item['row'], item['description'], item['decision'], item['issues'],
               ' / '.join(dict.fromkeys(reasons[code]))]


def export(output, result):
    output.mkdir(parents=True, exist_ok=True)
    report, pairs, secondary, ledger = result
    fields = list(next(iter(report.values())))
    write_csv(output/'comparison.csv', ['SCopy', *fields],
              ([code] + [', '.join(v) if isinstance(v, list) else v for v in item.values()]
               for code, item in report.items()))
    write_csv(output/'candidates.csv', ['SCopy', 'Row', 'Master', 'Reason', 'Primary source',
              'Primary → SCopy', 'Media → SCopy', 'RAW → SCopy', 'Master diagnostics'], pairs)
    write_csv(output/'kraemer.csv', ['SCopy', 'Row', '1.45B ID', 'Reason', 'Kraemer → SCopy'], secondary)
    write_csv(output/'investigate.csv', ['SCopy', 'Row', 'Description', 'Decision', 'SCopy checks',
              'Evidence and differences → SCopy'], investigation(report, pairs, secondary))
    record = dict(schema_version=1, source=ODS, sheet='DISKDEF', received_from='Larry Kraemer',
                  received='2026-12-14', source_label='SCopy340', inputs_sha256=HASHES,
                  comparison_sha256=sha256((output/'comparison.csv').read_bytes()).hexdigest(), entries=ledger)
    (output/'diskdefs-scopy.json').write_text(json.dumps(record, ensure_ascii=False, indent=2)+'\n',
                                              encoding='utf-8')
    print(Counter(item['decision'] for item in report.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives', type=Path, required=True)
    parser.add_argument('--helper', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--local-research', action='store_true',
                        help='Also save normalized source fields privately alongside the archived inputs')
    args = parser.parse_args()
    data = inputs(args.archives)
    result = compare(*data, *describe(data[1], args.helper.resolve()))
    export(args.output, result)
    if args.local_research:
        research = {}
        for code, (line, row) in data[0].items():
            params = decode(row)
            projection, _ = project(params, row[2])
            research[code] = dict(row=line, cells=row, primary=params, conditional_raw=projection,
                                  decision=result[0][code], executable=False)
        (args.output/'research.json').write_text(json.dumps(dict(inputs_sha256=HASHES, entries=research),
                                                          ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
