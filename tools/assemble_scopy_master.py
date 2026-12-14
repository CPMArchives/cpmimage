# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild the provisional SCopy appendix from the frozen December 14 inputs."""
import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile

from assemble_kraemer_master import checked, physical_notes, positions
from compare_kraemer_catalogue import catalogue, geometry, write_csv
from reconcile_scopy import HASHES, ODS, ZIP, decode, project, worksheet

RESEARCH = '9c67ef110a404ea58ed477c4ddadf141609a90346b128d1c40db79b78af93cd7'
COMPARISON = 'cbf9d9d45633555d1c5e44bbacbbc5b0e9df9bd3a0de10ded619446c80d6edb2'
MARKER = '\n# Workbench SCopy340 assembly 2026-12-14.'


def render(code, row, decision, primary, raw):
    name = 'scopy-' + code.lower()
    notes = [
        f'# Source Larry Kraemer, SCopy340, {ODS}, DISKDEF row {decision["row"]}, ID {code}',
        '# Source description ' + row[2],
        catalogue.RESEARCH_HOLD + ' Provisional pending image qualification.',
        '# Assumption CP/M 2.2 with uniform tracks in logical order. Physical IDs are preserved below.',
        '# Source row SHA-256 ' + decision['row_sha256'],
        f'# Media {row[6]} {row[5]} OFFS={row[27]}',
        *('# ' + note for note in physical_notes(primary)),
    ]
    for side in range(primary['sides']):
        track = primary[f'side{side+1}']
        if track['head'] != side or min(track['sectors']) != 1:
            notes.append(f"# Review side {side+1} uses head ID {track['head']} and sector IDs "
                         f"{min(track['sectors'])}–{max(track['sectors'])}. Check the recorded addresses.")
    if decision['peers']:
        notes.append('# Matching primary parameters to review with ' + decision['peers'])
    # The worksheet supplies software order per side, not a cpmtools skew step.
    table = raw['skew_table']
    skew = 'skew 1' if table == list(range(len(table))) else 'skewtab ' + ','.join(map(str, table))
    directives = [
        f"seclen {raw['sector_size']}", f"tracks {raw['tracks']}",
        f"sectrk {raw['sectors_per_track']}", f"blocksize {raw['block_size']}",
        f"maxdir {raw['directory_entries']}", f"dirblks {raw['directory_blocks']}",
        f"logicalextents {raw['extent_factor']}", skew, f"boottrk {int(row[27][:-1])}", 'os 2.2',
    ]
    text = '\n'.join([f'diskdef {name}', *notes, *('  ' + d for d in directives), 'end', ''])
    return name, text


def assemble(archives, helper):
    source = archives/'2026-12-14-scopy'
    master = checked(archives/'2026-12-14-peers/diskdefs-master', HASHES['diskdefs-master'])
    research = json.loads(checked(source/'research.json', RESEARCH))
    comparison = checked(source/'comparison.csv', COMPARISON)
    rows = worksheet(archives/'2026-12-14-german/originals'/ZIP)
    if research['inputs_sha256'] != HASHES:
        raise ValueError('Unexpected reconciliation inputs')
    selected = [r for r in csv.DictReader(io.StringIO(comparison))
                if r['decision'] == 'unmatched' and not r['issues']]
    if len(selected) != 56:
        raise ValueError('Unexpected SCopy selection')
    appendix = [
        MARKER + ' The preceding 605 definitions are unchanged.\n',
        f"# Original diskdefs-master SHA-256 {HASHES['diskdefs-master']}\n",
        f'# Larry Kraemer supplied {ZIP} on 2026-12-14. Original authorship unconfirmed.\n',
        f'# Archive SHA-256 {HASHES[ZIP]}\n',
        f'# {ODS} SHA-256 {HASHES[ODS]}\n',
        '# Appended 56 unmatched SCopy340 rows with no consistency findings as provisional research.\n',
        '# Workbench generated the cpmtools projections. No image verification or machine links added.\n',
        '# See diskdefs-sources/2026-12-14-scopy-import/ for assembly.csv and assembly.json.\n',
    ]
    index = []
    with tempfile.TemporaryDirectory() as directory:
        for decision in selected:
            code = decision['SCopy']
            line, row = rows[code]
            saved = research['entries'][code]
            p = decode(row)
            raw, findings = project(p, row[2])
            digest = sha256(json.dumps(row, ensure_ascii=False).encode()).hexdigest()
            if (line != int(decision['row']) or digest != decision['row_sha256'] or row != saved['cells']
                    or p != saved['primary'] or not raw or raw != saved['conditional_raw'] or findings
                    or not row[27].endswith('T') or saved['executable']):
                raise ValueError('Source or projection changed for ' + code)
            name, text = render(code, row, decision, p, raw)
            actual, diagnostics = geometry(text, helper, Path(directory))
            if diagnostics or actual != raw:
                raise ValueError(f'Native projection mismatch for {code}: {diagnostics}, {actual} vs {raw}')
            appendix.append('\n' + text)
            index.append([name, code, line, row[2], digest, catalogue.digest(text), decision['peers']])
    result = master + ''.join(appendix)
    blocks = catalogue.definitions(result)
    if (len({n.casefold() for n in blocks}) != 661 or len(result.encode()) > catalogue.MAX_CATALOGUE_BYTES
            or any(catalogue.digest(blocks[r[0]]) != r[5] for r in index)):
        raise ValueError('Unexpected catalogue size, name collision or changed definition')
    return result, index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives', required=True, type=Path)
    parser.add_argument('--helper', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    master, index = assemble(args.archives, args.helper.resolve())
    lines = positions(master)
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    (out/'diskdefs-master').write_bytes(master.encode())
    write_csv(out/'assembly.csv', ['Workbench', 'SCopy', 'DISKDEF row', 'Description', 'Row SHA-256',
              'Definition SHA-256', 'Possible peers', 'Master line'], (r + [lines[r[0]]] for r in index))
    manifest = dict(schema_version=1, source=ODS, sheet='DISKDEF', received_from='Larry Kraemer',
                    received='2026-12-14', inputs_sha256=HASHES, research_sha256=RESEARCH,
                    comparison_sha256=COMPARISON, assembly_sha256=sha256((out/'assembly.csv').read_bytes()).hexdigest(),
                    master_sha256=catalogue.digest(master), added=len(index), status='provisional research')
    (out/'assembly.json').write_text(json.dumps(manifest, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
