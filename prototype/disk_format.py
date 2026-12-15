# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate and render authored definitions before passing them to cpmtools."""
from dataclasses import dataclass
from functools import lru_cache
import json
import re
from pathlib import Path
import subprocess
import tempfile

from jsonschema import Draft202012Validator, FormatChecker, ValidationError

from catalogue import digest


class DiskFormatError(ValueError):
    pass


@lru_cache(maxsize=2)
def _validator(name):
    path = Path(__file__).with_name('schemas') / (name + '.schema.json')
    schema = json.loads(path.read_text(encoding='utf-8'))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def _validate(name, value):
    try:
        _validator(name).validate(value)
    except ValidationError as error:
        location = '.'.join(map(str, error.absolute_path)) or '<root>'
        raise DiskFormatError(f'{location}: {error.message}') from error


def validate_mapping_sidecar(profile):
    """Check new sidecar output. Legacy opens use the existing mapping verifier."""
    _validate('mapping-sidecar', profile)


@dataclass(frozen=True)
class RenderedDefinition:
    identifier: str
    text: str

    @property
    def revision(self):
        return digest(self.text)

    def describe(self, helper, timeout=10):
        helper = Path(helper).resolve()
        with tempfile.TemporaryDirectory(prefix='cpmimage-definition-') as directory:
            (Path(directory) / 'diskdefs').write_bytes(self.text.encode('utf-8'))
            try:
                result = subprocess.run([str(helper), 'describe', self.identifier],
                                        cwd=directory, capture_output=True, timeout=timeout)
            except (OSError, subprocess.TimeoutExpired) as error:
                raise DiskFormatError(f'Cannot run disk definition helper: {error}') from error
        if result.returncode:
            detail = result.stderr or result.stdout
            raise DiskFormatError(detail.decode('utf-8', errors='replace').strip()
                                  or f'Disk definition helper exited with status {result.returncode}.')
        try:
            response = json.loads(result.stdout)
        except (ValueError, UnicodeError) as error:
            raise DiskFormatError('Invalid disk definition helper response.') from error
        if not isinstance(response, dict) or response.get('v') != 1 or response.get('ok') is not True:
            raise DiskFormatError('Invalid disk definition helper response.')
        return response


def render_definition(record):
    """Render schema-valid authored data. Call describe for native validation."""
    _validate('disk-format-definition', record)
    identifier = record['identifier']
    fields = record['definition']
    # Saved records and image sidecars can be read without opening the editor.
    # Do not allow a downgrade to drop a recorded limit on either path.
    source = record.get('import_source', {}).get('diskdefs_text', '')
    labelled = 'recorded_heads' in record.get('layout', {})
    if labelled or 'allocation_blocks' in fields or re.match(r'\s*(BEGIN|SYSTEM)\s', source, re.I):
        from historical_import import convert
        from catalogue import CatalogueError
        try:
            original = convert(source).record
        except CatalogueError as error:
            raise DiskFormatError(str(error)) from error
        if labelled or 'recorded_heads' in original.get('layout', {}):
            if any(record.get(k) != original.get(k) for k in ('definition', 'layout', 'schema_version')):
                raise DiskFormatError('Keep the recorded head labels and original 22DISK layout together.')
        elif 'allocation_blocks' in fields or 'allocation_blocks' in original['definition']:
            # Boot position, block size and sector order also determine which
            # bytes lie beyond DSM. Preserve the entire physical interpretation.
            keys = ('definition', 'layout', 'schema_version')
            if original['schema_version'] != 4 or any(record.get(k) != original.get(k) for k in keys):
                raise DiskFormatError('Keep the 22DISK allocation limit and layout together. '
                                      'Use New for a different interpretation.')
    if 'layout' in record:
        from container_mapping import PhysicalMapping, MappingError
        profile = record['layout']
        validate_mapping_sidecar({k:v for k,v in profile.items() if k not in ('complement_data', 'recorded_heads')})
        if fields.get('libdsk_format'):
            raise DiskFormatError('Choose a LibDsk preset or an explicit layout, not both.')
        if fields['offset']['value']:
            raise DiskFormatError('An explicit physical layout cannot include a RAW prefix offset.')
        try:
            PhysicalMapping.from_profile(profile, dict(tracks=fields['tracks'], sector_size=fields['seclen'],
                                                      sectors_per_track=fields['sectrk'], offset=0))
        except MappingError as error:
            raise DiskFormatError(str(error)) from error
    lines = [f'diskdef {identifier}']
    if record.get('layout',{}).get('complement_data'):
        lines.append(f"# Workbench version-{record['schema_version']} interpretation: physical slots, payload complement, then filesystem skew.")
    if labelled:
        lines.append('# Physical heads in order, recorded labels: ' + ', '.join(map(str, record['layout']['recorded_heads'])))
    if labelled or 'allocation_blocks' in fields or record.get('layout',{}).get('complement_data'):
        lines.append('# Interpretation profile SHA-256: '+__import__('hashlib').sha256(json.dumps(record['layout'],sort_keys=True,separators=(',',':')).encode()).hexdigest())
    lines.extend('# '+comment for comment in record.get('comments',[]))

    def emit(key, value):
        if isinstance(value, (int, float)):
            value = int(value)
        lines.append(f'  {key} {value}')

    for key in ('seclen', 'tracks', 'sectrk', 'blocksize', 'maxdir', 'dirblks'):
        if fields[key] is not None:
            emit(key, fields[key])
    boot = fields['boot']
    emit('boottrk' if boot['unit'] == 'tracks' else 'bootsec', boot['count'])
    skew = fields['skew']
    if skew['mode'] == 'step':
        emit('skew', skew['step'])
    elif skew['mode'] == 'table':
        emit('skewtab', ','.join(str(int(slot)) for slot in skew['slots']))
    if fields['os'] is not None:
        emit('os', fields['os'])

    offset = fields['offset']
    multiplier = {'bytes': 1, 'kib': 1024, 'mib': 1048576,
                  'sectors': int(fields['seclen']),
                  'tracks': int(fields['sectrk']) * int(fields['seclen'])}[offset['unit']]
    effective_offset = int(offset['value']) * multiplier
    if effective_offset > 2147483647:
        raise DiskFormatError('definition.offset: effective byte offset exceeds 2147483647.')
    if effective_offset:
        emit('offset', effective_offset)
    for key, directive in (('logicalextents', 'logicalextents'), ('libdsk_format', 'libdsk:format')):
        if fields[key] is not None:
            emit(directive, fields[key])
    if 'allocation_blocks' in fields:
        # Private helper input. Only the complete versioned interpretation is portable.
        lines.append(f"  workbench:blocks={int(fields['allocation_blocks'])}")
    lines.append('end')
    for number, line in enumerate(lines, 1):
        if len(line.encode('utf-8')) > 254:
            raise DiskFormatError(f'Rendered line {number} exceeds the cpmtools line limit.')
    return RenderedDefinition(identifier, '\n'.join(lines) + '\n')
