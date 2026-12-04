# SPDX-License-Identifier: GPL-3.0-or-later
"""Workbench TD0-to-IMD command; independent of Dunfield's restricted source."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

# -I deliberately excludes the script directory from the module search path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from teledisk_inspection import decode_inventory
from imd_inspection import decode_imd

LIMIT = 128 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def native(helper, operation, source, destination):
    # LibDsk's mkstemp fallback uses /tmp even on some Windows builds.
    # Keep decompression scratch files inside this conversion's private folder.
    source, destination = Path(source).resolve(), Path(destination).resolve()
    from td0_legacy import source_view
    with source_view(source,destination.parent) as staged:
        result = subprocess.run([str(Path(helper).resolve()), operation, str(staged), str(destination)],
                                cwd=destination.parent, env=dict(os.environ, TMPDIR='.'),
                                capture_output=True, timeout=120)
    try:
        reply = json.loads(result.stdout)
    except (ValueError, UnicodeError):
        raise ValueError('The native reader did not return a valid result.')
    if result.returncode or not reply.get('ok'):
        raise ValueError(reply.get('message', 'Native image conversion failed.'))
    return reply


def validate(source, output):
    """Match every sector observation, including duplicate multiplicity and error state."""
    expected, actual = {}, {}
    for address, rows in source['tracks'].items():
        expected[address] = []
        for row in rows:
            payload = source['records'][row['index']][1]
            flags = row['flags']
            expected[address].append((row['id_cylinder'], row['id_head'], row['id'], row['size'],
                                      bool(payload), bool(flags & 2) if payload else False,
                                      bool(flags & 4) if payload else False, digest(payload)))
    for track in output['tracks']:
        address = (track['cylinder'], track['head'])
        if address in actual:
            raise ValueError('Output repeats a physical track; verification is ambiguous.')
        actual[address] = []
        for row in track['sectors']:
            code = row['code']
            actual[address].append((row['cylinder'], row['head'], row['id'], row['size'],
                                    code != 0, code >= 5, code in (3, 4, 7, 8), digest(row['payload'])))
    warnings = []
    for address, rows in expected.items():
        if Counter(rows) != Counter(actual.get(address, [])) or address not in actual:
            raise ValueError('Conversion changed or lost sector evidence at track %s/%s.' % address)
        if rows != actual[address]:
            warnings.append('Sector scan order changed at track %s/%s.' % address)
    for address, rows in actual.items():
        if address not in expected:
            if rows:
                raise ValueError('Conversion added sector data outside the source inventory.')
            warnings.append('LibDsk added an empty track at %s/%s.' % address)
    return warnings


def preserve_missing_payloads(source, image):
    # LibDsk 1.5.22 omits data for TD0 0x10 but does not mark the LDBS sector
    # unavailable. Remove only that generated filler, using the original inventory.
    observations = {}
    for address, rows in source['tracks'].items():
        for row in rows:
            key = (*address, row['id_cylinder'], row['id_head'], row['id'], row['size'])
            observations.setdefault(key, []).append(row['payload_bytes'] == 0)
    missing = {key for key, values in observations.items() if all(values)}
    decoded = decode_imd(image)
    cursor = image.index(b'\x1a') + 1
    parts, corrected = [image[:cursor]], 0
    for track in decoded['tracks']:
        count = len(track['sectors'])
        length = 5 + count * (1 + track['cylinder_map'] + track['head_map'])
        parts.append(image[cursor:cursor+length]); cursor += length
        for row in track['sectors']:
            code = row['code']
            length = 1 if not code else 1 + (row['size'] if code % 2 else 1)
            key = (track['cylinder'], track['head'], row['cylinder'], row['head'], row['id'], row['size'])
            if code and key in missing:
                parts.append(b'\0'); corrected += 1
            else:
                parts.append(image[cursor:cursor+length])
            cursor += length
    if cursor != len(image):
        raise ValueError('Incomplete IMD conversion stream.')
    return b''.join(parts), corrected


def convert(helper, source, destination, report):
    source, destination = Path(source), Path(destination)
    report = Path(report) if report is not None else None
    if not source.is_file() or source.stat().st_size > LIMIT:
        raise ValueError('Choose a readable TD0 file no larger than 128 MiB.')
    if destination.exists() or destination.is_symlink():
        raise ValueError('Output already exists: ' + str(destination))
    if report is not None and (report.resolve() in (source.resolve(), destination.resolve())):
        raise ValueError('The report must be separate from the source and IMD.')
    redirected_report = False
    if report is not None and report.exists():
        try:
            redirected_report = os.path.samestat(report.stat(), os.fstat(sys.stdout.fileno()))
        except (OSError, ValueError):
            pass
        if not redirected_report:
            raise ValueError('Report already exists: ' + str(report))
    elif report is not None and report.is_symlink():
        raise ValueError('The report destination is a symbolic link.')
    original = source.read_bytes()
    if len(original) > LIMIT:
        raise ValueError('Input exceeds the size limit.')
    with tempfile.TemporaryDirectory(prefix='.td02imd-', dir=destination.parent) as directory:
        directory = Path(directory)
        snapshot, inventory, image = directory/'source.td0', directory/'inventory', directory/'converted.imd'
        snapshot.write_bytes(original)
        inspection_metadata = native(helper, 'teledisk-inspect', snapshot, inventory)
        observation = decode_inventory(inventory.read_bytes())
        for row, _ in observation['records']:
            if row['archive_checksum'] == 'Mismatch' or any('Archive track-header checksum mismatch' in reason for reason in row['reasons']):
                raise ValueError('Archive payload checksum mismatch; no conversion published.')
        if any('checksum mismatch' in reason for track in observation['summary'] for reason in track['findings']):
            raise ValueError('Archive track checksum mismatch; no conversion published.')
        native(helper, 'teledisk-convert', snapshot, image)
        if image.stat().st_size > LIMIT + 1024 * 1024:
            raise ValueError('Converted IMD exceeds the output limit.')
        converted, corrected = preserve_missing_payloads(observation, image.read_bytes())
        image.write_bytes(converted)
        decoded = decode_imd(converted)
        warnings = validate(observation, decoded)
        if inspection_metadata.get('archive_terminator_missing'):
            warnings.append('Legacy TD0 1.4 ends after a complete track without its final marker. All recorded sectors were retained; whole-disk completeness requires a matching layout.')
        rate = original[5] & 0x7f
        if rate > 2 or any(t['mode'] % 3 != (2, 1, 0)[rate] for t in decoded['tracks']):
            raise ValueError('Conversion changed the recorded TD0 data rate.')
        if original[5] & 0x80 and any(t['mode'] >= 3 for t in decoded['tracks']):
            raise ValueError('Conversion changed the recorded global FM mode.')
        lines = ['TD02IMD — Workbench converter (LibDsk backend)',
                 "Independent implementation; not Dave Dunfield's TD02IMD.",
                 'Source: ' + str(source), 'Source SHA-256: ' + digest(original),
                 'Output: ' + str(destination), 'Output SHA-256: ' + digest(converted),
                 '%d source tracks; %d sectors; %d sectors with findings.' %
                 (len(observation['tracks']), len(observation['records']), observation['affected']),
                 'Recorded capture CRC errors: %d; missing sector IDs: %d; unavailable payloads: %d.' %
                 (sum(bool(row['flags'] & 2) for row, _ in observation['records']),
                  sum(bool(row['flags'] & 0x40) for row, _ in observation['records']),
                  sum(not payload for _, payload in observation['records'])),
                 'Verified: recorded data rate; sector addresses, sizes, available payload bytes, missing data, CRC-error and deleted-data states.',
                 'Conversion does not repair recorded errors or establish a complete filesystem.']
        for track in observation['summary']:
            lines.append('Track %d/%d: %d sectors; %d affected.' %
                         (track['cylinder'], track['head'], track['sector_count'], track['affected']))
        for row, _ in observation['records']:
            if row['reasons']:
                lines.append('Sector record %d, ID %d (recorded %d/%d), flags 0x%02X: %s; archive payload checksum: %s.' %
                             (row['index']+1, row['id'], row['id_cylinder'], row['id_head'], row['flags'],
                              '; '.join(row['reasons']), row['archive_checksum']))
        if any(row['flags'] & (1 | 0x30 | 0x40 | 0x80) for row, _ in observation['records']):
            warnings.append('IMD cannot retain every TD0-specific flag (including missing-ID and skipped-data distinctions). Those findings remain in this report; retain the original TD0.')
        if decoded['comment']:
            comment = decoded['comment'].decode('utf-8', errors='replace')
            comment = ''.join(c if c.isprintable() or c in '\r\n\t' else '\ufffd' for c in comment)
            lines += ['Recorded comment:'] + comment.splitlines()
        if corrected:
            warnings.append('%d skipped-sector filler representation(s) replaced with IMD missing-data markers, based on the TD0 inventory.' % corrected)
        lines += ['Warning: ' + warning for warning in warnings]
        if source.read_bytes() != original:
            raise ValueError('Source changed during conversion; no output published.')
        text = '\n'.join(lines) + '\n'
        staged_report = directory/'report.txt'
        staged_report.write_text(text, encoding='utf-8')
        created = []
        try:
            # Atomic no-clobber publication; never replace a pre-existing user file.
            os.link(image, destination); created.append(destination)
            if report is not None and not redirected_report:
                os.link(staged_report, report); created.append(report)
        except BaseException:
            for path in reversed(created):
                path.unlink()
            raise
    return text


def main(arguments=None):
    parser = argparse.ArgumentParser(prog='cpmwb /td02imd', description='Convert TD0 to verified IMD and a companion TXT report using Workbench/LibDsk. Does not repair capture errors.')
    parser.add_argument('--helper', required=True, help=argparse.SUPPRESS)
    parser.add_argument('--report', metavar='FILE', help='Report destination (default: output basename.TXT); use - for stdout only')
    parser.add_argument('source', help='Input TD0 (extension may be omitted)')
    parser.add_argument('output', nargs='?', help='Output IMD (default: input basename.IMD)')
    options = parser.parse_args(arguments)
    source = Path(options.source)
    if not source.exists() and not source.suffix:
        for suffix in ('.TD0', '.td0'):
            if source.with_suffix(suffix).is_file():
                source = source.with_suffix(suffix); break
    destination = Path(options.output) if options.output else source.with_suffix('.IMD')
    report = None if options.report == '-' else Path(options.report) if options.report else destination.with_suffix('.TXT')
    try:
        text = convert(options.helper, source, destination, report)
        sys.stdout.write(text)
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print('td02imd: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    raise SystemExit(main())
