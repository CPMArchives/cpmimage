# SPDX-License-Identifier: GPL-3.0-or-later
"""Local review prototype: retained snapshots, read-only helper, bounded JSON lines.

Reuses the qualified experimental parent, not a new filesystem implementation.
Only one operation runs at a time; cancellation is cooperative through the parent.
"""
import argparse
from dataclasses import asdict
import hashlib
from itertools import product
import json
import os
from pathlib import Path
import signal
import shutil
import stat
import sys
import tempfile
import threading
import uuid



MAX_IMAGE_BYTES = 128 * 1024 * 1024
EDITOR_OPERATIONS = frozenset({
    'definition_list', 'definition_import', 'definition_validate', 'definition_check_image',
    'definition_save', 'definition_export', 'mapping_preview', 'mapping_write',
})
MAX_EDITOR_REQUEST_BYTES = 2 * 1024 * 1024
MAX_INSPECT_REPLY_BYTES = 256 * 1024
DSK_MAGIC = b'MV - CPCEMU Disk-File\r\nDisk-Info\r\n'


def check_standard_dsk(data, geometry, backend, *, observations=None):
    # The existing container scope is the qualified uniform, single-sided
    # 40-track map. Match properties of the definition, not its identifier.
    if (geometry.get('sector_size'), geometry.get('tracks'),
            geometry.get('sectors_per_track'), geometry.get('offset')) != (512, 40, 10, 0):
        raise backend.Failure('unsupported_container', 'Standard DSK support requires a 40-track, single-sided 512 × 10 sector map.')
    if geometry['libdsk_format'] not in ('', 'ampro200', 'pcw200'):
        raise backend.Failure('unsupported_container', 'The LibDsk geometry does not match the supported standard DSK map.')
    track_size = 256 + 512 * 10
    if (len(data) != 256 + 40 * track_size or data[48:50] != bytes([40, 1])
            or int.from_bytes(data[50:52], 'little') != track_size):
        raise backend.Failure('image_incompatible', 'Standard DSK geometry or track size differs from the selected definition.')
    for track in range(40):
        start = 256 + track * track_size
        header = data[start:start + 256]
        if (header[:12] != b'Track-Info\r\n' or header[16:18] != bytes([track, 0])
                or header[20:22] != bytes([2, 10])):
            raise backend.Failure('image_incompatible', 'Invalid standard DSK track header.')
        for index in range(10):
            sector = 24 + index * 8
            if header[sector:sector + 6] != bytes([track, 0, index + 1, 2, 0, 0]):
                raise backend.Failure('unsupported_container', 'The DSK contains a different sector order or sector error flags.')
        if observations is not None:
            observations[track, 0] = tuple((header[26 + index * 8], 512) for index in range(10))


def raw_extent(data, geometry, backend):
    if geometry.get('boot_geometry'):
        return len(data)
    sector = geometry['sector_size']
    offset = geometry['offset']
    end = offset + sector * geometry['tracks'] * geometry['sectors_per_track']
    if end > MAX_IMAGE_BYTES:
        raise backend.Failure('unsupported_backend', 'The definition exceeds the 128 MiB working image limit.')
    if len(data) <= offset or (len(data) - offset) % sector or (not offset and len(data) > end):
        raise backend.Failure('image_size', 'The RAW image size is incompatible with the selected geometry.')
    return end


class SourceTracks(dict):
    """Source track addresses and sector descriptors collected during staging."""

    def __init__(self):
        super().__init__()
        self.imd_comment = b''
        self.imd_summary = None
        self.modes = {}
        self.densities = {}
        self.statuses = {}


def classify_comparison(request, backend):
    """Classify bounded batches of pairs joined by file identity or directory slot."""
    view, pairs = request.get('view'), request.get('pairs')
    if view not in ('files', 'directory') or not isinstance(pairs, list) or len(pairs) > 64:
        raise backend.Failure('invalid_request', 'Choose a comparison view and up to 64 pairs.')

    def digest(value):
        return (isinstance(value, str) and len(value) == 64
                and all(char in '0123456789abcdef' for char in value))

    definitions = request.get('left_definition'), request.get('right_definition')
    if not all(digest(value) for value in definitions):
        raise backend.Failure('invalid_request', 'Send both disk definition fingerprints.')
    same_definition = definitions[0] == definitions[1]

    def checked_extents(rows):
        if rows is None:
            return None
        fields = ('slot', 'extent', 'physical_extent', 'record_count')
        if not isinstance(rows, list) or any(
                not isinstance(row, dict)
                or any(type(row.get(field)) is not int or row[field] < 0 for field in fields)
                or not isinstance(row.get('pointers'), list) or len(row['pointers']) > 16
                or any(block is not None and (type(block) is not int or not 1 <= block <= 65535)
                       for block in row['pointers']) for row in rows):
            raise backend.Failure('invalid_request', 'Provide directory extents with ordered block pointers.')
        return rows

    def structure_changes(left, right):
        if left is None or right is None:
            return None

        def coverage(rows):
            return sorted((row['extent'], row['physical_extent'], row['record_count']) for row in rows)

        def allocation(rows):
            return sorted((row['physical_extent'], tuple(-1 if block is None else block
                          for block in row['pointers'])) for row in rows)

        # Ignore the ordinal in the extent view. Keep repeated records visible.
        return dict(extents_changed=coverage(left) != coverage(right),
                    slots_changed=sorted(row['slot'] for row in left) != sorted(row['slot'] for row in right),
                    allocation_changed=allocation(left) != allocation(right) if same_definition else None)

    def directory_signature(row):
        fields = ('kind', 'status', 'user', 'name', 'extension', 'extent', 'physical_extent',
                  'record_count', 'attributes')
        return tuple(row.get(field) for field in fields)

    results = []
    seen = set()
    for pair in pairs:
        if not isinstance(pair, dict):
            raise backend.Failure('invalid_request', 'Each comparison pair must be an object.')
        left, right = pair.get('left'), pair.get('right')
        sides = [side for side in (left, right) if side is not None]
        if not sides or not all(isinstance(side, dict) for side in sides):
            raise backend.Failure('invalid_request', 'Each pair must contain at least one comparison row.')
        if view == 'files':
            if not all(isinstance(side.get('name'), str) for side in sides):
                raise backend.Failure('invalid_request', 'File rows require a CP/M name.')
            keys = [backend.filename(side['name'], True) for side in sides]
            if any(type(side.get('size')) is not int or not 0 <= side['size'] <= MAX_IMAGE_BYTES
                   or type(side.get('attr')) is not int or not 0 <= side['attr'] <= 16383 for side in sides):
                raise backend.Failure('invalid_request', 'File rows require a size and CP/M attributes.')
        else:
            keys = [side.get('slot') for side in sides]
            if any(type(slot) is not int or not 0 <= slot <= 0x7fffffff for slot in keys):
                raise backend.Failure('invalid_request', 'Directory rows require a valid slot.')
        key = keys[0]
        if key in seen or any(item != key for item in keys):
            raise backend.Failure('invalid_request', 'Comparison identities must match and appear only once per batch.')
        seen.add(key)
        presence = 'removed' if right is None else 'added' if left is None else 'both'
        if view == 'directory':
            fields_changed = directory_signature(left) != directory_signature(right) if presence == 'both' else None
            has_pointers = presence == 'both' and (left.get('kind') == 'file' or right.get('kind') == 'file')
            allocation_changed = (left.get('pointers') != right.get('pointers')
                                  if has_pointers and same_definition else None)
            status = presence
            if presence == 'both':
                if fields_changed or allocation_changed:
                    status = 'changed'
                elif has_pointers and not same_definition:
                    status = 'unavailable'
                else:
                    status = 'identical'
            results.append(dict(slot=key, status=status, fields_changed=fields_changed,
                                allocation_changed=allocation_changed))
            continue

        result = dict(name=key, user=int(key[:2]), filename=key[2:], status=presence,
                      content_changed=None, attributes_changed=None, structure=None)
        if presence == 'both':
            attributes = left['attr'] != right['attr']
            content = None
            if left['size'] != right['size']:
                content = True
            elif digest(left.get('sha256')) and digest(right.get('sha256')):
                content = left['sha256'] != right['sha256']
            result.update(content_changed=content, attributes_changed=attributes,
                          structure=structure_changes(checked_extents(left.get('extents')),
                                                      checked_extents(right.get('extents'))),
                          status='unavailable' if content is None else
                                 'changed' if content or attributes else 'identical')
        results.append(result)
    key = 'name' if view == 'files' else 'slot'
    return dict(view=view, same_definition=same_definition, rows=sorted(results, key=lambda row: row[key]))


INTERRUPTED_TRIAL_ERRORS = frozenset({'timeout', 'backend_crash', 'backend_exit', 'protocol_invalid', 'output_limit'})


def side_order_incomplete(trials):
    return any(t['error'] in INTERRUPTED_TRIAL_ERRORS or t['consistency'] == 'unavailable' for t in trials)


def side_order_choice(trials):
    """Return the unique supported trial only after all competing checks finished."""
    from container_mapping import MappingProfileRequired
    if side_order_incomplete(trials):
        raise MappingProfileRequired('Side-order checks were incomplete. Retry the scan or select an explicit mapping profile.')
    accepted = [i for i, trial in enumerate(trials) if trial['accepted']]
    if len(accepted) != 1:
        reason = ('Ambiguous side order: multiple populated, structurally consistent interpretations remain.'
                  if accepted else 'No side order has both a populated directory and clean structural checks; an empty directory is insufficient evidence.')
        raise MappingProfileRequired(reason + ' Select an explicit mapping profile.')
    return accepted[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--helper', type=Path, required=True)
    parser.add_argument('--definition-store', type=Path,
                        default=Path.home() / '.cpmimage' / 'disk-formats')
    args = parser.parse_args()
    sys.path.insert(0, str(args.root / 'experiments/process-comparison'))
    sys.path.insert(0, str(args.root / 'prototype'))
    import catalogue
    from imd_inspection import decode_imd, description as describe_imd, export_head, export_complete_double_sided, export_mixed_boot_view, export_filesystem_head_view, ImdError
    from container_mapping import MappingError, MappingProfileRequired, PhysicalMapping, imd_header_timestamp, imd_summary, inspect_imd, transfer_dmk, dmk_template, replace_imd_comment, verify_jv3, derive_mapping, strict_profile, update_imd_payloads, side_order_candidates, side_track_orders, is_outback_order
    from publication import fingerprint as file_hash, publish, recovery_directory, require_recovery_clear
    from source_ownership import Ownership, OwnershipError, identity, native_lock
    from disk_format_store import DefinitionStore, DefinitionStoreError, atomic_write, encode_record
    store = DefinitionStore(args.definition_store)
    import adapters as backend
    backend.HELPER = args.helper.resolve()
    bundled_path = args.root / 'fixtures/diskdefs'
    definitions = catalogue.definitions(catalogue.read_text(bundled_path), bundled=True)
    definitions['amstrad'] = ''
    base_definitions = definitions.copy()
    saved_loaded = False
    bundled_active = True
    definition_layouts = {}
    definition_records = {}
    metadata = json.loads((args.root / 'fixtures/diskdefs-metadata.json').read_text(encoding='utf-8'))
    provenance_path = args.root / 'fixtures/diskdefs-provenance.json'
    provenance = json.loads(provenance_path.read_text(encoding='utf-8')) if provenance_path.exists() else {}
    catalogue_provenance = provenance.get('entries', {})
    reading_profiles = provenance.get('reading_profiles', {})
    verified_captures = provenance.get('verified_captures', {})
    layout_aliases = provenance.get('layout_aliases', {})
    # Keep old names out of all enumeration, recognition and ranking paths.
    # An explicit lookup uses its own original text, hash and evidence.
    def active_aliases(blocks, bundled):
        if not bundled:
            return {}
        return {name: item for name, item in layout_aliases.items()
                if name not in blocks and item['target'] in blocks
                and catalogue.digest(blocks[item['target']]) == item['target_sha256']
                and catalogue.digest(item['definition']) == item['definition_sha256']}

    def lookup(name):
        if not isinstance(name, str):
            return None
        if name in definitions:
            return definitions[name]
        return active_aliases(definitions, bundled_active).get(name, {}).get('definition')

    bundled_identifiers = set(definitions) | catalogue_provenance.keys() | layout_aliases.keys()
    bundled_identifiers.update('22disk-' + code.lower() for item in catalogue_provenance.values()
                               if item.get('research_only') for code in item.get('kraemer_aliases', ()))

    def catalogue_links(blocks, bundled):
        peers = catalogue.raw_peers(provenance.get('raw_pairs', ()), blocks) if bundled else {}
        return active_aliases(blocks, bundled), peers, bundled

    def provenance_for(name, text, detailed=False, links=None):
        aliases, peers, using_bundle = links if links is not None else catalogue_links(definitions, bundled_active)
        bundled = catalogue_provenance.get(name) or layout_aliases.get(name)
        record = catalogue.catalogue_status(text, bundled)
        result = {key: record[key] for key in ('status','origin','capability_findings','kraemer_aliases','scopy_aliases') if key in record}
        checks = record.get('container_checks', {}) if using_bundle else {}
        if checks:
            result['container_checks'] = checks
        result['summary'] = catalogue.evidence_summary(record, checks)
        result['source_notes'] = record.get('source_notes', [])[:4]
        if detailed:
            result['source_notes'] = record.get('source_notes', [])
            result['evidence'] = record.get('evidence', [])
        result['source_notes'] = result['source_notes'] + record.get('scopy_notes', [])
        if record is bundled:
            if name in peers:
                peer = peers[name]
                result['raw_peer'] = peer
                result['source_notes'] += [
                    f"Shares RAW parameters with {peer['id']} ({peer['peer_label']}). "
                    "Each name retains its own verification and physical description.",
                    peer['source'], peer['note']]
            for alias, item in aliases.items():
                if item['target'] != name:
                    continue
                result.setdefault('layout_aliases', []).append(dict(
                    id=alias, display_name=item['display_name'], status=item['status'],
                    definition_sha256=item['definition_sha256']))
                status = item['status'].replace('_', ' ')
                result['source_notes'].append(f"Layout alias {alias} ({item['display_name']}) — {status}.")
                result['source_notes'].extend(item.get('scopy_notes', []))
            if name in aliases:
                result['layout_target'] = aliases[name]['target']
        if bundled and bundled['definition_sha256'] != catalogue.digest(text):
            result['summary'] += ' This saved or external definition overrides a bundled identifier; bundled verification does not transfer.'
        return result

    def research_rows():
        if not bundled_active:
            return []
        links = catalogue_links(definitions, bundled_active)
        return [dict(id=name, display_name=record.get('display_name', name),
                     research_only=record.get('research_only', False),
                     catalogue_status=provenance_for(name, record['definition'], links=links), executable=False,
                     compatibility=dict(plausible=False, reason='; '.join(record['capability_findings'])))
                for name, record in sorted(catalogue_provenance.items())
                if not record['executable'] and name not in definitions]

    from content_evidence import load_signatures,manifest_matches,shortlist,geometry_key
    try:known_signatures=load_signatures(args.root/'fixtures/known-file-signatures.json')
    except (OSError,ValueError,KeyError,TypeError):known_signatures={}
    descriptions = {}
    # Only internal command construction can select this guard; never a request.
    def guard(argv):
        if os.name == 'nt':
            return argv
        # The short-lived guard needs only the standard library. Skip site
        # initialization for each candidate without changing the broker runtime.
        return [sys.executable, '-I', '-B', '-S', str(args.root / 'prototype/helper_guard.py'), str(os.getpid()), *argv]

    def adapter():
        return backend.Adapter('helper', timeout=10, cancel=stop, fault=guard, read_only=True)

    stop = threading.Event()
    output_lock = threading.Lock()
    snapshot = None
    session = None
    td0_inspection = None
    imd_inspection = None
    imd_conversion = None
    capture_cache = {}
    physical_comparison = None
    investigation = None
    reading_hypotheses = {}
    worker = None
    active_id = None
    completed = threading.Event()

    def emit(value):
        with output_lock:
            print(json.dumps(value), flush=True)

    def respond(value):
        # Publish completion before the reply; the client may immediately send again.
        completed.set()
        emit(value)

    def read_image(path):
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0))
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_IMAGE_BYTES:
                raise backend.Failure('input_limit', 'Choose a regular disk-image file no larger than 128 MiB.')
            data = stream.read(MAX_IMAGE_BYTES + 1)
        if len(data) > MAX_IMAGE_BYTES:
            raise backend.Failure('input_limit', 'Image exceeds the 128 MiB working image limit.')
        return data

    def working_revision(request):
        if not session or request.get('session') != session['token']:
            raise backend.Failure('stale_session', 'Open an image first.')
        # Working-image edits publish by replacement. Include the mount and file
        # identity so a page cannot be resumed after an edit, format switch or Discard.
        info = session['image'].stat()
        definition_hash = catalogue.digest(session['definitions'])
        revision = hashlib.sha256(repr((
            session['token'], definition_hash, info.st_dev, info.st_ino, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns, session['dirty'],
        )).encode('ascii')).hexdigest()
        if request.get('revision', revision) != revision:
            raise backend.Failure('stale_revision', 'The working image changed. Reload the results.')
        return dict(revision=revision, format=session['format'],
                    definition_sha256=definition_hash, dirty=session['dirty'])

    def source_inventory():
        from physical_comparison import inspection_inventory
        provenance = session['source_metadata'][0]
        original = Path(session.get('archive_source') or session['source'])
        payload = read_image(original)
        if hashlib.sha256(payload).hexdigest() != provenance['sha256']:
            raise backend.Failure('source_changed', 'The original source changed. Reopen it before inspecting.')
        if 'physical_inventory' not in session:
            with tempfile.TemporaryDirectory(prefix='cpmimage-source-inventory-') as temp:
                session['physical_inventory'] = inspection_inventory(payload, provenance['container'], Path(temp), adapter().native)
        tracks, summary = session['physical_inventory']
        return original, tracks, summary

    def mixed_links(tracks, revision):
        from physical_comparison import mixed_physical_map
        cached = session.get('mixed_links')
        if cached is None or cached[0] != revision:
            layout = mixed_physical_map(tracks, session['mixed_view'], session['geometry'], read_image(session['image']))
            session['mixed_links'] = revision, layout
        return session['mixed_links'][1]

    def comparison_files(context, rid):
        cached = session.get('comparison_files')
        if cached is not None and cached[0] == context['revision']:
            return cached[1]
        reply = adapter().request(dict(v=1, id=rid, op='list', image=str(session['image']),
                                       format=session['format'], container='raw'),
                                  defs_override=session['definitions'])
        if not reply['ok']:
            raise backend.Failure(reply['error'], reply.get('message', ''))
        listing = reply['result']
        result = dict(files={row['name']: {key: row[key] for key in ('name', 'size', 'attr')}
                             for row in listing['entries']},
                      free_bytes=listing.get('free_bytes'), total_bytes=listing.get('total_bytes'))
        session['comparison_files'] = context['revision'], result
        return result

    def install_system_tracks(image, geometry, path, pad):
        start = geometry.get('offset', 0)
        size = geometry.get('boot_sectors', 0) * geometry.get('sector_size', 0)
        if not size or start + size > image.stat().st_size:
            raise backend.Failure('unsupported_backend', 'No accessible reserved system-track region.')
        with Path(path).open('rb') as stream:
            data = stream.read(size + 1)
        if len(data) > size:
            raise backend.Failure('input_limit', 'System-track input exceeds the reserved region.')
        if len(data) < size and not pad:
            raise backend.Failure('padding_required', 'Confirm E5 padding of the short system-track input.')
        with image.open('r+b') as stream:
            stream.seek(start)
            stream.write(data.ljust(size, b'\xe5'))

    def describe(fmt, definition, directory):
        key = (fmt, catalogue.digest(definition))
        if key not in descriptions:
            (directory / 'diskdefs').write_text(definition, encoding='utf-8')
            descriptions[key] = adapter().native(directory, 'describe', fmt)
        return descriptions[key]

    def validate_catalogue(blocks, bundled=None):
        rows = []
        links = catalogue_links(blocks, bundled_active if bundled is None else bundled)
        with tempfile.TemporaryDirectory(prefix='cpmimage-catalogue-') as temp:
            directory = Path(temp)
            (directory / 'diskdefs').write_text(''.join(blocks.values()), encoding='utf-8')
            identifiers = list(blocks)
            for start in range(0, len(identifiers), 32):
                chunk = identifiers[start:start + 32]
                parsed = adapter().native(directory, 'describe-catalogue', *chunk)['definitions']
                if not isinstance(parsed, list) or len(parsed) != len(chunk):
                    raise backend.Failure("protocol_invalid", "Incomplete disk definition response.")
                for fmt, geometry in zip(chunk, parsed):
                    digest = catalogue.digest(blocks[fmt])
                    descriptions[fmt, digest] = geometry
                    manufacturer, model, family = metadata.get(fmt, ('', '', ''))
                    rows.append(dict(id=fmt, manufacturer=manufacturer, model=model, family=family,
                                     definition_sha256=digest, geometry=geometry, catalogue_status=provenance_for(fmt, blocks[fmt], links=links)))
        return sorted(rows, key=lambda row: (row['id'].casefold(), row['id']))

    def resolve_sidecar(source, directory):
        path = None
        try:
            path=source.with_name(source.name+'.cpmformat.json')
            if path.exists():
                contents=read_image(path)
                if len(contents)>2*1024*1024:raise backend.Failure('invalid_sidecar','Interpretation record exceeds the storage limit.')
                record=json.loads(contents);rendered=render_record(record)
                if record.get('schema_version') not in (2,3,4,5) or not record.get('layout'):raise backend.Failure('invalid_sidecar','Expected a physical interpretation record (version 2, 3, 4 or 5).')
                definition_layouts[rendered.identifier,rendered.revision]=record['layout']
                definition_records[rendered.identifier,rendered.revision]=record
                return rendered.identifier,rendered.text,describe(rendered.identifier,rendered.text,directory)
            path = catalogue.sidecar(source)
            if path is None:
                return None
            blocks = catalogue.definitions(catalogue.read_text(path))
            if len(blocks) != 1:
                raise catalogue.CatalogueError('An FDF must contain exactly one standalone definition.')
            fmt, definition = next(iter(blocks.items()))
            geometry = describe(fmt, definition, directory)
        except (OSError, ValueError, catalogue.CatalogueError, backend.Failure) as error:
            if isinstance(error, backend.Failure) and error.code == 'cancelled':
                raise
            raise backend.Failure('invalid_sidecar', f'{path.name if path else source.name}: {error}') from error
        return fmt, definition, geometry

    structured = ('imd', 'jv3', 'dmk')

    def image_container(source, data, requested=None):
        if source.suffix.lower() == '.td0':
            return 'td0'
        if requested:
            return requested
        if data.startswith(DSK_MAGIC):
            return 'dsk'
        if data.startswith(b'IMD '):
            return 'imd'
        extension = source.suffix.lower().lstrip('.')
        return extension if extension in structured else 'raw'

    def select_side_order(candidates, write_candidate, raw, directory, interpretation, geometry,
                          first_sector_id, mapping_details=None):
        fmt, definition = interpretation
        trials = []
        for order, candidate in candidates:
            if stop.is_set(): raise backend.Failure('cancelled')
            write_candidate(candidate)
            probe = adapter().request(dict(v=1,id='side-order',op='list',image=str(raw),
                                           format=fmt,container='raw'),defs_override=definition)
            if stop.is_set() or probe.get('error') == 'cancelled': raise backend.Failure('cancelled')
            entries = probe.get('result',{}).get('entries',[]) if probe['ok'] else []
            quality, findings = consistency_evidence(raw,fmt,definition,directory) if entries else ('not checked',0)
            positive = bool(probe['ok'] and entries and quality == 'clean')
            trials.append(dict(order=order,files=len(entries),directory='populated' if entries else 'empty' if probe['ok'] else 'failed',
                               consistency=quality,findings=findings,accepted=positive,
                               error=probe.get('error') if not probe['ok'] else None))
        if mapping_details is not None: mapping_details['side_order_trials'] = trials
        order,candidate = candidates[side_order_choice(trials)]
        if mapping_details is not None:
            mapping_details.update(mapping_rule='general_side_order',side_order=order,
                mapping_basis=dict(track_order=order,sector_order='ascending_id',
                                   first_sector_id=first_sector_id,filesystem_skew=geometry.get('skew',0)))
        return candidate

    def mapped_image(container, source, data, geometry, directory, raw, *, proposed_profile=None, observations=None, mapping_details=None, interpretation=None):
        profile = source.with_name(source.name + '.mapping.json')
        try:
            if proposed_profile is not None:
                mapping = PhysicalMapping.from_profile(proposed_profile, geometry)
                mapping_source = 'proposed'
            else:
                try:
                    legacy_profile=json.loads(catalogue.read_text(profile))
                    if 'recorded_heads' in legacy_profile:
                        raise MappingError('Recorded head labels require a saved version-5 definition.')
                    if 'complement_data' in legacy_profile:raise MappingError('Complemented data requires a saved version-3 definition, not a legacy mapping sidecar.')
                    mapping = PhysicalMapping.from_profile(legacy_profile, geometry)
                    mapping_source = 'sidecar'
                except FileNotFoundError:
                    try:
                        mapping = derive_mapping(container, data, geometry)
                    except MappingProfileRequired:
                        if container != 'imd' or interpretation is None: raise
                        candidates = side_order_candidates(data,geometry)
                        mapping = select_side_order(candidates,
                            lambda candidate: transfer(container,candidate,directory,raw,data,False),
                            raw,directory,interpretation,geometry,candidates[0][1].tracks[0].sectors[0],mapping_details)
                    mapping_source = 'inferred'
            if mapping.recorded_heads and container != 'imd':
                raise MappingError('Recorded head verification requires an IMD capture.')
            if mapping_details is not None:
                mapping_details['mapping_source'] = mapping_source
                if mapping.complement_data:mapping_details['interpretation']=dict(complement_data=True,transform_order=['physical_track_and_sector_slots','payload_complement','filesystem_skew'])
            if container == 'dmk':
                def observe(cylinder, head, sectors):
                    observations[cylinder, head] = sectors
                raw.write_bytes(transfer_dmk(data, mapping, observe=observe if observations is not None else None))
                return mapping
            if container == 'imd':
                inventory, comment = inspect_imd(
                    data, statuses=observations.statuses if observations is not None else None,
                    mapping=mapping, raw=raw if mapping.recorded_heads else None)
                if observations is not None:
                    for key, track in inventory.items():
                        observations[key] = tuple((sector, track.size) for sector in track.sectors)
                    observations.imd_comment = comment
                    observations.imd_summary = imd_summary(inventory)
                    observations.modes = {key: track.mode for key, track in inventory.items()}
                if mapping.recorded_heads:
                    if mapping_details is not None:
                        mapping_details['recorded_heads'] = list(mapping.recorded_heads)
                    return mapping
            if container == 'jv3':
                inventory = verify_jv3(data, mapping)
                if observations is not None:
                    tracks = {}
                    for (cylinder, head, sector), (size, mfm) in inventory.items():
                        tracks.setdefault((cylinder, head), []).append((sector, size))
                        observations.densities[cylinder, head, sector] = 'mfm' if mfm else 'fm'
                    observations.update((key, tuple(sectors)) for key, sectors in tracks.items())
            transfer(container, mapping, directory, raw, data, False)
            return mapping
        except (MappingError, OSError, ValueError) as error:
            raise backend.Failure('physical_mapping', f'{profile.name}: {error}') from error

    def require_separate_archive(session, destination):
        archive = session.get('archive_source')
        if archive and (destination.resolve() == archive.resolve()
                        or (destination.exists() and identity(destination.stat()) == session['archive_identity'])):
            raise backend.Failure('invalid_destination', 'Choose a destination separate from the original source image.')

    teledisk_inventory_cache={}
    def teledisk_inventory(data, directory):
        if data[:2] not in (b'TD', b'td'):
            raise backend.Failure('teledisk', 'The file has no TeleDisk signature.')
        key=hashlib.sha256(data).digest()
        if key in teledisk_inventory_cache:return teledisk_inventory_cache[key]
        archive = directory / 'source.td0'
        records = directory / 'td0-records'
        archive.write_bytes(data)
        adapter().native(directory, 'teledisk-records', archive, records)
        inventory = {}
        with records.open('rb') as stream:
            while header := stream.read(5):
                if len(header) != 5:
                    raise backend.Failure('teledisk', 'Incomplete TeleDisk sector inventory.')
                cylinder, head, sector = header[:3]
                size = int.from_bytes(header[3:], 'little')
                payload = stream.read(size)
                track = inventory.setdefault((cylinder, head), {})
                if len(payload) != size or not size or sector in track:
                    raise backend.Failure('teledisk', 'Invalid or duplicate TeleDisk sector.')
                track[sector] = payload
        teledisk_inventory_cache.clear();teledisk_inventory_cache[key]=inventory
        return inventory

    def teledisk_raw(source, inventory, geometry, raw, *, verified_order=None, interpretation=None, mapping_details=None):
        profile = source.with_name(source.name + '.mapping.json')
        try:
            count = geometry['sectors_per_track']
            size = geometry['sector_size']
            if (len(inventory) == 2*geometry['tracks'] and count % 2 == 0
                    and set(inventory) == {(c,h) for c in range(geometry['tracks']) for h in (0,1)}):
                count //= 2
            elif len(inventory) != geometry['tracks']:
                raise MappingError('TeleDisk tracks do not match the selected RAW definition.')
            if geometry.get('boot_geometry') or geometry['offset']:
                raise MappingError('TeleDisk tracks do not match the selected RAW definition.')
            if profile.is_file():
                mapping = PhysicalMapping.from_profile(json.loads(catalogue.read_text(profile)), geometry)
                if mapping.recorded_heads:
                    raise MappingError('Recorded head labels cannot be supplied by a legacy mapping.')
                order = [(t.cylinder, t.head, t.sectors) for t in mapping.tracks]
                mapping_source = 'sidecar'
            else:
                first = inventory.get((0, 0), {})
                ids = tuple(sorted(first))
                if (set(inventory) == {(c,0) for c in range(geometry['tracks'])}
                        and ids in (tuple(range(count)),tuple(range(1,count+1)))):
                    order = [(c,0,ids) for c in range(geometry['tracks'])]
                else:
                    if interpretation is None:
                        raise MappingProfileRequired(f'Multi-sided or nonstandard TD0 layouts require {profile.name}.')
                    if (not ids or len(ids)!=count or ids!=tuple(range(ids[0],ids[0]+count))
                            or any(tuple(sorted(sectors))!=ids or any(len(payload)!=size for payload in sectors.values())
                                   for sectors in inventory.values())):
                        raise MappingProfileRequired('Side-order trials need uniform sector sizes and contiguous recorded IDs.')
                    candidates = [(label,[(c,h,ids) for c,h in addresses]) for label,addresses in side_track_orders(inventory)]
                    def write_candidate(candidate):
                        raw.write_bytes(b''.join(inventory[c,h][sid] for c,h,slots in candidate for sid in slots))
                    order = select_side_order(candidates,write_candidate,raw,raw.parent,interpretation,geometry,ids[0],mapping_details)
                mapping_source = 'inferred'
            for cylinder, head, ids in order:
                sectors = inventory.get((cylinder, head), {})
                if set(sectors) != set(ids) or any(len(payload) != size for payload in sectors.values()):
                    raise MappingError(f'TeleDisk sectors do not match RAW geometry on track {cylinder}/{head}.')
            with raw.open('wb') as stream:
                for cylinder, head, ids in order:
                    for sector in ids:
                        stream.write(inventory[cylinder, head][sector])
            if verified_order is not None:
                verified_order.extend(order)
            return mapping_source
        except (OSError, ValueError, MappingError) as error:
            detail=str(error)
            if not detail.startswith(profile.name+':'):detail=profile.name+': '+detail
            raise backend.Failure('physical_mapping', detail) from error

    def transfer(container, mapping, directory, raw, data, writing):
        map_path = directory / 'disk.map'
        map_path.write_text(''.join(
            ' '.join(map(str, (t.cylinder, t.head, t.mode, t.size, len(t.sectors), *t.sectors))) + '\n'
            for t in mapping.tracks), encoding='ascii')
        encoded = directory / ('image.' + container)
        if not writing:
            encoded.write_bytes(data)
        physical_raw=raw
        if writing and mapping.complement_data:
            physical_raw=directory/'encoded-payload.raw';physical_raw.write_bytes(mapping.interpret_payload(raw.read_bytes()))
        adapter().native(directory, 'mapped-write' if writing else 'mapped-read',
                         container, map_path, physical_raw, encoded)
        if not writing and mapping.complement_data:raw.write_bytes(mapping.interpret_payload(raw.read_bytes()))
        return encoded

    def raw_layout_view(data, hypothesis, geometry, directory, raw, interpretation, details=None):
        from raw_layout import layout_candidates
        try:
            candidates = layout_candidates(data,hypothesis,geometry)
            chosen = select_side_order(candidates,raw.write_bytes,raw,directory,interpretation,geometry,
                                       None,details)
        except (ValueError, MappingError) as error:
            raise backend.Failure('raw_layout',str(error)) from error
        raw.write_bytes(chosen)
        if details is not None:
            details.update(kind='raw_layout_hypothesis',hypothesis=hypothesis,
                           mapping_rule='raw_layout_trials',reordered=chosen != data)
        return chosen

    def stage_image(source, data, container, geometry, directory, *, proposed_profile=None, observations=None, interpretation=None, raw_layout=None):
        if container not in ('raw', 'dsk', *structured):
            raise backend.Failure('unsupported_container', 'Select RAW or standard CPCEMU DSK.')
        if data.startswith(b'EXTENDED CPC DSK File'):
            raise backend.Failure('unsupported_container', 'Extended CPCEMU DSK is outside the supported container scope.')
        if data.startswith(DSK_MAGIC) != (container == 'dsk'):
            raise backend.Failure('container_mismatch', 'The image header does not match the selected container.')
        image = directory / 'image.raw'
        mapping = None
        if container in structured:
            mapping = mapped_image(container, source, data, geometry, directory, image,
                                   proposed_profile=proposed_profile, observations=observations, interpretation=interpretation)
            end = image.stat().st_size
        elif container == 'dsk':
            check_standard_dsk(data, geometry, backend, observations=observations)
            encoded = directory / 'source.dsk'
            encoded.write_bytes(data)
            adapter().native(directory, 'decode', encoded, image)
            end = image.stat().st_size
        else:
            end = raw_extent(data, geometry, backend)
            if raw_layout:
                raw_layout_view(data,raw_layout,geometry,directory,image,interpretation)
            else:
                image.write_bytes(data)
        return image, mapping, end

    def extraction_manifest(raw,fmt,definition,entries,directory):
        (directory/'diskdefs').write_text(definition,encoding='utf-8');manifest=[]
        for entry in sorted(entries,key=lambda e:e['name']):
            if stop.is_set():raise backend.Failure('cancelled')
            out=directory/'verify-file';out.unlink(missing_ok=True)
            digest=adapter().export(raw,fmt,'raw',directory,entry['name'],out,entry)
            manifest.append(dict(name=entry['name'],bytes=entry['size'],sha256=digest));out.unlink()
        return manifest

    extraction_cache={}
    def complete_extraction(raw,fmt,definition,entries,directory):
        if len(entries)>256 or sum(e['size'] for e in entries)>64*1024*1024:
            raise backend.Failure('verification_limit','Complete extraction exceeds this investigation budget.')
        geometry=describe(fmt,definition,directory)
        key=(hashlib.sha256(raw.read_bytes()).digest(),json.dumps(geometry,sort_keys=True),
             tuple(sorted((e['name'],e['size']) for e in entries)))
        if stop.is_set():raise backend.Failure('cancelled')
        if key in extraction_cache:return dict(extraction_cache[key])
        manifest=extraction_manifest(raw,fmt,definition,entries,directory)
        result=dict(status='complete',files=len(entries),bytes=sum(e['size'] for e in entries),
            manifest_sha256=hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest())
        result['content_evidence']=manifest_matches(manifest,known_signatures)
        # Historical reference manifests use lowercase, unprefixed user-zero names.
        files = {e['name'][2:].lower(): [e['bytes'], e['sha256']] for e in manifest if e['name'].startswith('00')}
        if len(files) == len(manifest):
            result['user_zero_manifest_sha256'] = hashlib.sha256(
                json.dumps(files, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        if len(extraction_cache)>=128:extraction_cache.clear()
        extraction_cache[key]=dict(result)
        return result

    content_cache={}
    def candidate_content(raw,fmt,definition,geometry,entries,evaluation,directory,budget):
        verified=evaluation.get('file_verification',{}).get('content_evidence')
        if verified is not None:return verified
        if evaluation.get('recovery_exports') is not None:
            hashes=evaluation['recovery_exports']
            return manifest_matches([dict(name=e['name'],bytes=e['size'],sha256=hashes[e['name']])
                                     for e in entries if e['name'] in hashes],known_signatures)
        selected=shortlist(entries,known_signatures);manifest=[]
        if not selected:return manifest_matches([],known_signatures)
        digest=hashlib.sha256(raw.read_bytes()).digest();mapping=geometry_key(geometry)
        for entry in selected:
            key=(digest,mapping,entry['name'],entry['size'])
            if key not in content_cache:
                if budget[0]<=0 or budget[1]<entry['size']:continue
                budget[0]-=1;budget[1]-=entry['size']
                target=directory/'signature-file';target.unlink(missing_ok=True)
                try:sha=adapter().export(raw,fmt,'raw',directory,entry['name'],target,entry)
                except backend.Failure as error:
                    if error.code=='cancelled':raise
                    continue
                finally:target.unlink(missing_ok=True)
                if len(content_cache)>=128:content_cache.clear()
                content_cache[key]=sha
            manifest.append(dict(name=entry['name'],bytes=entry['size'],sha256=content_cache[key]))
        return manifest_matches(manifest,known_signatures)

    address_conventions={}
    def recorded_head_convention(data,container,directory):
        key=(container,hashlib.sha256(data).digest())
        if key in address_conventions:return address_conventions[key]
        tracks=[]
        if container=='imd':
            decoded=decode_imd(data)
            tracks=[dict(cylinder=t['cylinder'],head=t['head'],sectors=[dict(s,healthy=s['code'] in (1,2,3,4)) for s in t['sectors']]) for t in decoded['tracks']]
        elif container=='td0':
            from teledisk_inspection import decode_inventory
            archive=directory/'address-source.td0';out=directory/'address-records';archive.write_bytes(data)
            adapter().native(directory,'teledisk-inspect',archive,out)
            decoded=decode_inventory(out.read_bytes());payloads={row['index']:payload for row,payload in decoded['records']}
            findings={(row['cylinder'],row['head']):row['findings'] for row in decoded['summary']}
            for (c,h),rows in decoded['tracks'].items():
                tracks.append(dict(cylinder=c,head=h,sectors=[dict(id=row['id'],size=row['size'],cylinder=row['id_cylinder'],head=row['id_head'],payload=payloads[row['index']],healthy=not (row['flags'] & ~4) and row['archive_checksum']=='Pass' and not findings[c,h] and not any('checksum' in reason for reason in row['reasons'])) for row in rows]))
        from address_convention import convention_tracks
        qualified=convention_tracks(tracks)
        # Retain only the current source's result; do not accumulate capture payloads.
        address_conventions.clear();address_conventions[key]=qualified
        return qualified

    recovery_cache={}
    def recovery_tracks(data,container,directory):
        if container == 'raw':
            return []  # No physical records to decode or cache.
        key=(container,hashlib.sha256(data).digest())
        if key in recovery_cache:return recovery_cache[key]
        tracks=[]
        if container=='td0':
            from teledisk_inspection import decode_inventory
            archive=directory/'recovery-source.td0';out=directory/'recovery-records';archive.write_bytes(data)
            adapter().native(directory,'teledisk-inspect',archive,out)
            decoded=decode_inventory(out.read_bytes());track_ok={(t['cylinder'],t['head']):not t['findings'] for t in decoded['summary']}
            for (c,h),rows in decoded['tracks'].items():
                sectors=[]
                for row in rows:
                    payload=decoded['records'][row['index']][1]
                    healthy=not (row['flags'] & ~4) and row['archive_checksum']=='Pass' and track_ok[c,h] and (row['id_cylinder'],row['id_head'])==(c,h)
                    sectors.append(dict(id=row['id'],size=row['size'],payload=payload,healthy=healthy,recorded_cylinder=row['id_cylinder'],recorded_head=row['id_head'],identified=not bool(row['flags'] & 0x40),deleted=bool(row['flags'] & 4),payload_healthy=not (row['flags'] & ~0x44) and row['archive_checksum']=='Pass' and track_ok[c,h]))
                tracks.append(dict(cylinder=c,head=h,sectors=sectors))
        elif container=='imd':
            decoded=decode_imd(data)
            for t in decoded['tracks']:
                sectors=[dict(s,healthy=s['code'] in (1,2,3,4) and (s['cylinder'],s['head'])==(t['cylinder'],t['head']),recorded_cylinder=s['cylinder'],recorded_head=s['head'],identified=True,deleted=s['code'] in (3,4,7,8),payload_healthy=s['code'] in (1,2,3,4)) for s in t['sectors']]
                tracks.append(dict(cylinder=t['cylinder'],head=t['head'],sectors=sectors))
        recovery_cache.clear();recovery_cache[key]=tracks
        return tracks

    linked_capture_cache={}
    def linked_raw_capture(source,data,directory):
        """Use sibling metadata only after proving a full byte-for-byte RAW match.

        A matching filename alone is never evidence of a sector mapping. Only
        fully recorded payloads can establish the flattening relationship.
        """
        inputs=[]
        for suffix,kind in (('.td0','td0'),('.imd','imd'),('.TD0','td0'),('.IMD','imd')):
            sibling=source.with_suffix(suffix)
            if sibling.is_file() and all(sibling!=p for p,k,b in inputs):
                inputs.append((sibling,kind,read_image(sibling)))
        if not inputs:
            return None  # Avoid hashing an unpaired RAW image for every candidate.
        key=(str(source),hashlib.sha256(data).digest(),tuple((str(p),hashlib.sha256(b).digest()) for p,k,b in inputs))
        if key in linked_capture_cache:return linked_capture_cache[key]
        linked_capture_cache.clear();linked_capture_cache[key]=None
        for sibling,kind,payload in inputs:
            try:tracks=recovery_tracks(payload,kind,directory)
            except (backend.Failure,ValueError) as error:
                if getattr(error,'code',None)=='cancelled':raise
                continue
            ordered=[row for t in sorted(tracks,key=lambda t:(t['cylinder'],t['head'])) for row in sorted(t['sectors'],key=lambda row:row['id'])]
            if not ordered or any(len(row['payload'])!=row['size'] for row in ordered):continue
            if b''.join(row['payload'] for row in ordered)!=data:continue
            result=dict(tracks=tracks,path=str(sibling),container=kind,sha256=hashlib.sha256(payload).hexdigest(),raw_sha256=hashlib.sha256(data).hexdigest())
            linked_capture_cache[key]=result
            return result
        return None

    linked_imd_cache={}
    def linked_imd_capture(source,data,directory):
        # A converted IMD loses TD0's missing-ID flag. Reuse that evidence only
        # after matching every recorded address, byte and payload-health state.
        from collections import Counter
        sibling=next((source.with_suffix(ext) for ext in ('.td0','.TD0') if source.with_suffix(ext).is_file()),None)
        if sibling is None:return None
        original=read_image(sibling)
        key=(str(source),hashlib.sha256(data).digest(),hashlib.sha256(original).hexdigest())
        if key in linked_imd_cache:return linked_imd_cache[key]
        linked_imd_cache.clear();linked_imd_cache[key]=None
        try:anchor=recovery_tracks(original,'td0',directory)
        except (backend.Failure,ValueError) as error:
            if getattr(error,'code',None)=='cancelled':raise
            return None
        actual=recovery_tracks(data,'imd',directory)
        def signature(values):
            return Counter((t['cylinder'],t['head'],r['id'],r['size'],r['recorded_cylinder'],r['recorded_head'],r['payload'],r['payload_healthy'],r.get('deleted',False)) for t in values for r in t['sectors'])
        if (sorted((t['cylinder'],t['head'],len(t['sectors'])) for t in anchor)!=sorted((t['cylinder'],t['head'],len(t['sectors'])) for t in actual)
                or signature(anchor)!=signature(actual)):return None
        result=dict(tracks=anchor,path=str(sibling),container='td0',sha256=hashlib.sha256(original).hexdigest(),imd_sha256=hashlib.sha256(data).hexdigest())
        linked_imd_cache[key]=result
        return result

    extent_cache={}
    def bounded_capture_extent(source,data,container,directory):
        from capture_extent import unaddressed_tail,parameter_bounded_region,unused_head_region,repeated_terminal_region
        linked=None
        if container=='raw':
            linked=linked_raw_capture(source,data,directory)
            if not linked:return None
            tracks=linked['tracks']
        elif container=='td0':
            tracks=recovery_tracks(data,container,directory)
        elif container=='imd':
            linked=linked_imd_capture(source,data,directory)
            if not linked:return None
            tracks=linked['tracks']
        else:return None
        key=(str(source),container,hashlib.sha256(data).digest(),linked['sha256'] if linked else None)
        if key in extent_cache:return extent_cache[key]
        qualified=unaddressed_tail(tracks) or parameter_bounded_region(tracks) or unused_head_region(tracks) or repeated_terminal_region(tracks)
        if qualified and linked:qualified['linked_capture']={k:v for k,v in linked.items() if k!='tracks'}
        extent_cache.clear();extent_cache[key]=qualified
        return qualified

    def _source_parameter_evidence(source,data,container,directory):
        from capture_extent import complete_uniform_region,empty_terminal_region,mixed_boot_shape
        from dpb_probe import parameter_tables,raw_parameter_tables,with_offset_views
        linked=linked_raw_capture(source,data,directory) if container=='raw' else linked_imd_capture(source,data,directory) if container=='imd' else None
        if container=='raw' and not linked:return raw_parameter_tables(data)
        if container not in ('raw','td0','imd'):return []
        tracks=linked['tracks'] if linked else recovery_tracks(data,container,directory)
        region=bounded_capture_extent(source,data,container,directory) or complete_uniform_region(tracks) or empty_terminal_region(tracks)
        if region:
            rows=region['recorded'];payload=b''.join(t['payload'] for t in sorted(rows,key=lambda t:(t['cylinder'],t['head'])))
            return with_offset_views(parameter_tables(payload,len(rows),len(rows[0]['ids']),rows[0]['size']),rows)
        mixed=mixed_boot_shape(tracks)
        if mixed:
            rows=mixed.get('filtered_tracks',tracks)
            fragments=[dict(cylinder=t['cylinder'],head=t['head'],payload=b''.join(r['payload'] for r in sorted(t['sectors'],key=lambda r:r['id']))) for t in sorted(rows,key=lambda t:(t['cylinder'],t['head']))]
            payload=b''.join(t['payload'] for t in fragments)
            return with_offset_views(parameter_tables(payload,*mixed['shape']),fragments)
        return []

    parameter_evidence_cache={}
    def source_parameter_evidence(source,data,container,directory):
        # The temporary request directory changes on every operation. Reuse the
        # source probe across candidate trials, never across later source opens.
        key=(str(directory),str(source),container,hashlib.sha256(data).digest())
        if key in parameter_evidence_cache:return parameter_evidence_cache[key]
        try:result=_source_parameter_evidence(source,data,container,directory)
        except (backend.Failure,MappingError,ValueError) as error:
            if getattr(error,'code',None)=='cancelled' or stop.is_set():raise
            result=[]
        parameter_evidence_cache.clear();parameter_evidence_cache[key]=result
        return result

    def evaluate_recovery(source,data,container,fmt,definition,geometry,directory,rid,*,required=False):
        def unavailable(reason):
            if required:
                error = backend.Failure('incomplete_filesystem', reason + ' Try another definition or a complete copy.')
                raise CandidateFailure(error, dict(layout=dict(status='failed', code=error.code, message=error.message),
                                                   directory=dict(status='unavailable')))
            return None

        def failed_plan(error):
            return unavailable(str(error) if isinstance(error, RecoveryError) else
                               'A directory entry could not be decoded with this format.')

        if container not in ('td0','imd','raw'):return None
        linked=(linked_raw_capture(source,data,directory) if container=='raw' else
                linked_imd_capture(source,data,directory) if container=='imd' else None)
        raw_byte_units=container=='raw' and not linked
        from capture_recovery import plan,RecoveryError,recovery_notice
        if raw_byte_units:
            from dpb_probe import agreeing_boot_parameters
            if geometry.get('offset') or geometry.get('boot_geometry'):return None
            size,spt,count=(geometry[k] for k in ('sector_size','sectors_per_track','tracks'))
            if count>256 or len(data)!=count*spt*size or len(data)>16*1024*1024:return None
            if not agreeing_boot_parameters(geometry,source_parameter_evidence(source,data,container,directory)):return None
            # These are filesystem byte units, not invented physical observations.
            tracks=[dict(cylinder=c,head=0,sectors=[dict(id=s,size=size,healthy=True,
                payload=data[(c*spt+s)*size:(c*spt+s+1)*size]) for s in range(spt)]) for c in range(count)]
        else:tracks=linked['tracks'] if linked else recovery_tracks(data,container,directory)
        try:recovery=plan(tracks,geometry,signatures=known_signatures)
        except (RecoveryError,UnicodeError) as failure:
            from dpb_probe import agreeing_boot_parameters
            agreement=agreeing_boot_parameters(geometry,source_parameter_evidence(source,data,container,directory))
            if not agreement:return failed_plan(failure)
            try:recovery=plan(tracks,geometry,directory_findings=True)
            except (RecoveryError,UnicodeError) as retry:return failed_plan(retry)
            agreement=agreeing_boot_parameters(geometry,source_parameter_evidence(source,data,container,directory),order=recovery['report'].get('order'))
            if not agreement:return unavailable('Boot parameters do not confirm the recovered track order.')
            recovery['report']['recorded_parameter_evidence']=agreement
        if raw_byte_units:
            recovery['report'].pop('sector_ids',None)
            recovery['report'].update(physical_geometry_confirmed=False,
                byte_unit_notice='RAW byte ranges use the selected filesystem geometry. Physical sector IDs and capture-error status are not available.')
        if not any(recovery['exports'].values()):
            return unavailable('No nonempty file could be recovered in full with this layout.')
        raw=directory/'candidate.raw';raw.write_bytes(recovery['probe'])
        checked=adapter().request(dict(v=1,id=rid,op='list',image=str(raw),format=fmt,container='raw'),defs_override=definition)
        if not checked['ok']:return unavailable('The recovered directory could not be read.')
        listing=checked['result']
        if {row['name']:row['size'] for row in listing['entries']}!=recovery['lengths']:return unavailable('The directory checks disagree on file sizes or names.')
        quality,_=consistency_evidence(raw,fmt,definition,directory)
        if quality!='clean':return unavailable('The recovered directory failed its consistency check.')
        for name,payload in recovery['exports'].items():
            target=directory/'recovery-verify';target.unlink(missing_ok=True)
            checked=adapter().request(dict(v=1,id=rid,op='export',image=str(raw),format=fmt,container='raw',name=name,destination=str(target)),defs_override=definition)
            if not checked['ok'] or target.read_bytes()!=payload:return unavailable('The recovered file bytes could not be verified.')
            if stop.is_set():raise backend.Failure('cancelled')
        report=recovery['report']
        if linked:report['linked_capture']={key:value for key,value in linked.items() if key!='tracks'}
        notice = recovery_notice(report, tracks)
        if raw_byte_units:notice+=' RAW does not record physical sector IDs or capture-error flags.'
        if linked:notice+=' RAW sector mapping verified against '+Path(linked['path']).name+'.'
        listing['entries']=[row for row in listing['entries'] if row['name'] in recovery['exports']]
        hashes={name:hashlib.sha256(payload).hexdigest() for name,payload in recovery['exports'].items()}
        evaluation=dict(layout=dict(kind='read_only_filesystem_view',status='passed',missing_bytes=0,source_view=report),
            directory=dict(status='passed',entries=len(listing['entries'])),rank=[0,1,len(report['missing_sectors'])],
            consistency=dict(status='clean',findings=0),effective_definition=definition,effective_geometry=geometry,
            evidence=notice,recovery_exports=hashes)
        return evaluation,listing,None

    empty_tail_cache={}
    def empty_tail_tracks(data,container,directory):
        """Only healthy, unambiguous records plus at most two empty tail tracks.

        Empty records remain in the scoped view evidence, never in an editable
        normalized image. A catalogue candidate must prove its complete extent.
        """
        key=(container,hashlib.sha256(data).digest())
        if key in empty_tail_cache:return empty_tail_cache[key]
        empty_tail_cache.clear();empty_tail_cache[key]=None
        tracks=[]
        if container=='imd':
            decoded=decode_imd(data)
            if any(reason!='An empty track requires read-only inspection.' and not reason.startswith('Mixed sector sizes') for reason in decoded['reasons']):return None
            for t in decoded['tracks']:
                if any(s['code'] not in (1,2) or (s['cylinder'],s['head'])!=(t['cylinder'],t['head']) for s in t['sectors']):return None
                parts=sorted(t['sectors'],key=lambda s:s['id'])
                tracks.append(dict(cylinder=t['cylinder'],head=t['head'],size=t['size'],ids=tuple(s['id'] for s in parts),payload=b''.join(s['payload'] for s in parts)))
        elif container=='td0':
            from teledisk_inspection import decode_inventory
            archive=directory/'tail-source.td0';out=directory/'tail-records';archive.write_bytes(data)
            adapter().native(directory,'teledisk-inspect',archive,out)
            decoded=decode_inventory(out.read_bytes())
            if decoded['affected'] or any(t['findings'] not in ([],['No sectors recorded on this track']) for t in decoded['summary']):return None
            payloads={row['index']:payload for row,payload in decoded['records']}
            for (c,h),rows in decoded['tracks'].items():
                parts=sorted(rows,key=lambda row:row['id']);sizes={row['size'] for row in rows}
                if len(sizes)>1:return None
                tracks.append(dict(cylinder=c,head=h,size=next(iter(sizes),0),ids=tuple(row['id'] for row in parts),payload=b''.join(payloads[row['index']] for row in parts)))
        else:return None
        tracks.sort(key=lambda t:(t['cylinder'],t['head']))
        empty=[i for i,t in enumerate(tracks) if not t['ids']]
        qualified=tracks if empty and 0<empty[0] and len(empty)<=2 and empty==list(range(empty[0],len(tracks))) else None
        empty_tail_cache.clear();empty_tail_cache[key]=qualified
        return qualified

    density_cache = {}
    def observed_density(data, container, directory):
        # Supplemental evidence only. Avoid re-reading a TD0 for each definition.
        from physical_comparison import inventory, mixed_density_prefix
        key = (container, hashlib.sha256(data).digest())
        if key not in density_cache:
            density_cache.clear()
            try:
                with tempfile.TemporaryDirectory(dir=directory) as scratch:
                    tracks = inventory(data, container, Path(scratch), adapter().native)
                    density_cache[key] = mixed_density_prefix(tracks)
            except (backend.Failure, ValueError) as error:
                if getattr(error, 'code', None) == 'cancelled':
                    raise
                density_cache[key] = None
        return density_cache[key]

    def evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,inventory=None,extent=None,convention=None,observed_mixed=False):
        from scoped_view import candidates
        if extent:
            from capture_extent import views
            candidate_views=views(extent,geometry,definition)
            for view in candidate_views:
                if extent.get('linked_capture'):view['linked_capture']=extent['linked_capture']
        else:
            recorded=None if convention else (empty_tail_tracks(data,container,directory) if container in ('imd','td0') else None)
            empty_tail=recorded is not None
            if not empty_tail:recorded=convention or (recorded_head_convention(data,container,directory) if container in ('imd','td0') else None)
            head_zero=not empty_tail and recorded is not None
            filtered_mixed=isinstance(observed_mixed,dict) and bool(observed_mixed.get('filtered_tracks'))
            if filtered_mixed:
                recorded=[dict(cylinder=t['cylinder'],head=t['head'],size=t['sectors'][0]['size'],
                    ids=tuple(s['id'] for s in sorted(t['sectors'],key=lambda s:s['id'])),
                    payload=b''.join(s['payload'] for s in sorted(t['sectors'],key=lambda s:s['id']))) for t in observed_mixed['filtered_tracks']]
                head_zero=empty_tail=False
            if container=='imd' and not head_zero and not empty_tail and not filtered_mixed:
                inspect_imd(data) # No guessed addresses or unavailable/error payloads.
                decoded=decode_imd(data)
                recorded=[dict(cylinder=t['cylinder'],head=t['head'],size=t['size'],
                    ids=tuple(s['id'] for s in sorted(t['sectors'],key=lambda s:s['id'])),
                    payload=b''.join(s['payload'] for s in sorted(t['sectors'],key=lambda s:s['id']))) for t in decoded['tracks']]
            elif container=='td0' and not head_zero and not empty_tail and not filtered_mixed:
                if inventory is None:inventory=teledisk_inventory(data,directory)
                recorded=[]
                for (c,h),parts in inventory.items():
                    sizes={len(p) for p in parts.values()}
                    if len(sizes)!=1:return None
                    recorded.append(dict(cylinder=c,head=h,size=sizes.pop(),ids=tuple(sorted(parts)),payload=b''.join(parts[sid] for sid in sorted(parts))))
            if recorded and not (filtered_mixed and observed_mixed.get('sector_id_units')) and any(list(t['ids'])!=list(range(t['ids'][0],t['ids'][0]+len(t['ids']))) for t in recorded if t['ids']):return None
            view_data=b''.join(t['payload'] for t in sorted(recorded,key=lambda t:(t['cylinder'],t['head']))) if filtered_mixed else data
            candidate_views=candidates(view_data,container,geometry,definition,recorded,head_zero=head_zero,observed_mixed=observed_mixed)
            if filtered_mixed:
                for view in candidate_views:
                    view.update(excluded_observations=observed_mixed['excluded_observations'],
                        retained_source_bytes=observed_mixed['retained_source_bytes'],view_payload_bytes=len(view['payload']),source_archive_unchanged=True)
                    if observed_mixed.get('linked_capture'):view['linked_capture']=observed_mixed['linked_capture']
                    if observed_mixed.get('sector_id_units'):view['sector_id_units']=observed_mixed['sector_id_units']
        accepted=[]
        for view in candidate_views:
            try:
                effective=describe(fmt,view['definition'],directory)
                evaluation,listing,_=evaluate_candidate(source,view['payload'],'raw',fmt,view['definition'],effective,directory,rid,detecting=True,allow_scoped=False)
                if not listing['entries'] or evaluation['layout'].get('missing_bytes'):continue
                quality,count=consistency_evidence(directory/'candidate.raw',fmt,view['definition'],directory)
                if quality == 'unavailable':
                    return None
                if quality!='clean':continue
                verified=complete_extraction(directory/'candidate.raw',fmt,view['definition'],listing['entries'],directory)
                evaluation.update(consistency=dict(status='clean',findings=0),file_verification=verified,
                    effective_definition=view['definition'],effective_geometry=effective)
                detail={key:value for key,value in view.items() if key not in ('payload','definition')}
                evaluation['layout'].update(kind='read_only_filesystem_view',source_view=detail)
                from scoped_view import read_only_reason
                records = recovery_tracks(data, container, directory) if container == 'imd' else ()
                detail['read_only_reason'] = read_only_reason(detail, records)
                evaluation['evidence'] = detail['read_only_reason']
                if detail.get('kind')=='unaddressed_capture_tail':
                    evaluation['evidence']+=' · '+str(len(detail['excluded_tracks']))+' trailing scan tracks excluded from this filesystem view; all original records retained'
                accepted.append((view,evaluation,listing))
            except backend.Failure as error:
                if error.code=='cancelled':raise
                if error.code in INTERRUPTED_TRIAL_ERRORS:
                    return None
        if len(accepted)!=1:return None
        view,evaluation,listing=accepted[0]
        detail = evaluation['layout']['source_view']
        if detail['kind'] == 'mixed_boot_prefix':
            from scoped_view import skip_evidence
            density = observed_density(data, container, directory) if container in ('imd','td0') else None
            skip = skip_evidence(density, detail, evaluation['effective_geometry'])
            if skip:
                detail['skip_hypothesis'] = skip
                evaluation['evidence'] += ' · ' + skip['summary']
            else:
                evaluation['evidence'] += f" · recorded boot prefix retained ({detail['prefix_bytes']} bytes)"
        (directory/'candidate.raw').write_bytes(view['payload'])
        (directory/'diskdefs').write_text(view['definition'],encoding='utf-8')
        return evaluation,listing,None

    class CandidateFailure(backend.Failure):
        def __init__(self, error, evaluation):
            super().__init__(error.code, error.message)
            self.evaluation = evaluation

    def raw_directory_probes(choices, data, directory):
        """Batch only plain RAW detection. Never reuse a probe for opening or editing."""
        eligible = {}
        for fmt, definition in choices:
            key = fmt, catalogue.digest(definition)
            geometry = descriptions[key]
            if geometry.get('boot_geometry') or key in definition_layouts:
                continue
            try:
                if len(data) <= raw_extent(data, geometry, backend):
                    eligible[fmt] = definition
            except backend.Failure:
                continue  # evaluate_candidate reports the original layout finding.
        if len(eligible) < 2:
            return {}

        stage = directory / 'probe.raw'
        stage.write_bytes(data)
        probes = {}
        names = list(eligible)
        for start in range(0, len(names), 32):
            if stop.is_set():
                raise backend.Failure('cancelled')
            chunk = names[start:start+32]
            (directory / 'diskdefs').write_text(''.join(eligible[f] for f in chunk), encoding='utf-8')
            try:
                rows = adapter().native(directory, 'probe-catalogue', stage.name, *chunk).get('probes')
            except backend.Failure as error:
                if error.code == 'cancelled' or stop.is_set():
                    raise backend.Failure('cancelled') from error
                # Older helpers and failed batches can still run individual lists.
                break
            if not isinstance(rows, list) or len(rows) != len(chunk):
                break
            batch = {}
            for fmt, row in zip(chunk, rows):
                if not isinstance(row, dict) or row.get('format') != fmt or 'probe' not in row:
                    break
                probe = row['probe']
                if probe is None:
                    continue  # Populated or special directory, do the full listing.
                if not isinstance(probe, dict) or probe.get('v') != 1:
                    break
                if probe.get('ok') is True and probe.get('erased') is True:
                    batch[fmt] = dict(ok=True, result=dict(entries=[]))
                elif (probe.get('ok') is False and probe.get('error') in ('image_truncated', 'image_incompatible')
                      and isinstance(probe.get('message'), str)):
                    batch[fmt] = probe
                else:
                    break
            else:
                probes.update(batch)
                continue
            break  # Discard a partial or mismatched batch.
        if stage.read_bytes() != data:
            raise backend.Failure('source_changed', 'The private recognition copy changed during inspection.')
        return probes

    def confirm_capture(source, fingerprint, container, fmt, definition, geometry, directory,
                        evaluation, listing, conflicts, *, consistency=None):
        """A capture digest nominates a candidate. Reproduce the verified view before opening."""
        ref = verified_captures.get(fingerprint)
        layout = evaluation['layout']
        view = layout.get('source_view', {})
        entries = listing['entries']
        if (not bundled_active or not ref or ref['format'] != fmt or ref['container'] != container
                or ref['definition_sha256'] != catalogue.digest(definition)
                or has_stored_mapping(source, fmt, definition) or len(entries) != ref['files']
                or layout.get('trailing_bytes')
                or view.get('blocked_files') or view.get('boot_complete') is False
                or view.get('directory_completeness_confirmed') is False):
            return
        raw = directory/'candidate.raw'
        effective = evaluation.get('effective_definition', definition)
        geo = evaluation.get('effective_geometry', geometry)
        start = geo.get('offset', 0)
        size = geo['boot_sectors'] * geo['sector_size']
        if not size and start:
            start, size = 0, start
        if size != ref['boot_bytes'] or start + size > raw.stat().st_size:
            return
        payload = raw.read_bytes()
        if hashlib.sha256(payload[start:start+size]).hexdigest() != ref['boot_sha256']:
            return
        # Linked captures can report ambiguous physical order. The staged
        # filesystem bytes also have to pass the logical boot-table check.
        if not conflicts and not geo.get('offset'):
            from dpb_probe import parameter_conflicts, raw_parameter_tables
            conflicts = parameter_conflicts(geo, raw_parameter_tables(payload))
        if conflicts:
            # A larger recorded directory can hide active files beyond the
            # preset. Check every extra slot in logical sector order.
            from extent_evidence import directory_bytes
            used = geo['directory_entries']
            for conflict in conflicts:
                differences = conflict['differences']
                if set(differences) != {'directory_entries'}:
                    return
                recorded = differences['directory_entries']['recorded']
                if recorded <= used:
                    return
                expanded = directory_bytes(payload, dict(geo, directory_entries=recorded))
                if expanded is None or any(marker != 0xe5 for marker in expanded[used*32::32]):
                    return
        if consistency is None:
            consistency = consistency_evidence(raw, fmt, effective, directory)[0]
        if consistency != 'clean':
            return
        try:
            proof = complete_extraction(raw, fmt, effective, entries, directory)
        except backend.Failure as error:
            if error.code == 'cancelled' or stop.is_set():
                raise
            return
        if proof['manifest_sha256'] != ref['manifest_sha256']:
            return
        checked = 'Reserved bytes and file contents' if size else 'File contents'
        if layout.get('missing_bytes') or conflicts or ref.get('reconstructed'):
            # Even with all bytes used by files independently verified, do
            # not grant write access to an incomplete or disputed layout.
            if conflicts:
                reason = ('The boot table reserves more directory entries than this definition. '
                          'All additional slots are unused.')
            elif ref.get('reconstructed'):
                reason = 'This image was reconstructed from a damaged capture.'
            else:
                reason = f"The image is {layout['missing_bytes']:,} bytes short."
            reason += ' Opened read-only.'
            evaluation.update(effective_definition=effective, effective_geometry=geo)
            layout['kind'] = 'read_only_filesystem_view'
            detail = layout.setdefault('source_view', dict(kind='verified_read_only'))
            detail['read_only_reason'] = reason
            if conflicts:
                detail['recorded_parameter_conflicts'] = conflicts
            evaluation['evidence'] = reason
        evaluation.update(reviewed_layout=True, file_verification=proof,
                          evidence=f"{checked} match the verified {fmt} disk. " + evaluation['evidence'])

    def reviewed_raw_view(source, data, fmt, definition, geometry, directory, rid, view):
        """Replay a documented prefix, span or side order for this capture only."""
        from scoped_view import definition_for_view
        effective = definition
        original_size = len(data)
        stride = geometry['sector_size'] * geometry['sectors_per_track']
        tracks = view.get('tracks', geometry['tracks'])
        offset = view.get('offset', 0)
        order = view['order']
        if view.get('header'):
            # MYZ80's 256-byte header is not a boot track. Its last record
            # ends inside a 1 KiB sector. Keep only the recorded 128-byte
            # units and preserve the original track and allocation sizes.
            payload = data[view['header']:]
            effective = (definition.replace('seclen 1024', 'seclen 128')
                         .replace('sectrk 128', 'sectrk 1024'))
            reason = 'The 256-byte MYZ80 header is excluded from the filesystem.'
        else:
            if 'excluded_span' in view:
                begin, length = view['excluded_span']
                data = data[:begin] + data[begin+length:]
            end = offset + tracks * stride
            if end > len(data):
                return None
            payload = data[:end]
            if offset:
                effective = definition_for_view(definition, tracks, offset)
            if order == 'side_major':
                # Some captures end with cylinders recorded on head zero only.
                paired = 2 * view.get('paired_cylinders', tracks // 2)
                indices = [*range(0, paired, 2), *range(paired, tracks), *range(1, paired, 2)]
                payload = payload[:offset] + b''.join(
                    payload[offset+i*stride:offset+(i+1)*stride] for i in indices)
            reason = f'Using {tracks} tracks from byte {offset:,} in this capture.'
            if 'excluded_span' in view:
                reason += f' Skipping {length:,} bytes on the unused head at byte {begin:,}.'
            if order == 'side_major':
                reason += ' Reading all of side 0 before side 1.'
            if end < len(data):
                reason += f' {len(data)-end:,} trailing bytes remain outside the filesystem.'
        geo = describe(fmt, effective, directory)
        try:
            result, listing, _ = evaluate_candidate(source, payload, 'raw', fmt, effective, geo,
                                                     directory, rid, detecting=True, allow_scoped=False)
        except CandidateFailure as error:
            if error.code in INTERRUPTED_TRIAL_ERRORS or error.code == 'cancelled':
                raise
            return None
        reason += ' Read-only view. Original bytes are preserved.'
        result.update(effective_definition=effective, effective_geometry=geo, evidence=reason)
        result['layout'].update(kind='read_only_filesystem_view', source_view=dict(
            kind='verified_capture', order=order, read_only_reason=reason, retained_source_bytes=original_size))
        return result, listing, None

    def reviewed_view(source, data, container, fmt, definition, geometry, directory, rid, profile, tracks):
        """Replay a reviewed layout only when its reserved area and exported files agree."""
        order = profile['order']
        raw = directory/'candidate.raw'
        mapping = None
        if tracks:
            ids = list(range(1, geometry['sectors_per_track']+1))
            addresses = {(c, h) for c in range(geometry['tracks']//2) for h in (0, 1)}
            if (len(tracks) != geometry['tracks'] or {(t['cylinder'], t['head']) for t in tracks} != addresses
                    or any(sorted(s['id'] for s in t['sectors']) != ids for t in tracks)
                    or any(s['deleted'] or s['size'] != geometry['sector_size']
                           or len(s['payload']) != s['size'] for t in tracks for s in t['sectors'])):
                return None
        if container == 'imd':
            try:
                mappings = dict(side_order_candidates(data, geometry, include_outback=order == 'outback'))
                mapping = mappings.get(order)
                if not mapping or mapping.tracks[0].sectors[0] != 1:
                    return None
                inspect_imd(data, mapping=mapping, raw=raw)
                payload = raw.read_bytes()
            except MappingError:
                return None
        elif container in ('raw', 'td0'):
            payload = data
            if container == 'td0':
                payload = b''.join(s['payload'] for t in sorted(tracks,key=lambda t:(t['cylinder'],t['head']))
                                   for s in sorted(t['sectors'],key=lambda s:s['id']))
            if len(payload) != geometry['tracks'] * geometry['sector_size'] * geometry['sectors_per_track']:
                return None
            if order == 'outback':
                from raw_layout import layout_candidates
                hypothesis = dict(cylinders=geometry['tracks']//2, heads=2, sector_size=geometry['sector_size'],
                                  sectors_per_track=geometry['sectors_per_track'], source_order='alternating')
                payload = dict(layout_candidates(payload, hypothesis, geometry, include_outback=True))[order]
        else:
            return None
        reserved = geometry['boot_sectors'] * geometry['sector_size']
        boot = hashlib.sha256(payload[:reserved]).hexdigest()
        references = [r for r in profile['references'] if r['boot_bytes'] == reserved and r['boot_sha256'] == boot]
        if not references:
            return None

        def verify(view):
            # None denotes an inconclusive trial. A completed mismatch is
            # distinct from a failed check when comparing two traversals.
            try:
                result, listing, _ = evaluate_candidate(source, view, 'raw', fmt, definition, geometry,
                                                        directory, rid, detecting=True, allow_scoped=False)
            except CandidateFailure as error:
                if error.code in INTERRUPTED_TRIAL_ERRORS or error.code == 'cancelled':
                    raise
                return None
            entries = listing['entries']
            refs = [r for r in references if r['files'] == len(entries)]
            if not refs or result.get('effective_definition') or consistency_evidence(raw, fmt, definition, directory)[0] != 'clean':
                return None
            proof = complete_extraction(raw, fmt, definition, entries, directory)
            result['file_verification'] = proof
            reference = next((r for r in refs if r['manifest_sha256'] == proof.get('user_zero_manifest_sha256')), None)
            return reference, result, listing

        match = verify(payload)
        equivalent = False
        if order == 'outback':
            # OUTOUT and OUTBACK start with the same directory. Never promote one
            # merely because the two traversals list the same names.
            stride = geometry['sector_size'] * geometry['sectors_per_track']
            half = len(payload)//2
            other = payload[:half] + b''.join(payload[i:i+stride] for i in range(len(payload)-stride, half-1, -stride))
            equivalent = other == payload
            competing = verify(other) if match and match[0] and not equivalent else None
            if (not match or not match[0] or equivalent != match[0].get('equivalent_orders', False)
                    or (not equivalent and (not competing or competing[0]))):
                message = ('OUTOUT and OUTBACK can list the same directory. File contents did not establish '
                           'a unique side order. Compare a known file and select an explicit mapping profile.')
                raise CandidateFailure(backend.Failure('mapping_profile_required', message),
                    dict(layout=dict(status='failed', code='mapping_profile_required', message=message,
                                     unresolved_side_order=True), directory=dict(status='unavailable')))
            raw.write_bytes(payload)
        if not match or not match[0]:
            return None
        _, result, listing = match
        layout = result['layout']
        count = len(listing['entries'])
        files = 'the exported file' if count == 1 else f'all {count} exported files'
        detail = f"Reserved area and {files} match the reviewed layout."
        if equivalent:
            detail += ' OUTOUT and OUTBACK produce identical bytes. Side order is unresolved.'
        elif order == 'outback':
            detail += ' File contents distinguish OUTBACK from OUTOUT.'
        else:
            detail += ' Alternating sides.'
        if equivalent or container == 'td0' or (container == 'raw' and payload != data):
            detail += ' Read-only view. The original track order is preserved.'
            result.update(effective_definition=definition, effective_geometry=geometry)
            layout.update(kind='read_only_filesystem_view',
                          source_view=dict(kind='reviewed_traversal', order='equivalent' if equivalent else order,
                                           read_only_reason=detail, all_payload_bytes_retained=True))
            mapping = None
        elif mapping:
            layout.update(kind='physical_mapping', side_order=order, mapping_source='reviewed')
        layout['mapping_rule'] = 'reviewed_file_contents'
        result.update(evidence=detail, reviewed_layout=True)
        return result, listing, mapping

    def evaluate_candidate(source, data, container, fmt, definition, geometry, directory, rid,
                           *, inventory=None, detecting=False, proposed_profile=None, raw_layout=None,allow_scoped=True,
                           directory_probe=None, capture=None):
        """Stage one interpretation in scratch storage and probe its directory read-only."""
        if proposed_profile is None:proposed_profile=definition_layouts.get((fmt,catalogue.digest(definition)))
        if allow_scoped and proposed_profile is None and not raw_layout and container in ('imd','td0','raw'):
            if (capture and bundled_active and container == 'raw' and capture.get('raw_view')
                    and capture['format'] == fmt and capture['definition_sha256'] == catalogue.digest(definition)
                    and not has_stored_mapping(source, fmt, definition)):
                companion = linked_raw_capture(source, data, directory)
                if not companion or companion['sha256'] == capture['raw_view'].get('terminal_sample_source'):
                    viewed = reviewed_raw_view(source, data, fmt, definition, geometry, directory, rid, capture['raw_view'])
                    if viewed:
                        return viewed
            extent=bounded_capture_extent(source,data,container,directory)
            if extent:
                viewed=evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,extent=extent)
                if viewed:return viewed
            linked=linked_raw_capture(source,data,directory) if container=='raw' else None
            tracks=linked['tracks'] if linked else recovery_tracks(data,container,directory)
            anchor=linked_imd_capture(source,data,directory) if container=='imd' else None
            if anchor:tracks=anchor['tracks']
            uncertain=any(not t['sectors'] or len({row['id'] for row in t['sectors']})!=len(t['sectors']) or any(not row['healthy'] for row in t['sectors']) for t in tracks)
            if not uncertain and bundled_active:
                profile = reading_profiles.get(fmt)
                if (profile and profile['definition_sha256'] == catalogue.digest(definition)
                        and not has_stored_mapping(source, fmt, definition)):
                    try:
                        reviewed = reviewed_view(source, data, container, fmt, definition, geometry, directory, rid, profile, tracks)
                    except CandidateFailure:
                        raise
                    except backend.Failure as error:
                        if error.code == 'cancelled' or stop.is_set():
                            raise
                        raise CandidateFailure(error, dict(layout=dict(status='failed', code=error.code,
                                                message=error.message), directory=dict(status='unavailable'))) from error
                    if reviewed:
                        return reviewed
            from capture_extent import mixed_boot_shape
            mixed_observations=mixed_boot_shape(tracks)
            if mixed_observations and mixed_observations.get('filtered_tracks'):
                evidence_source=linked or anchor
                if evidence_source:mixed_observations['linked_capture']={k:v for k,v in evidence_source.items() if k!='tracks'}
                viewed=evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,observed_mixed=mixed_observations)
                if viewed:return viewed
            if container!='raw' or linked:
                from capture_extent import terminal_sample_region
                terminal=terminal_sample_region(tracks,geometry)
                if terminal:
                    if linked:terminal['linked_capture']={k:v for k,v in linked.items() if k!='tracks'}
                    viewed=evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,extent=terminal)
                    if viewed:return viewed
            if linked:
                from capture_extent import mixed_boot_shape,complete_uniform_region
                from capture_extent import empty_terminal_region
                empty_region=empty_terminal_region(tracks)
                if empty_region:
                    empty_region['linked_capture']={k:v for k,v in linked.items() if k!='tracks'}
                    viewed=evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,extent=empty_region)
                    if viewed:return viewed
                region=complete_uniform_region(tracks)
                if region:
                    region['linked_capture']={k:v for k,v in linked.items() if k!='tracks'}
                    viewed=evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,extent=region)
                    # Preserve ordinary RAW editing when the stored byte order
                    # already works. Only an evidenced reorder needs this view.
                    if viewed and (directory/'candidate.raw').read_bytes()!=data:return viewed
                mixed=mixed_boot_shape(tracks)
                if mixed:
                    mixed=dict(mixed,filtered_tracks=mixed.get('filtered_tracks',tracks),excluded_observations=mixed.get('excluded_observations',[]),retained_source_bytes=sum(len(r['payload']) for t in tracks for r in t['sectors']))
                    viewed=evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,observed_mixed=mixed)
                    if viewed:
                        viewed[0]['layout']['source_view']['linked_capture']={k:v for k,v in linked.items() if k!='tracks'}
                        return viewed
                from address_convention import convention_tracks
                convention=convention_tracks([dict(cylinder=t['cylinder'],head=t['head'],sectors=[
                    dict(r,cylinder=r['recorded_cylinder'],head=r['recorded_head'],healthy=r['identified'] and r['payload_healthy'])
                    for r in t['sectors']]) for t in tracks])
                if convention:
                    viewed=evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,convention=convention)
                    if viewed:
                        viewed[0]['layout']['source_view']['linked_capture']={k:v for k,v in linked.items() if k!='tracks'}
                        return viewed
            # Strict conversion cannot represent these records. Avoid re-running
            # the same failing decoder for every catalogue definition.
            if uncertain and (container=='raw' or (not recorded_head_convention(data,container,directory) and not empty_tail_tracks(data,container,directory))):
                return evaluate_recovery(source,data,container,fmt,definition,geometry,directory,rid,required=True)
        if allow_scoped and proposed_profile is None and container in ('imd','td0') and empty_tail_tracks(data,container,directory):
            viewed=evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,inventory)
            if viewed:return viewed
        raw = directory / 'candidate.raw'
        layout = dict(kind='raw_extent' if container == 'raw' else 'physical_mapping')
        evaluation = dict(layout=layout, directory=dict(status='unavailable'))
        missing = 0
        mapping = None
        def alternate_view(failure):
            if proposed_profile is not None:return None
            # A readable directory already points beyond EOF. Guessing a
            # shorter boot prefix can rediscover those same entries at later
            # slots while shifting every file's payload to unrelated bytes.
            if container == 'raw' and failure == 'image_truncated':
                return None
            if (container in ('imd','td0') and proposed_profile is None
                    and not recorded_head_convention(data,container,directory)
                    and not source.with_name(source.name+'.mapping.json').is_file()):
                from capture_extent import complete_uniform_region
                region=complete_uniform_region(recovery_tracks(data,container,directory))
                if region:
                    viewed=evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,extent=region)
                    if viewed:return viewed
            return evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,inventory)
        try:
            if proposed_profile and proposed_profile.get('recorded_heads'):
                if container not in ('raw', 'imd') or raw_layout:
                    raise backend.Failure('unsupported_mapping', 'Use this recorded-head layout with its original IMD or declared linear RAW order.')
                if container == 'raw' and raw_extent(data, geometry, backend) != len(data):
                    raise backend.Failure('image_size', 'Recorded-head interpretations require the complete RAW image.')
            if proposed_profile and proposed_profile.get('complement_data') and container not in structured:
                raise backend.Failure('unsupported_transform','Complemented data is currently supported only through explicit IMD, JV3 and DMK interpretations.')
            if container != 'raw':
                layout['expected'] = {key: geometry[key] for key in
                                      ('tracks', 'sectors_per_track', 'sector_size', 'offset')
                                      if key in geometry}
            if container == 'td0':
                if inventory is None:
                    inventory = teledisk_inventory(data, directory)
                layout['observed'] = dict(tracks=len(inventory))
                layout['mapping_source'] = teledisk_raw(source, inventory, geometry, raw, interpretation=(fmt,definition), mapping_details=layout)
                if layout.get('side_order'):
                    layout['interpretation_notice'] = 'Private RAW view; all original TD0 records are retained in the unchanged archive.'
                evidence = 'Verified TeleDisk sector mapping and readable directory'
            elif container in structured:
                raw.unlink(missing_ok=True)
                mapping = mapped_image(container, source, data, geometry, directory, raw,
                                       mapping_details=layout, proposed_profile=proposed_profile, interpretation=(fmt,definition))
                evidence = 'Verified sector mapping and readable directory'
                if layout.get('side_order'):
                    evidence += {'alternating':' · alternating sides','side_major':' · all of side 0, then side 1','outback':' · OUTBACK: side 0 ascending, side 1 descending'}[layout['side_order']]
            elif container == 'dsk':
                check_standard_dsk(data, geometry, backend)
                if not raw.exists():
                    encoded = directory / 'source.dsk'
                    encoded.write_bytes(data)
                    decoded = directory / 'decoded.raw'
                    adapter().native(directory, 'decode', encoded, decoded)
                    decoded.replace(raw)
                evidence = 'Container geometry and readable directory'
            else:
                layout['observed'] = dict(bytes=len(data))
                end = raw_extent(data, geometry, backend)
                layout['expected'] = dict(bytes=end)
                if len(data) > end:
                    layout['trailing_bytes'] = len(data) - end
                    if detecting:
                        raise backend.Failure('image_size', 'The RAW image exceeds the selected definition extent.')
                if raw_layout:
                    raw_layout_view(data,raw_layout,geometry,directory,raw,(fmt,definition),layout)
                elif directory_probe is None:
                    raw.write_bytes(data)
                missing = max(0, end - len(data))
                evidence = 'Exact RAW extent and readable directory'
                if missing:
                    evidence = 'Short RAW extent'
                elif 'trailing_bytes' in layout:
                    evidence = 'Readable directory within the selected RAW extent'
        except backend.Failure as error:
            if error.code == 'cancelled':
                raise
            # A fallback view cannot establish uniqueness after an interrupted trial.
            if (allow_scoped and proposed_profile is None and not raw_layout
                    and not side_order_incomplete(layout.get('side_order_trials', []))):
                try:viewed=alternate_view(error.code)
                except MappingError:viewed=None
                except backend.Failure as scoped_error:
                    if scoped_error.code=='cancelled' or stop.is_set():raise
                    viewed=None
                if viewed:
                    view = viewed[0]['layout']['source_view']
                    view['failed_check'] = dict(code=error.code, detail=error.message[:240])
                    trials = layout.get('side_order_trials', [])
                    if trials:
                        view['side_order_trials'] = trials
                        if sum(t['accepted'] for t in trials) > 1:
                            reason = ('More than one side order fits the directory. Saving requires a verified mapping '
                                      'to avoid writing to the wrong side. Check exported files before relying on them.')
                            viewed[0]['evidence'] = reason
                            view['read_only_reason'] = reason
                    return viewed
                recovered=evaluate_recovery(source,data,container,fmt,definition,geometry,directory,rid)
                if recovered:return recovered
            reason = ('mapping_profile_required' if isinstance(error.__cause__, MappingProfileRequired)
                      else error.code)
            layout.update(status='failed', code=reason, message=error.message)
            raise CandidateFailure(error, evaluation) from error
        layout['status'] = 'passed'
        if container == 'raw':
            layout['missing_bytes'] = missing

        probe = directory_probe or adapter().request({
            'v': 1, 'id': rid, 'op': 'list', 'image': str(raw),
            'format': fmt, 'container': 'raw'}, defs_override=definition)
        if stop.is_set() or probe.get('error') == 'cancelled':
            raise backend.Failure('cancelled')
        if not probe['ok']:
            if geometry.get('os_flags')==1:
                from extent_evidence import cpm_plus_timestamps
                payload=data if directory_probe is not None else raw.read_bytes()
                if cpm_plus_timestamps(payload,geometry):
                    lines=[line for line in definition.splitlines() if not line.split('#',1)[0].split(';',1)[0].strip().startswith('os ')]
                    plus='\n'.join(' os 3\n'+line if line.strip()=='end' else line for line in lines)+'\n'
                    effective=describe(fmt,plus,directory)
                    checked,listing,_=evaluate_candidate(source,payload,'raw',fmt,plus,effective,directory,rid,detecting=True,allow_scoped=False)
                    quality,count=consistency_evidence(raw,fmt,plus,directory)
                    if quality=='clean' and listing['entries'] and not checked['layout'].get('missing_bytes'):
                        verified=complete_extraction(raw,fmt,plus,listing['entries'],directory)
                        checked.update(effective_definition=plus,effective_geometry=effective,
                            consistency=dict(status='clean',findings=0),file_verification=verified)
                        checked['layout'].update(kind='read_only_filesystem_view',source_view=dict(kind='cpm_plus_directory',
                            evidence='Timestamp records occupy the fourth directory slots and contain valid BCD times.',
                            original_container=container,all_payload_bytes_retained=True))
                        checked['evidence']='CP/M Plus timestamp directory · all files read; original and catalogue unchanged'
                        return checked,listing,None
            if allow_scoped and not raw_layout:
                try:viewed=alternate_view(probe['error'])
                except MappingError:viewed=None
                except backend.Failure as scoped_error:
                    if scoped_error.code=='cancelled' or stop.is_set():raise
                    viewed=None
                if viewed:
                    viewed[0]['layout']['source_view']['failed_check'] = dict(
                        code=probe['error'], detail=probe.get('message', '')[:240])
                    return viewed
                recovered=evaluate_recovery(source,data,container,fmt,definition,geometry,directory,rid)
                if recovered:return recovered
            message = probe.get('message', '')
            if container == 'raw' and probe['error'] == 'image_truncated' and missing:
                reason = ("A file needs bytes beyond the end of this image." if message == "Missing allocated sectors"
                          else "Reading the directory requires sectors beyond the end of this image.")
                message = (f"{reason} The image is {missing:,} bytes short for the selected format. "
                           "Check the format or try a complete copy.")
            error = backend.Failure(probe['error'], message)
            evaluation['directory'] = dict(status='failed', code=error.code, message=error.message)
            raise CandidateFailure(error, evaluation)
        entries = probe['result']['entries']
        if not geometry.get('boot_geometry'):
            capacity = geometry['tracks'] * geometry['sectors_per_track'] * geometry['sector_size']
            if any(not 0 <= entry['size'] <= capacity for entry in entries):
                error = backend.Failure('image_incompatible', 'A reported file size exceeds the candidate capacity.')
                evaluation['directory'] = dict(status='failed', code=error.code, message=error.message)
                raise CandidateFailure(error, evaluation)
        evaluation['directory'] = dict(status='passed', entries=len(entries))
        if not entries:
            evidence = 'Weak match — empty directory; does not identify the format'
        elif raw_layout:
            evidence = 'Populated filesystem under RAW layout hypothesis · ' + layout['side_order']
        if missing:
            directory_evidence = 'populated directory' if entries else 'empty directory'
            evidence += f' ({missing:,} bytes short) and {directory_evidence}'
        evaluation.update(evidence=evidence, rank=[int(not bool(entries)), int(bool(missing)), missing])
        return evaluation, probe['result'], mapping

    def consistency_evidence(raw, fmt, definition, directory):
        (directory / 'diskdefs').write_text(definition, encoding='utf-8')
        try:
            report = adapter().native(directory, 'filesystem-check', raw, fmt, 'raw')
        except backend.Failure as error:
            if error.code == 'cancelled' or stop.is_set():
                raise
            return 'unavailable', 0
        if report['status']=='clean':
            from extent_evidence import extent_gaps
            gaps=extent_gaps(raw.read_bytes(),describe(fmt,definition,directory))
            if gaps:return 'findings',len(gaps)
        return report['status'], report['finding_count']

    def has_stored_mapping(source, fmt, definition):
        return ((fmt, catalogue.digest(definition)) in definition_layouts
                or any(source.with_name(source.name + suffix).exists()
                       for suffix in ('.mapping.json', '.cpmformat.json')))

    def numbered_comparison_fits(source, fmt, definition, geometry, shape):
        # A private, ungrouped track for each physical position. Do not
        # bypass a stored mapping or guess offsets, grouping or complementation.
        return (not geometry.get('offset') and not geometry.get('boot_geometry')
                and (geometry['tracks'], geometry['sectors_per_track'], geometry['sector_size']) == shape
                and not has_stored_mapping(source, fmt, definition))

    def reference_digest(path, source):
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0))
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_IMAGE_BYTES:
                raise backend.Failure('input_limit', 'Choose a regular reference file no larger than 128 MiB.')
            if os.path.samestat(info, source.stat()):
                raise backend.Failure('invalid_request', 'Choose a reference separate from the disk image.')
            digest = hashlib.sha256()
            size = 0
            while size <= info.st_size:
                if stop.is_set():
                    raise backend.Failure('cancelled')
                chunk = stream.read(min(1024 * 1024, info.st_size + 1 - size))
                if not chunk:
                    break
                size += len(chunk)
                digest.update(chunk)
            current = os.stat(path)
            if (size != info.st_size or current.st_size != size or current.st_mtime_ns != info.st_mtime_ns
                    or not os.path.samestat(info, current)):
                raise backend.Failure('reference_changed', 'The reference changed during the check. Choose it again.')
            return dict(bytes=size, sha256=digest.hexdigest())

    def check_order_reference(document, comparison, request):
        """Compare only bytes recorded by this investigation, never a client-supplied trial."""
        from investigation import reference_summary
        name = request.get('target')
        path = request.get('reference')
        trials = comparison['trials']
        if name == 'boot' and 'skip_hypothesis' in comparison:
            observed = {t['order']: dict(bytes=comparison['skip_hypothesis']['directory_offset'],
                                         sha256=t['boot_sha256']) for t in trials}
        elif isinstance(name, str) and any(name in t.get('files', {}) for t in trials):
            observed = {t['order']: t['files'][name] for t in trials if name in t.get('files', {})}
        else:
            raise backend.Failure('invalid_request', 'Choose a file or boot region from this comparison.')
        if not isinstance(path, str) or not path:
            raise backend.Failure('invalid_request', 'Choose a reference file.')
        source = Path(document['source']['path'])
        reference = reference_digest(path, source)
        if hashlib.sha256(read_image(source)).hexdigest() != document['source']['sha256']:
            raise backend.Failure('source_changed', 'The source changed. Analyze it again.')
        if stop.is_set():
            raise backend.Failure('cancelled')
        outcomes = {}
        for trial in trials:
            order = trial['order']
            if order in observed:
                outcomes[order] = 'match' if observed[order] == reference else 'different'
            else:
                outcomes[order] = 'absent' if trial['status'] in ('complete', 'empty') else 'unavailable'
        record = dict(target=name, reference=reference, outcomes=outcomes)
        checks = comparison.setdefault('reference_checks', [])
        if record in checks:
            checks.remove(record)  # Keep the last check visible when reopening the comparison.
        elif len(checks) >= 16:
            raise backend.Failure('verification_limit', 'Export this report before starting a new investigation. '
                                  'Each comparison holds up to 16 reference checks.')
        checks.append(record)
        comparison['reference_summary'] = reference_summary(checks)
        if request.get('include_summary') is True:
            return dict(record, reference_summary=comparison['reference_summary'])
        return record

    def compare_orders(document, fmt, definition, directory, *, complement_data):
        from container_mapping import complement_payload
        from investigation import comparison_layout, compare_manifests, skip_comparison_layout, skip_comparison_plan
        from near_match import compatible
        from physical_comparison import inventory
        source = Path(document['source']['path'])
        def checked_bytes():
            data = read_image(source)
            if hashlib.sha256(data).hexdigest() != document['source']['sha256']:
                raise backend.Failure('source_changed', 'The source changed. Analyze it again.')
            return data

        tracks = inventory(checked_bytes(), document['observations']['container'], directory, adapter().native)
        geometry = describe(fmt, definition, directory)
        density = document['observations'].get('mixed_density')
        skip = skip_comparison_plan(density, geometry)
        trial_definition = definition
        if density:
            from scoped_view import definition_for_view
            layout = skip_comparison_layout(tracks, density)
            if not layout or not skip or has_stored_mapping(source, fmt, definition):
                raise backend.Failure('physical_mapping', 'The mixed boot layout no longer qualifies. Analyze it again.')
            if skip['fm_in_boot']:
                # As in the scoped reader, replace the nominal reservation with
                # the measured byte prefix. Keep the original definition identity.
                remaining = layout[2][0] - skip['directory_track_index']
                trial_definition = definition_for_view(definition, remaining, skip['directory_offset'])
        else:
            layout = comparison_layout(tracks)
            if not layout or not compatible(geometry, shape=layout[2]):
                raise backend.Failure('physical_mapping', 'Side comparison requires complete uniform tracks on both sides.')
        slots, orders, shape = layout
        numbering = document['observations'].get('recorded_numbering')
        if numbering and not numbered_comparison_fits(source, fmt, definition, geometry, shape):
            raise backend.Failure('physical_mapping', 'The layout no longer qualifies for comparison. Analyze it again.')
        raw = directory / 'comparison.raw'
        trials = []
        for order, addresses in orders:
            if stop.is_set():
                raise backend.Failure('cancelled')
            trial = dict(order=order, status='unavailable')
            trials.append(trial)
            if skip:
                trial['directory_track'] = list(addresses[skip['directory_track_index']])
                boot_hash = hashlib.sha256()
            with raw.open('wb') as stream:
                for index, address in enumerate(addresses):
                    sectors = slots[address]
                    if skip and index < skip['directory_track_index']:
                        for payload in sectors:
                            boot_hash.update(payload)
                    if skip and index == skip['directory_track_index']:
                        if stream.tell() != skip['directory_offset']:
                            raise backend.Failure('physical_mapping', 'The recorded boot length differs from the trial.')
                        trial['boot_sha256'] = boot_hash.hexdigest()
                    stream.writelines(map(complement_payload, sectors) if complement_data else sectors)
            probe = adapter().request(dict(v=1, id='compare-orders', op='list', image=str(raw),
                                           format=fmt, container='raw'), defs_override=trial_definition)
            if stop.is_set() or probe.get('error') == 'cancelled':
                raise backend.Failure('cancelled')
            if not probe['ok']:
                trial['error'] = probe['error']
                continue
            entries = probe['result']['entries']
            trial['file_count'] = len(entries)
            if not entries:
                trial['status'] = 'empty'
                continue
            quality, findings = consistency_evidence(raw, fmt, trial_definition, directory)
            trial.update(consistency=quality, findings=findings)
            if quality != 'clean':
                if quality == 'findings':
                    trial['status'] = 'findings'
                continue
            if len(entries) > 128 or sum(e['size'] for e in entries) > 32*1024*1024:
                trial['status'] = 'limit'
                continue
            try:
                manifest = extraction_manifest(raw, fmt, trial_definition, entries, directory)
            except backend.Failure as error:
                if error.code == 'cancelled' or stop.is_set():
                    raise
                trial['error'] = error.code
                continue
            trial.update(status='complete', files={e['name']: dict(bytes=e['bytes'], sha256=e['sha256'])
                                                   for e in manifest})
        checked_bytes()
        if stop.is_set():
            raise backend.Failure('cancelled')
        result = dict(id=fmt, definition_sha256=catalogue.digest(definition), sector_order='ascending_id',
                      physical_tracks=shape[0], sectors_per_track=shape[1], sector_bytes=shape[2],
                      **compare_manifests(trials))
        if skip:
            result.update(skip_hypothesis=skip, fm_track=density['fm'], track_basis='physical_cylinder_head')
            mfm_bytes = skip['additional_prefix_bytes'] + skip['reserved_mfm_bytes']
            result['summary'] += (f" SKIP trial. The directory starts at byte {skip['directory_offset']:,} "
                                  f"after {skip['fm_bytes']:,} FM bytes and {mfm_bytes:,} MFM bytes.")
        if numbering:
            result.update(recorded_numbering=numbering['pattern'], track_basis='physical_cylinder_head',
                          complement_data=complement_data)
            result['summary'] += (f" {numbering['pattern']} describes the sector headers. "
                                  "Each trial uses physical track positions. ")
            result['summary'] += ("Payload bits were inverted before filesystem skew." if complement_data
                                  else "Payload bytes were read as captured.")
        return result

    def xer7_reading(source, data, directory, rid):
        """Rebuild the private, evidence-bound layout on both inspect and open."""
        from capture_extent import xer7_region
        region = xer7_region(recovery_tracks(data, 'td0', directory))
        if not region:
            return None
        fmt = 'xer7-outback'
        definition = (f'diskdef {fmt}\n'
                      '# Provisional 22DISK XER7 read-only projection for this TD0.\n'
                      '# Recorded heads 0xF0 and 0xF2. OUTBACK, ascending sector IDs.\n'
                      '# Source SHA-256: ' + hashlib.sha256(data).hexdigest() + '\n'
                      '  tracks 80\n  sectrk 9\n  seclen 512\n  boottrk 2\n'
                      '  maxdir 64\n  blocksize 2048\n  skew 1\n  os 2.2\n'
                      f"  workbench:blocks={region['allocation_blocks']}\nend\n")
        geometry = describe(fmt, definition, directory)
        if geometry.get('allocation_blocks') != region['allocation_blocks']:
            return None
        viewed = evaluate_scoped_view(source, data, 'td0', fmt, definition, geometry,
                                      directory, rid, extent=region)
        if not viewed:
            return None
        evaluation, listing, _ = viewed
        evidence = (f"22DISK XER7 · Xerox 16/8 · OUTBACK · {len(listing['entries'])} files fully read"
                    " · recorded heads 0xF0/0xF2 · provisional")
        row = dict(id=fmt, origin='recorded_address', status='hypothesis', support='plausible',
                   definition=definition, definition_sha256=catalogue.digest(definition),
                   geometry=geometry, files=len(listing['entries']), evaluation=evaluation, evidence=evidence)
        return row, viewed

    def propose_near_matches(source,data,container,directory,rid,*,inventory=None,raw_hypothesis=None,known=None):
        from near_match import variants,layout_comments,MAX_RESULTS
        from types import SimpleNamespace
        known=known or {};observed=None;shape=None;convention=None;mixed=None;uniform_tables=None
        extent=bounded_capture_extent(source,data,container,directory) if not raw_hypothesis else None
        if not extent and container in ('imd','td0'):
            convention=recorded_head_convention(data,container,directory)
        elif not extent and container=='raw':
            linked=linked_raw_capture(source,data,directory)
            if linked:
                from address_convention import convention_tracks
                convention=convention_tracks([dict(cylinder=t['cylinder'],head=t['head'],sectors=[
                    dict(r,cylinder=r['recorded_cylinder'],head=r['recorded_head'],healthy=r['identified'] and r['payload_healthy'])
                    for r in t['sectors']]) for t in linked['tracks']])
        if not extent and not convention and container in ('imd','td0','raw'):
            from capture_extent import mixed_boot_shape
            recorded=linked['tracks'] if container=='raw' and linked else recovery_tracks(data,container,directory)
            if container=='imd':
                anchor=linked_imd_capture(source,data,directory)
                if anchor:recorded=anchor['tracks']
            mixed=mixed_boot_shape(recorded)
        if not extent and not mixed and not raw_hypothesis and container in ('imd','td0','raw'):
            from capture_extent import complete_uniform_region
            source_link=linked_raw_capture(source,data,directory) if container=='raw' else None
            physical=source_link['tracks'] if source_link else recovery_tracks(data,container,directory)
            region=complete_uniform_region(physical)
            if region:
                from dpb_probe import parameter_tables
                body=region['recorded'];payload=b''.join(row['payload'] for row in sorted(body,key=lambda row:(row['cylinder'],row['head'])))
                uniform_tables=parameter_tables(payload,len(body),len(body[0]['ids']),body[0]['size'])
                if uniform_tables:extent=region
            if extent and source_link:extent['linked_capture']={k:v for k,v in source_link.items() if k!='tracks'}
        if extent:
            observed=[SimpleNamespace(cylinder=t['cylinder'],head=t['head'],size=t['size'],sectors=t['ids'],mode=None) for t in extent['recorded']]
        elif mixed:
            if mixed.get('filtered_tracks'):recorded=mixed['filtered_tracks']
            observed=[SimpleNamespace(cylinder=t['cylinder'],head=t['head'],size=t['sectors'][0]['size'],sectors=tuple(s['id'] for s in t['sectors']),mode=None) for t in recorded]
            shape=mixed['shape']
        elif convention:
            observed=[SimpleNamespace(cylinder=t['cylinder'],head=t['head'],size=t['size'],sectors=t['ids'],mode=None) for t in convention]
        elif container=='imd':
            try: observed=list(inspect_imd(data)[0].values())
            except MappingError:return [],0,0,'Capture findings prevent uniform near-match trials.',{}
        elif container=='td0' and inventory:
            observed=[SimpleNamespace(cylinder=c,head=h,size=len(next(iter(parts.values()))),sectors=tuple(parts),mode=None)
                      for (c,h),parts in inventory.items() if parts]
            if len(observed)!=len(inventory):return [],0,0,'Empty tracks require separate layout investigation.',{}
        elif container!='raw':return [],0,0,'',{}
        if observed and not mixed:
            shapes={(t.size,len(t.sectors)) for t in observed}
            if len(shapes)!=1:return [],0,0,'Mixed track layouts require separate investigation.',{}
            size,sectors=next(iter(shapes));shape=(len(observed),sectors,size)
        bases=[(name,text,describe(name,text,directory)) for name,text in definitions.items()]
        candidates,limited=variants(bases,shape=shape,raw_bytes=len(data) if container=='raw' else None)
        tables=[]
        if extent:
            from dpb_probe import parameter_tables,translation_evidence,variants as dpb_variants
            recorded=extent['recorded'];payload=b''.join(t['payload'] for t in sorted(recorded,key=lambda t:(t['cylinder'],t['head'])))
            tables=uniform_tables or parameter_tables(payload,len(recorded),len(recorded[0]['ids']),recorded[0]['size'])
            for table in tables:table['translation_evidence']=translation_evidence(payload,table,recorded[0]['size'],min(65536,8*len(recorded[0]['ids'])*recorded[0]['size']))
        elif mixed:
            from dpb_probe import parameter_tables,translation_evidence
            payload=b''.join(s['payload'] for t in sorted(recorded,key=lambda t:(t['cylinder'],t['head'])) for s in sorted(t['sectors'],key=lambda s:s['id']))
            from dpb_probe import mixed_prefix_tables
            tables=parameter_tables(payload,*shape)+mixed_prefix_tables(payload,*shape,mixed['prefix_tracks'],mixed['prefix_bytes'])
            if shape[2]>128:tables += [dict(row,recorded_sector_bytes=shape[2]) for row in mixed_prefix_tables(payload,shape[0],shape[1]*shape[2]//128,128,mixed['prefix_tracks'],mixed['prefix_bytes'])]
            for table in tables:table['translation_evidence']=translation_evidence(payload,table,shape[2])
        elif container=='raw' and not raw_hypothesis:
            from dpb_probe import raw_parameter_tables,translation_evidence
            tables=raw_parameter_tables(data)
            for table in tables:table['translation_evidence']=translation_evidence(data,table,128)
        if tables:
            from dpb_probe import variants as dpb_variants
            extra,dpb_limited=dpb_variants(tables);candidates=extra+candidates;limited=limited or dpb_limited
        results=[];tested=0;matches=0;verification_limited=0;extracted_bytes=0;extracted_files=0
        ambiguous_order = False
        confirmed_record_orders=set();confirmed_skips=0
        for candidate in candidates:
            if stop.is_set():raise backend.Failure('cancelled')
            table=candidate.get('table') or {}
            table_key=json.dumps([table.get('parameters'),table.get('external_boot_prefix'),table.get('physical_tracks')],sort_keys=True) if table else None
            if table_key in confirmed_record_orders:
                confirmed_skips+=1;continue
            fmt,definition=candidate['id'],candidate['definition']
            try:
                geometry=describe(fmt,definition,directory)
                if any(geometry.get(key)!=value for key,value in known.items()):continue
                tested+=1
                if extent:
                    viewed=evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,extent=extent)
                    if not viewed and candidate.get('table'):
                        viewed=evaluate_recovery(source,data,container,fmt,definition,geometry,directory,rid)
                    if not viewed:continue
                    evaluation,listing,mapping=viewed
                elif mixed:
                    viewed=evaluate_scoped_view(source,data,container,fmt,definition,geometry,directory,rid,inventory,observed_mixed=mixed)
                    if not viewed:continue
                    evaluation,listing,mapping=viewed
                else:
                    evaluation,listing,mapping=evaluate_candidate(source,data,container,fmt,definition,geometry,directory,rid,
                        inventory=inventory,detecting=True,raw_layout=raw_hypothesis,allow_scoped=convention is not None)
                nominal_definition=definition
                definition=evaluation.get('effective_definition',definition)
                geometry=describe(fmt,definition,directory)
                entries=listing['entries']
                recovery=evaluation['layout'].get('source_view',{})
                if (recovery.get('blocked_files') and not recovery.get('recorded_parameter_evidence')) or recovery.get('boot_complete') is False:continue
                short=(candidate.get('table') or {}).get('source_extent',{})
                missing=evaluation['layout'].get('missing_bytes',0)
                qualified_short=(container=='raw' and missing and short.get('missing_bytes')==missing
                    and short.get('available_bytes')==len(data) and short.get('nominal_bytes')==len(data)+missing
                    and geometry['boot_sectors']*geometry['sector_size']<=len(data))
                if not entries or (missing and not qualified_short) or evaluation['layout'].get('trailing_bytes'):continue
                quality,count=consistency_evidence(directory/'candidate.raw',fmt,definition,directory)
                if quality!='clean':continue
                total=sum(entry['size'] for entry in entries)
                if len(entries)>256 or total>64*1024*1024 or extracted_bytes+total>128*1024*1024 or extracted_files+len(entries)>1024:
                    verification_limited+=1;continue
                evaluation['consistency']=dict(status='clean',findings=0)
                verified=evaluation.get('file_verification')
                if not verified or verified.get('status')!='complete':
                    verified=complete_extraction(directory/'candidate.raw',fmt,definition,entries,directory)
                evaluation['file_verification']=verified
                evaluation['content_evidence']=verified.get('content_evidence',{})
                if qualified_short:
                    evaluation.update(effective_definition=definition,effective_geometry=geometry)
                    evaluation['layout'].update(kind='read_only_filesystem_view',source_view=dict(kind='short_raw_dpb',
                        **short,all_directory_file_and_reserved_bytes_present=True,missing_bytes_filled=False,
                        physical_geometry_confirmed=False))
                extracted_bytes+=total;extracted_files+=len(entries)
                if candidate.get('requires_content_confirmation'):
                    content=verified.get('content_evidence',{})
                    if content.get('matched_files',0)<2 or content.get('matched_bytes',0)<4096:continue
                    if table_key:confirmed_record_orders.add(table_key)
                comments=layout_comments(tracks=observed,raw_hypothesis=raw_hypothesis,
                    side_order=evaluation['layout'].get('side_order',evaluation['layout'].get('source_view',{}).get('order')),preset=geometry.get('libdsk_format',''),source_sha256=hashlib.sha256(data).hexdigest())
                if candidate.get('record_order_hypothesis'):comments+='# Within-sector record-order hypothesis supported by at least two independently known complete file contents: '+json.dumps(candidate['record_order_hypothesis'],sort_keys=True)+'.\n'
                if candidate.get('table'):
                    if candidate['table'].get('addressing')=='logical_128_byte_records':
                        comments+='# RAW addressing uses 128-byte CP/M records; physical sector size, cylinders and heads remain unknown.\n'
                    comments+='# Recorded CP/M DPB byte offsets in the ascending physical-track view: '+','.join(map(str,candidate['table']['offsets']))+'.\n'
                    comments+='# Parameter bytes constrain allocation and extent packing; sector translation is checked separately.\n'
                    translation_links=candidate['table'].get('translation_evidence',[])
                    if translation_links:comments+='# DPH pointers link the recorded DPB to XLT bytes; corroborated sector translations: '+'; '.join(','.join(map(str,order)) for order in sorted({tuple(row.get('skew_table',[])) for row in translation_links}))+'.\n'
                    extensions={tuple(sorted(row['deblocking_extension'].items())) for row in translation_links if row.get('deblocking_extension')}
                    for values in sorted(extensions)[:4]:
                        ext=dict(values)
                        comments+=f"# Recorded deblocking extension: {ext['sector_bytes']} bytes/sector, size code {ext['size_code']}, final sector ID {ext['last_sector_id']}, controller gap 0x{ext['gap']:02X}.\n"
                    if extensions:comments+='# Controller fields are recorded evidence; no LibDsk preset or format-gap value is inferred.\n'
                if extent:
                    comments+='# Filesystem search uses a complete recorded region; all original records are retained.\n'
                    if extent['excluded_tracks']:comments+='# Trailing unaddressed scan tracks excluded only from this filesystem view: '+str(len(extent['excluded_tracks']))+'.\n'
                    comments+='# Open as a read-only interpretation; a candidate does not repair or discard original records.\n'
                if mixed:
                    comments+='# Observed nonuniform boot prefix: '+str(mixed['prefix_tracks'])+' physical tracks, '+str(mixed['prefix_bytes'])+' bytes.\n'
                    comments+='# Uniform data-track search constraint: '+str(shape[1])+' sectors/track, '+str(shape[2])+' bytes/sector; original boot bytes retained.\n'
                head_labels=evaluation['layout'].get('source_view',{}).get('head_labels')
                if head_labels:
                    comments+='# Recorded head labels by physical side: '+', '.join(str(h)+'='+str(label) for h,label in head_labels.items())+'.\n'
                    comments+='# Original addresses are retained; Workbench uses a read-only physical-side interpretation.\n'
                definition=definition.replace('\n','\n'+comments,1)
                candidate.update(definition=definition,nominal_definition=nominal_definition,definition_sha256=catalogue.digest(definition),geometry=geometry,
                    evaluation=evaluation,files=len(entries),origin='near_match',status='hypothesis',raw_layout=raw_hypothesis,
                    mapping=strict_profile(mapping) if mapping else None)
                field=candidate['change']['field'];before=candidate['change']['before'];after=candidate['change']['after']
                label={'recorded_dpb':'Recorded parameter table','boot_sectors':'Reserved sectors','block_size':'Block bytes','directory_entries':'Directory entries','skew':'Sector skew'}[field]
                candidate['evidence']=(f'Recorded CP/M parameter table · {"tested recorded translation" if candidate["skew"] is None else "tested skew "+str(candidate["skew"])} · {len(entries)} files fully read; structural checks passed' if candidate.get('table') else f'Based on {candidate["based_on"][0]} · {label} {before} → {after} · {len(entries)} files fully read; structural checks passed')
                content=evaluation['content_evidence']
                if content.get('matched_files'):candidate['evidence']+=f" · {content['matched_files']} known file-content matches"
                if qualified_short:candidate['evidence']+=f' · {missing} unallocated tail bytes absent; read-only, no bytes filled'
                matches+=1
                if len(results)<MAX_RESULTS:results.append(candidate)
            except backend.Failure as error:
                if error.code=='cancelled' or stop.is_set():raise backend.Failure('cancelled') from error
                if isinstance(error, CandidateFailure):
                    trials = error.evaluation['layout'].get('side_order_trials', [])
                    if sum(t['accepted'] for t in trials) > 1:
                        ambiguous_order = True
        results.sort(key=lambda row:(-row['evaluation']['content_evidence'].get('matched_files',0),
                                     -row['evaluation']['content_evidence'].get('matched_bytes',0),row['id']))
        incomplete=limited or verification_limited>0
        for row in results:
            row['support']='ambiguous' if matches>1 else 'plausible' if incomplete else 'strongly_supported'
        note=(f'Bounded definition investigation tested {tested} alternatives. '
              f'{matches} alternatives passed structural checks and complete extraction. '
              'These are interpretations, not historical machine identifications.') if tested else ''
        if tables:note+=f' {len(tables)} recorded CP/M parameter table(s) matched the observed volume; sector translation was tested separately.'
        if confirmed_skips:note+=f' {confirmed_skips} further trials for the same DPB were omitted after a deblocking model matched multiple complete known files.'
        if incomplete:note+=' The bounded search or extraction limit was reached; investigation is incomplete.'
        if matches>MAX_RESULTS:note+=f' Showing {MAX_RESULTS} of {matches} supported alternatives.'
        if ambiguous_order and not results:
            note += ' Multiple side orders passed. Select a physical mapping before trying wider geometry changes.'
        return results,tested,matches,note,dict(tested=tested,matches=matches,incomplete=incomplete,
            ambiguous_side_order=ambiguous_order,
            recorded_parameter_tables=[{key:value for key,value in table.items() if key!='body'} for table in tables],
            verification_limited=verification_limited,extracted_files=extracted_files,extracted_bytes=extracted_bytes)

    def propose_diskdefs(source, data, container, directory, rid, *, inventory, working):
        # RAW length alone cannot establish track geometry. A working session
        # supplies its selected geometry; structured input can supply observed geometry.
        if working and not session['geometry'].get('boot_geometry') and not session['geometry']['offset']:
            geometry = session['geometry']
            size, tracks, sectors = (geometry[key] for key in ('sector_size', 'tracks', 'sectors_per_track'))
            reserved = tuple(dict.fromkeys((geometry['boot_sectors'], sectors, 2 * sectors)))
            skews = tuple(dict.fromkeys((tuple(geometry['skew_table']), 0, 6)))
            blocks = tuple(dict.fromkeys((geometry['block_size'], 1024, 2048)))
            entries = tuple(dict.fromkeys((geometry['directory_entries'], 32, 64)))
        elif container == 'dsk':
            size, tracks, sectors = 512, 40, 10
            reserved, skews, blocks, entries = (0, 10, 20), (0, 2, 6), (1024, 2048, 4096), (16, 32, 64, 128)
        elif (container == 'td0' and inventory and set(inventory) == {(i, 0) for i in range(len(inventory))}
              and len({(len(parts),tuple(sorted({len(payload) for payload in parts.values()}))) for parts in inventory.values()})==1):
            tracks = len(inventory)
            first = inventory[0, 0]
            sizes = {len(payload) for payload in first.values()}
            if len(sizes) != 1:
                return [], 0, 0, 'The observed sector sizes are mixed.'
            size, sectors = sizes.pop(), len(first)
            reserved, skews, blocks, entries = (0, sectors, 2 * sectors), (0, 2, 6), (1024, 2048, 4096), (16, 32, 64, 128)
        else:
            linked=linked_raw_capture(source,data,directory) if container=='raw' else linked_imd_capture(source,data,directory) if container=='imd' else None
            recorded=linked['tracks'] if linked else recovery_tracks(data,container,directory) if container in ('imd','td0') else []
            from capture_extent import complete_uniform_region,mixed_boot_shape
            region=bounded_capture_extent(source,data,container,directory) or complete_uniform_region(recorded)
            mixed=mixed_boot_shape(recorded)
            if container=='raw' and not linked:return [],0,0,'RAW has no independently observed track layout for a geometry search.'
            if not (region or mixed):return [],0,0,'A complete supported recorded layout is needed for geometry search.'
            if mixed:tracks,sectors,size=mixed['shape']
            else:
                tracks=len(region['recorded']);sectors=len(region['recorded'][0]['ids']);size=region['recorded'][0]['size']
            reserved,skews,blocks,entries=(0,sectors,2*sectors),(0,2,6),(1024,2048,4096),(16,32,64,128)
            if mixed:reserved=tuple(dict.fromkeys((*reserved,mixed['prefix_tracks']*sectors)))

        proposals, tested, matches = [], 0, 0
        extracted_files=extracted_bytes=0;limited=False
        for boot, skew, block, count in product(reserved, skews, blocks, entries):
            if stop.is_set():
                raise backend.Failure('cancelled')
            if block < size or block % size or boot >= tracks * sectors:
                continue
            if isinstance(skew, tuple):
                # Omit long explicit tables rather than exceed cpmtools' line limit.
                skew_line = 'skewtab ' + ','.join(map(str, skew))
                if len(skew_line) > 250:
                    continue
            else:
                skew_line = f'skew {skew}'
            body = (f' seclen {size}\n tracks {tracks}\n sectrk {sectors}\n blocksize {block}\n'
                    f' maxdir {count}\n '+(f' boottrk {boot//sectors}\n' if boot%sectors==0 else f' boottrk 0\n bootsec {boot}\n')+f' {skew_line}\n os 2.2\nend\n')
            identifier = 'candidate-' + hashlib.sha256(body.encode('ascii')).hexdigest()[:12]
            if identifier in definitions:
                continue
            definition = f'diskdef {identifier}\n' + body
            tested += 1
            try:
                geometry = describe(identifier, definition, directory)
                evaluation, listing, _ = evaluate_candidate(
                    source, data, container, identifier, definition, geometry, directory, rid,
                    inventory=inventory, detecting=True)
            except backend.Failure as error:
                if error.code == 'cancelled':
                    raise
                continue
            if not listing['entries'] or evaluation['layout'].get('missing_bytes'):
                continue
            recovery=evaluation['layout'].get('source_view',{})
            if recovery.get('blocked_files') or recovery.get('boot_complete') is False:continue
            nominal=definition;definition=evaluation.get('effective_definition',definition)
            status, _ = consistency_evidence(directory / 'candidate.raw', identifier, definition, directory)
            if status != 'clean':
                continue
            total=sum(e['size'] for e in listing['entries'])
            if extracted_files+len(listing['entries'])>1024 or extracted_bytes+total>128*1024*1024:
                limited=True;continue
            try:verified=complete_extraction(directory/'candidate.raw',identifier,definition,listing['entries'],directory)
            except backend.Failure as error:
                if error.code=='cancelled' or stop.is_set():raise
                continue
            extracted_files+=len(listing['entries']);extracted_bytes+=total
            evaluation.update(consistency=dict(status='clean',findings=0),file_verification=verified,
                              content_evidence=verified.get('content_evidence',{}))
            matches += 1
            if len(proposals) < 108:
                proposals.append(dict(id=identifier, definition=definition,nominal_definition=nominal,
                                      definition_sha256=catalogue.digest(definition),geometry=describe(identifier,definition,directory),
                                      evaluation=evaluation,files=len(listing['entries']),origin='geometry_search',status='hypothesis',
                                      evidence=f'{block:,}-byte blocks · {count} directory entries · {boot} boot sectors · '
                                               + ('Explicit skew table' if isinstance(skew, tuple) else f'Skew {skew}')
                                               +f" · {len(listing['entries'])} files fully read"))
        proposals.sort(key=lambda r:(-r['evaluation']['content_evidence'].get('matched_files',0),-r['evaluation']['content_evidence'].get('matched_bytes',0),
            -r['files'],-r['geometry']['directory_entries'],r['geometry']['block_size'],r['id']))
        for row in proposals:row['support']='ambiguous' if matches>1 else 'plausible' if limited else 'strongly_supported'
        return proposals[:8],tested,matches,f'Bounded recorded-geometry search: {tested} trials; {matches} layouts passed consistency and complete extraction.'+(' Showing eight alternatives.' if matches>8 else '')+(' Extraction budget reached.' if limited else '')

    def validate_investigation_container(data, container):
        if data.startswith(b'EXTENDED CPC DSK File'):
            raise backend.Failure('unsupported_container', 'Extended CPCEMU DSK is outside the supported container scope.')
        if container not in ('raw', 'dsk', 'td0', *structured):
            raise backend.Failure('unsupported_container', f'Unsupported container: {container}')
        if data.startswith(DSK_MAGIC) != (container == 'dsk'):
            raise backend.Failure('container_mismatch', 'The image header does not match the selected container.')

    def extent_change(row):
        """Describe a byte within one 32-byte directory entry, never a file offset."""
        field = {'invalid_extent_low': ('EX', 12, 0x1f),
                 'invalid_extent_high': ('S2', 14, 0x3f)}.get(row.get('code'))
        if not field:
            return None
        name, offset, mask = field
        slot, before = row.get('slot'), row.get('observed')
        if type(slot) is not int or slot < 0 or type(before) is not int or not mask < before <= 255:
            return None
        return dict(field=name, slot_offset=offset, keep_mask=mask, after=before & mask)

    def check_filesystem(request):
        """Check a tab revision or a separately selected image under an explicit definition."""
        with tempfile.TemporaryDirectory(prefix='cpmimage-check-') as temp:
            directory = Path(temp)
            if 'session' in request:
                if any(key in request for key in ('image', 'format', 'container')):
                    raise backend.Failure('invalid_request', 'Choose either an active session or an external image.')
                context = dict(working_revision(request), mode='working', container='raw',
                               read_only=session.get('read_only', False), base_sha256=session.get('sha'),
                               repair_layout=not (session['geometry'].get('offset') or
                                                  session['geometry'].get('boot_geometry')))
                working, definition = session['image'], session['definitions']
            else:
                fmt = request.get('format')
                definition = lookup(fmt)
                if definition is None:
                    raise backend.Failure('unknown_format', 'Select an explicit definition from the active catalogue.')
                if not isinstance(request.get('image'), str) or not request['image']:
                    raise backend.Failure('invalid_request', 'Choose an image to check.')
                source = Path(request['image']).absolute()
                data = read_image(source)
                container = image_container(source, data, request.get('container'))
                context = dict(mode='external', source_name=source.name, format=fmt,
                               container=container, source_sha256=hashlib.sha256(data).hexdigest(),
                               definition_sha256=catalogue.digest(definition))
                try:
                    validate_investigation_container(data, container)
                    working = directory / 'image.raw'
                    if container == 'raw':
                        # The diagnostic reader reports missing directory or data
                        # sectors itself, including a partial final RAW sector.
                        working.write_bytes(data)
                    else:
                        geometry = describe(fmt, definition, directory)
                        profile = definition_layouts.get((fmt, catalogue.digest(definition)))
                        if profile and profile.get('recorded_heads') and container != 'imd':
                            raise backend.Failure('unsupported_mapping', 'Use the original IMD for recorded head checks.')
                        if container == 'td0':
                            teledisk_raw(source, teledisk_inventory(data, directory), geometry, working, interpretation=(fmt,definition))
                        else:
                            working, _, _ = stage_image(source, data, container, geometry, directory,
                                                        proposed_profile=profile if profile and profile.get('recorded_heads') else None,
                                                        interpretation=(fmt,definition))
                except backend.Failure as error:
                    if stop.is_set() or error.code == 'cancelled':
                        raise backend.Failure('cancelled') from error
                    return dict(context, status='incomplete', phase='container',
                                code=error.code, message=error.message, findings=[], finding_count=0, omitted=0)
            if stop.is_set():
                raise backend.Failure('cancelled')
            (directory / 'diskdefs').write_text(definition, encoding='utf-8')
            report = adapter().native(directory, 'filesystem-check', working, context['format'], 'raw')
            if stop.is_set():
                raise backend.Failure('cancelled')
            report.pop('v')
            report.pop('ok')
            for row in report['findings']:
                change = extent_change(row)
                if change:
                    row['extent_change'] = change
            return dict(context, **report)

    def repair_extent_flags(candidate, edit_dir, revision):
        # Only repair findings whose correction preserves cpmtools' masked
        # extent number. A mixed or incomplete report needs manual review.
        fmt = session['format']
        geo = session['geometry']
        if geo.get('offset') or geo.get('boot_geometry'):
            raise backend.Failure('unsupported_repair', 'This layout has no verified directory byte mapping.')
        report = adapter().native(edit_dir, 'filesystem-check', candidate, fmt, 'raw')
        findings = report['findings']
        # Recompute from the private candidate. Never accept offsets or values from the UI.
        changes = [extent_change(row) for row in findings]
        if (report['status'] != 'findings' or report['omitted'] or not findings
                or report['finding_count'] != len(findings) or not all(changes)):
            raise backend.Failure('unsupported_repair', 'Only complete reports containing extent flag findings can be repaired.')
        sector_size = geo['sector_size']
        blocks = {}
        with candidate.open('r+b') as stream:
            for row, change in zip(findings, changes):
                block, relative = divmod(row['slot'] * 32 + change['slot_offset'], geo['block_size'])
                if block not in blocks:
                    blocks[block] = adapter().native(edit_dir, 'filesystem-structure', candidate, fmt, 'raw',
                                                     'sector_slots', 0, 1, block)['slots']
                sector, offset = divmod(relative, sector_size)
                track, slot = blocks[block][sector]
                address = (track * geo['sectors_per_track'] + slot) * sector_size + offset
                stream.seek(address)
                observed = row['observed']
                if stream.read(1) != bytes((observed,)):
                    raise backend.Failure('stale_revision', 'The mapped directory byte differs from the finding.')
                stream.seek(address)
                stream.write(bytes((change['after'],)))
        verified = adapter().native(edit_dir, 'filesystem-check', candidate, fmt, 'raw')
        if verified['status'] != 'clean':
            raise backend.Failure('unsupported_repair', 'The repaired copy did not pass the filesystem check.')
        working_revision({'session': session['token'], 'revision': revision})

    def render_record(record):
        try:
            from disk_format import DiskFormatError, render_definition
        except ImportError as error:
            raise backend.Failure('editor_unavailable', 'Disk format validation requires jsonschema.') from error
        try:
            return render_definition(record)
        except DiskFormatError as error:
            raise backend.Failure('invalid_definition', str(error)) from error

    def merged_definitions(base, records):
        combined = base.copy()
        layouts = {}
        for record in records:
            rendered = render_record(record)
            if rendered.identifier in combined:
                bundled = catalogue_provenance.get(rendered.identifier)
                if not bundled or bundled.get('definition_sha256') != catalogue.digest(combined[rendered.identifier]):
                    raise backend.Failure('definition_conflict', f'Duplicate format identifier {rendered.identifier}.')
                # A newly bundled name must not prevent opening an existing user
                # store. Preserve its explicitly saved interpretation and explain
                # the shadowed bundled entry; neither stored record is changed.

            combined[rendered.identifier] = rendered.text
            if record.get("layout") is not None:layouts[rendered.identifier, rendered.revision] = record["layout"]
            definition_records[rendered.identifier,rendered.revision]=record
        definition_layouts.update(layouts)
        return combined

    def editor(request):
        nonlocal definitions, saved_loaded
        import historical_import as historical
        op = request['op']
        if op == 'definition_list':
            records, unsupported = store.records()
            matched=[]
            for text in base_definitions.values():
                try:
                    imported=catalogue.import_definition(text)
                    if not imported.diagnostics:matched.append(imported.record)
                except catalogue.CatalogueError:
                    pass
            return dict(records=records, unsupported=unsupported, catalogue_records=matched)
        if op == 'definition_import':
            text = request.get('text')
            if 'catalogue_identifier' in request:
                identifier = request['catalogue_identifier']
                text = lookup(identifier) if identifier in layout_aliases else base_definitions.get(identifier)
                if not text:
                    text = catalogue_provenance.get(request['catalogue_identifier'], {}).get('definition')
                if not text:
                    raise backend.Failure('unknown_format', 'Select a standalone catalogue definition.')
            if isinstance(text,str) and text.lstrip().startswith('{'):
                imported_record=json.loads(text);render_record(imported_record)
                from uuid import uuid4
                imported_record['record_id']=str(uuid4())
                source = imported_record.get('import_source', {}).get('diskdefs_text', '')
                notes = []
                if historical.is_historical(source):
                    notes = [asdict(d) for d in historical.convert(source, check_record=imported_record).diagnostics]
                return dict(record=imported_record, diagnostics=notes)
            if 'catalogue_identifier' not in request:
                selected = historical.select(text, request.get('block_index'))
                if isinstance(selected, list):
                    return dict(choices=selected)
                text = selected
                if historical.is_historical(text):
                    try:
                        imported = historical.convert(text)
                    except historical.ReviewOnly as error:
                        return dict(review_only=str(error), source=text)
                    return dict(record=imported.record, diagnostics=[asdict(d) for d in imported.diagnostics])
            imported = catalogue.import_definition(text)
            links = catalogue_links(definitions, bundled_active and 'catalogue_identifier' in request)
            return dict(record=imported.record, diagnostics=[asdict(item) for item in imported.diagnostics],
                        catalogue_status=provenance_for(imported.record['identifier'], text, detailed=True, links=links))

        record = request['record']
        rendered = render_record(record)
        historical_profile = False
        if 'import_source' in record:
            source = record['import_source']['diskdefs_text']
            if historical.is_historical(source):
                try:
                    historical.convert(source, check_record=record)
                except catalogue.CatalogueError as error:
                    raise backend.Failure('unresolved_import', str(error)) from error
                if not record.get('layout'):
                    raise backend.Failure('unresolved_import', 'Keep the imported physical layout or create a new definition.')
                historical_profile = True
            elif op in ('definition_save', 'definition_export'):
                imported = catalogue.import_definition(source)
                unresolved = any(item.code != 'noncanonical_offset' for item in imported.diagnostics)
                if unresolved and request.get('resolved_import') is not True:
                    raise backend.Failure('unresolved_import', 'Resolve the imported directives before saving or exporting.')
        fmt, definition = rendered.identifier, rendered.text
        with tempfile.TemporaryDirectory(prefix='cpmimage-editor-') as temp:
            directory = Path(temp)
            geometry = describe(fmt, definition, directory)
            result = dict(diskdefs=definition, definition_sha256=rendered.revision, geometry=geometry)
            if op == 'definition_export' and record.get('layout'):
                layout = record['layout']
                if historical_profile or request.get('representation') == 'record':
                    # Retain the original block and all physical fields.
                    result['record_json'] = encode_record(record).decode('utf-8')
                elif is_outback_order([tuple(a) for a in layout['track_order']]):
                    raise backend.Failure('unsupported_mapping', 'Standalone diskdefs cannot encode OUTBACK traversal. Export the versioned interpretation instead.')
                elif layout.get('complement_data'):
                    raise backend.Failure('unsupported_transform', 'Standalone diskdefs cannot encode payload complementation. Export the versioned interpretation instead.')
            if op in ('definition_check_image', 'mapping_preview', 'mapping_write'):
                source = Path(request['image']).absolute()
                data = read_image(source)
                container = image_container(source, data, request.get('container'))
                if record.get('layout') is not None and container not in structured:
                    raise backend.Failure('unsupported_mapping', 'Explicit physical profiles can be verified against IMD, JV3 and DMK images. This source does not support that profile check; no physical layout has been inferred.')
                if op == 'definition_check_image':
                    validate_investigation_container(data, container)
                    evaluation, checked, mapping = evaluate_candidate(
                        source, data, container, fmt, definition, geometry, directory, request['id'], proposed_profile=record.get('layout'),raw_layout=request.get('raw_layout'))
                    quality, count = ('not checked', 0)
                    if evaluation['directory']['entries']:
                        quality, count = consistency_evidence(directory / 'candidate.raw', fmt, definition, directory)
                    evaluation['consistency'] = dict(status=quality, findings=count)
                    evaluation['rank'].extend(({'clean':0,'not checked':1,'findings':2}.get(quality,3), count))
                    content=evaluation.get('content_evidence',{})
                    evaluation['rank'].extend((-content.get('matched_files',0),-content.get('matched_bytes',0),int(bool(evaluation.get('recorded_parameter_conflicts')))))
                    if quality in ('clean','findings'):
                        evaluation['evidence'] += ' · consistency check passed' if quality == 'clean' else f' · {count} consistency findings'
                    result.update(checked, container=container, evaluation=evaluation,
                                  source_sha256=hashlib.sha256(data).hexdigest())
                    if mapping:
                        result['mapping'] = strict_profile(mapping)
                        result['mapping_source'] = evaluation['layout']['mapping_source']
                    return result
                profile = record.get('layout')
                if op == 'mapping_write' and profile and profile.get('recorded_heads'):
                    raise backend.Failure('unsupported_mapping', 'Keep recorded labels in the versioned interpretation.')
                if op == 'mapping_write':
                    if request.get('confirmed') is not True or container not in structured:
                        raise backend.Failure('confirmation_required', 'Confirm writing a structured image mapping.')
                    from disk_format import DiskFormatError, validate_mapping_sidecar
                    profile = request['profile']
                    try:
                        validate_mapping_sidecar(profile)
                    except DiskFormatError as error:
                        raise backend.Failure('invalid_mapping', str(error)) from error
                if op == 'mapping_preview':
                    if container not in structured:
                        raise backend.Failure('unsupported_container', 'Select an IMD, JV3, or DMK image.')
                    path = source.with_name(source.name + '.mapping.json')
                    original_data = mapping_bytes(path)
                    original_hash = mapping_hash(original_data)
                image, mapping, _ = stage_image(source, data, container, geometry, directory,
                                                proposed_profile=profile, interpretation=(fmt,definition))
                if op == 'mapping_preview':
                    if mapping_bytes(path) != original_data:
                        raise backend.Failure('source_changed', 'The mapping changed. Preview it again.')
                    result.update(profile=strict_profile(mapping), mapping_sha256=original_hash,
                                  previous_profile=json.loads(original_data) if original_data is not None else None)
                else:
                    path = source.with_name(source.name + '.mapping.json')
                    contents = (json.dumps(profile, indent=2) + '\n').encode('utf-8')
                    if len(contents) > catalogue.MAX_CATALOGUE_BYTES:
                        contents = (json.dumps(profile, separators=(',', ':')) + '\n').encode('utf-8')
                    if len(contents) > catalogue.MAX_CATALOGUE_BYTES:
                        raise backend.Failure('invalid_mapping', 'Mapping exceeds the 2 MiB sidecar limit.')
                    store.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
                    with native_lock(store.directory / '.mapping-write.lock'):
                        if mapping_hash(mapping_bytes(path)) != request['mapping_sha256']:
                            raise backend.Failure('source_changed', 'The mapping changed. Preview it again.')
                        if read_image(source) != data:
                            raise backend.Failure('source_changed', 'The image changed. Check it again.')
                        if stop.is_set():
                            raise backend.Failure('cancelled')
                        atomic_write(path, contents)
                    result['mapping_sha256'] = mapping_hash(contents)
            elif op == 'definition_save':
                if stop.is_set():
                    raise backend.Failure('cancelled')
                records = store.save(record, bundled_identifiers | base_definitions.keys(),
                                     lambda records: merged_definitions(base_definitions, records),
                                     request.get('record_sha256'))
                result['record_sha256'] = hashlib.sha256(encode_record(record)).hexdigest()
                definitions = merged_definitions(base_definitions, records)
                saved_loaded = True
            return result

    def mapping_bytes(path):
        try:
            data = read_image(path)
        except FileNotFoundError:
            return None
        if len(data) > catalogue.MAX_CATALOGUE_BYTES:
            raise backend.Failure('invalid_mapping', 'Mapping exceeds the 2 MiB sidecar limit.')
        return data

    def mapping_hash(data):
        return hashlib.sha256(data).hexdigest() if data is not None else None

    def perform(request):
        nonlocal snapshot, session, definitions, base_definitions, saved_loaded, bundled_active, td0_inspection, imd_inspection, imd_conversion, physical_comparison, investigation
        rid = request['id']
        try:
            op = request.get('op')
            if session and session.get('read_only') and op in ('edit', 'systems_import', 'imd_comment', 'save_plan', 'save', 'format_image', 'filesystem_repair'):
                raise backend.Failure('read_only', 'This filesystem view is open for read-only browsing. The original image is unchanged.')
            linked=session.get('linked_capture') if session else None
            if linked and op in ('export','preview','systems_export','source_metadata','capture_inspector'):
                if not Path(linked['path']).is_file() or hashlib.sha256(read_image(Path(linked['path']))).hexdigest()!=linked['sha256']:
                    raise backend.Failure('source_changed','The linked capture changed. Open the image again.')
            if session and session.get('recovery'):
                recovery=session['recovery']
                if op in ('export','preview') and (not isinstance(request.get('name'),str) or request['name'].upper() not in recovery['exports']):
                    raise backend.Failure('unavailable_file','This file depends on unavailable bytes or unresolved allocation references and cannot be exported.')
                if op in ('export','preview','systems_export') and session['source'] and hashlib.sha256(read_image(session['source'])).hexdigest()!=session['sha']:
                    raise backend.Failure('source_changed','The source changed. Open it again.')
                linked=recovery['report'].get('linked_capture')
                if linked and op in ('export','preview','systems_export') and (not Path(linked['path']).is_file() or hashlib.sha256(read_image(Path(linked['path']))).hexdigest()!=linked['sha256']):
                    raise backend.Failure('source_changed','The linked capture changed. Open the RAW image again.')
                if op=='systems_export' and not recovery['report']['boot_complete']:
                    raise backend.Failure('unavailable_boot','Boot tracks contain unavailable sectors; no boot bytes were exported.')
                if op in ('inspect_bytes','filesystem_structure','filesystem_check','comparison_manifest','comparison_fingerprints','comparison_recover','change_format') or ('session' in request and op not in ('export','preview','systems_export','source_metadata','capture_inspector')):
                    raise backend.Failure('read_only','This recovery view exposes only verified intact files and recorded boot bytes. Use source inspection for other evidence.')
            if not saved_loaded and op in ('inspect', 'open', 'new_image', 'filesystem_check'):
                definitions = merged_definitions(base_definitions, store.records()[0])
                saved_loaded = True
            if isinstance(op, str) and op in EDITOR_OPERATIONS:
                reply = dict(v=1, id=rid, ok=True, result=editor(request))
            elif op == 'console_context':
                records, _ = store.records()
                current = merged_definitions(base_definitions, records)
                # cpmtools commands need literal diskdef blocks for legacy -f names.
                console_aliases = active_aliases(current, bundled_active)
                current.update({n: item['definition'] for n, item in console_aliases.items()})
                if session:
                    current[session['format']] = session['definitions']
                reply = dict(v=1, id=rid, ok=True, result=dict(
                    definitions='\n'.join(current.values()),
                    formats=[dict(id=name, description=current[name].strip()) for name in sorted(current)]))
            elif op == 'catalogue':
                try:
                    path = Path(request['path']).resolve(strict=True) if request.get('path') else bundled_path
                    blocks = catalogue.definitions(catalogue.read_text(path), bundled=path == bundled_path)
                except (OSError, catalogue.CatalogueError) as error:
                    raise backend.Failure('invalid_catalogue', str(error)) from error
                if any(catalogue.RESEARCH_HOLD in block for block in blocks.values()):
                    raise backend.Failure('invalid_catalogue',
                        'This research master contains provisional entries held for review. '
                        'Use the bundled catalogue to browse them or import a single definition in the editor.')
                if path == bundled_path:
                    blocks['amstrad'] = ''
                records, _ = store.records()
                combined = merged_definitions(blocks, records)
                rows = validate_catalogue(combined, bundled=path == bundled_path)
                names = {record['identifier']: record.get('display_name') for record in records}
                for row in rows:
                    if names.get(row['id']):
                        row['display_name'] = names[row['id']]
                base_definitions = blocks
                bundled_active = path == bundled_path
                definitions = combined
                saved_loaded = True
                reply = dict(v=1, id=rid, ok=True, result=dict(formats=rows + (research_rows() if path == bundled_path else []), catalogue=str(path)))
            elif op in ('imd_conversion_plan', 'imd_convert'):
                if not imd_inspection or request.get('inspection') != imd_inspection['token']:
                    raise backend.Failure('stale_inspection', 'Reopen the original image.')
                if hashlib.sha256(read_image(imd_inspection['source'])).hexdigest() != imd_inspection['sha']:
                    raise backend.Failure('source_changed', 'The original image changed. Reopen it.')
                if op == 'imd_conversion_plan':
                    imd_conversion = None
                    try:
                        payload, physical = export_complete_double_sided(imd_inspection['inventory'])
                    except ImdError as error:
                        result = dict(available=False, reason=str(error))
                    else:
                        candidates = []
                        with tempfile.TemporaryDirectory(prefix='cpmimage-conversion-check-') as temporary:
                            directory = Path(temporary)
                            raw = directory / 'whole.raw'
                            raw.write_bytes(payload)
                            for fmt, definition in sorted(definitions.items()):
                                if stop.is_set(): raise backend.Failure('cancelled')
                                try:
                                    geometry = describe(fmt, definition, directory)
                                    if geometry.get('offset') or geometry.get('boot_geometry') or any(geometry.get(k) != v for k,v in physical.items()):
                                        continue
                                    evaluation, _, _ = evaluate_candidate(raw, payload, 'raw', fmt, definition, geometry, directory, rid, detecting=True)
                                    quality, count = consistency_evidence(directory / 'candidate.raw', fmt, definition, directory)
                                    if evaluation['layout'].get('missing_bytes') == 0 and quality == 'clean':
                                        candidates.append((fmt, definition))
                                except backend.Failure as error:
                                    if error.code == 'cancelled': raise
                        if len(candidates) != 1:
                            result = dict(available=False, reason='No unique, verified complete filesystem interpretation is available. The whole image remains read-only.')
                        else:
                            fmt, definition = candidates[0]
                            imd_conversion = dict(token=str(uuid.uuid4()), source_sha256=imd_inspection['sha'],
                                                  payload=payload, format=fmt, definition=definition)
                            result = dict(available=True, plan=imd_conversion['token'], format=fmt,
                                          sha256=hashlib.sha256(payload).hexdigest(), bytes=len(payload), heads=2,
                                          notice='The new double-sided RAW image preserves every sector payload and the complete checked filesystem. RAW does not retain IMD comments, timestamps, recording modes or capture metadata. The original IMD is unchanged.')
                else:
                    if not imd_conversion or request.get('plan') != imd_conversion['token'] or imd_conversion['source_sha256'] != imd_inspection['sha']:
                        raise backend.Failure('stale_plan', 'Review conversion again.')
                    if request.get('approved') is not True:
                        raise backend.Failure('confirmation_required', 'Approve the complete-image conversion first.')
                    destination = Path(request['destination']).absolute()
                    if destination.resolve() == imd_inspection['source'].resolve():
                        raise backend.Failure('invalid_destination', 'Choose a new file; the original must remain unchanged.')
                    with tempfile.TemporaryDirectory(prefix='cpmimage-conversion-') as temporary:
                        staged = Path(temporary) / 'complete.raw'
                        staged.write_bytes(imd_conversion['payload'])
                        adapter().publish(staged, destination)
                    result = dict(destination=str(destination), format=imd_conversion['format'], heads=2,
                                  bytes=len(imd_conversion['payload']), sha256=hashlib.sha256(imd_conversion['payload']).hexdigest())
                reply = dict(v=1, id=rid, ok=True, result=result)
            elif op == 'imd_detect_filesystems':
                if not imd_inspection or request.get('inspection') != imd_inspection['token']:
                    raise backend.Failure('stale_inspection', 'Reopen the original image.')
                if hashlib.sha256(read_image(imd_inspection['source'])).hexdigest() != imd_inspection['sha']:
                    raise backend.Failure('source_changed', 'The original image changed. Reopen it.')
                candidates, interpretations, views = [], set(), {}
                with tempfile.TemporaryDirectory(prefix='cpmimage-filesystem-check-') as temporary:
                    directory = Path(temporary)
                    inventory = imd_inspection['inventory']
                    for head in sorted({t['head'] for t in inventory['tracks']}):
                        for fmt, definition in sorted(definitions.items()):
                            if stop.is_set(): raise backend.Failure('cancelled')
                            try:
                                geometry = describe(fmt, definition, directory)
                                if geometry.get('boot_geometry'):
                                    continue
                                cylinders = geometry['tracks']
                                # The filesystem definition bounds the view. Extra captured
                                # tracks stay in the inventory; no sector inside it is skipped.
                                selected = [t for t in inventory['tracks'] if t['head'] == head and t['cylinder'] < cylinders]
                                uniform = not geometry.get('offset') and len(selected) == cylinders and all(
                                    t['size'] == geometry['sector_size'] and len(t['sectors']) == geometry['sectors_per_track']
                                    for t in selected)
                                payload = (export_head(dict(inventory, tracks=selected), head) if uniform else
                                           export_mixed_boot_view(inventory, head, geometry))
                                raw = directory / 'candidate.raw'
                                raw.write_bytes(payload)
                                evaluation, listing, _ = evaluate_candidate(raw, payload, 'raw', fmt, definition, geometry, directory, rid, detecting=True)
                                if evaluation['layout'].get('missing_bytes') or not listing['entries']:
                                    continue
                                quality, _ = consistency_evidence(raw, fmt, definition, directory)
                                if quality == 'clean':
                                    interpretation = (head, json.dumps(geometry, sort_keys=True))
                                    if interpretation not in interpretations:
                                        interpretations.add(interpretation)
                                        views[head, fmt] = payload
                                        candidates.append(dict(head=head, format=fmt, files=len(listing['entries'])))
                            except ImdError:
                                continue
                            except backend.Failure as error:
                                if error.code == 'cancelled': raise
                imd_inspection['views'] = views
                reply = dict(v=1, id=rid, ok=True, result=dict(filesystems=candidates))
            elif op in ('imd_inspection_track', 'imd_inspection_sector', 'imd_prepare_view'):
                if not imd_inspection or request.get('inspection') != imd_inspection['token']:
                    raise backend.Failure('stale_inspection', 'Reopen the ImageDisk inspection.')
                if op == 'imd_prepare_view':
                    if hashlib.sha256(read_image(imd_inspection['source'])).hexdigest() != imd_inspection['sha']:
                        raise backend.Failure('source_changed', 'The original ImageDisk archive changed. Reopen it.')
                    try:
                        if request.get('format'):
                            payload = imd_inspection.get('views', {}).get((request.get('head'), request['format']))
                            if payload is None:
                                raise ImdError('This filesystem view has not been verified. Reopen the image.')
                        else:
                            payload = export_head(imd_inspection['inventory'], request.get('head'))
                    except ImdError as error:
                        raise backend.Failure('physical_mapping', str(error)) from error
                    destination = Path(request['destination']).absolute()
                    if destination.resolve() == imd_inspection['source'].resolve():
                        raise backend.Failure('invalid_destination', 'Choose a file separate from the original ImageDisk archive.')
                    if stop.is_set():
                        raise backend.Failure('cancelled')
                    with tempfile.TemporaryDirectory(prefix='cpmimage-imd-head-') as temporary:
                        staged = Path(temporary) / 'head.raw'
                        staged.write_bytes(payload)
                        adapter().publish(staged, destination)
                    result = dict(destination=str(destination), bytes=len(payload),
                                  source_sha256=imd_inspection['sha'], sha256=hashlib.sha256(payload).hexdigest())
                else:
                    index = request.get('track')
                    if type(index) is not int or not 0 <= index < len(imd_inspection['inventory']['tracks']):
                        raise backend.Failure('unknown_track', 'Choose a recorded ImageDisk track.')
                    track = imd_inspection['inventory']['tracks'][index]
                    if op == 'imd_inspection_track':
                        result = dict(sectors=[{k: v for k, v in sector.items() if k != 'payload'}
                                               for sector in track['sectors']], read_only=True)
                    else:
                        index = request.get('sector')
                        if type(index) is not int or not 0 <= index < len(track['sectors']):
                            raise backend.Failure('unknown_sector', 'Choose a recorded sector.')
                        sector = track['sectors'][index]
                        result = dict(bytes=sector['payload'].hex(), read_only=True)
                reply = dict(v=1, id=rid, ok=True, result=result)
            elif op in ('td0_inspection_track', 'td0_inspection_sector'):
                if not td0_inspection or request.get('inspection') != td0_inspection['token']:
                    raise backend.Failure('stale_inspection', 'Reopen the TeleDisk inspection.')
                if op == 'td0_inspection_track':
                    address = request.get('track')
                    if (not isinstance(address, list) or len(address) != 2
                            or any(type(v) is not int for v in address)
                            or tuple(address) not in td0_inspection['tracks']):
                        raise backend.Failure('unknown_track', 'Choose a recorded TeleDisk track.')
                    result = dict(sectors=td0_inspection['tracks'][tuple(address)])
                else:
                    index = request.get('index')
                    if type(index) is not int or not 0 <= index < len(td0_inspection['records']):
                        raise backend.Failure('unknown_sector', 'Choose a recorded TeleDisk sector.')
                    row, payload = td0_inspection['records'][index]
                    result = dict(sector=row, bytes=payload.hex(), read_only=True)
                reply = dict(v=1, id=rid, ok=True, result=result)
            elif op in ('interpretation_choices', 'directory_preview'):
                from format_preview import source_info, compatibility, directory_preview, recorded_geometry, signature
                working = 'session' in request
                if working and (not session or request['session'] != session['token']):
                    raise backend.Failure('stale_session', 'Open the image again.')
                source = session['image'] if working else Path(request['image']).absolute()
                info, preview_container = source_info(source, 'raw' if working else request.get('container'), backend.Failure)
                if op == 'interpretation_choices':
                    observed={}
                    if preview_container!='raw':
                        with tempfile.TemporaryDirectory(prefix='cpmimage-preview-geometry-') as temporary:
                            observed=recorded_geometry(read_image(source),preview_container,Path(temporary),adapter().native)
                        if signature(info)!=signature(source.stat()):raise backend.Failure('source_changed','The image changed while reading recorded geometry.')
                    if all((name, catalogue.digest(text)) in descriptions for name, text in definitions.items()):
                        rows = []
                        links = catalogue_links(definitions, bundled_active)
                        for name, text in sorted(definitions.items()):
                            manufacturer, model, family = metadata.get(name, ('', '', ''))
                            digest = catalogue.digest(text)
                            rows.append(dict(id=name, manufacturer=manufacturer, model=model, family=family,
                                definition_sha256=digest, geometry=descriptions[name, digest], catalogue_status=provenance_for(name, text, links=links)))
                    else:
                        rows = validate_catalogue(definitions)
                    for row in rows:
                        row['compatibility'] = compatibility(info.st_size, preview_container, row['geometry'], observed)
                        record = definition_records.get((row['id'], row['definition_sha256']), {})
                        if record.get('display_name'): row['display_name'] = record['display_name']
                    result = dict(formats=rows + research_rows(), container=preview_container, directory_only=True,
                        scope='Current private filesystem view' if working else 'Original image; no changes are applied')
                else:
                    fmt = request.get('format')
                    definition = lookup(fmt)
                    if definition is None:
                        raise backend.Failure('unknown_format', 'Select a catalogued disk definition.')
                    if request.get('definition_sha256', catalogue.digest(definition)) != catalogue.digest(definition):
                        raise backend.Failure('definition_changed', 'The definition changed; select it again.')
                    with tempfile.TemporaryDirectory(prefix='cpmimage-directory-preview-') as temporary:
                        directory = Path(temporary)
                        geometry = describe(fmt, definition, directory)
                        (directory / 'diskdefs').write_text(definition, encoding='utf-8')
                        if not working and definition_layouts.get((fmt, catalogue.digest(definition))):
                            raise backend.Failure('mapping_profile_required', 'This definition requires an explicit physical interpretation; Apply performs its mapping checks.')
                        result = directory_preview(source, preview_container, fmt, geometry, directory, adapter(), backend.Failure)
                        result['scope'] = 'Current private filesystem view' if working else 'Original image'
                reply = dict(v=1, id=rid, ok=True, result=result)
            elif op == 'inspect':
                reading_hypotheses.clear()
                catalogue_only=request.get('catalogue_only',False)
                if type(catalogue_only) is not bool:raise backend.Failure('invalid_request','catalogue_only must be a boolean.')
                working = 'session' in request
                if working and (not session or request['session'] != session['token']):
                    raise backend.Failure('stale_session', 'Open the image again.')
                source = session['image'] if working else Path(request['image']).absolute()
                data = read_image(source)
                container = 'raw' if working else image_container(source, data, request.get('container'))
                validate_investigation_container(data, container)
                recovery_inspection_fallback=None
                mixed_inspection_fallback=None
                archive_warning=''
                if container == 'dmk' and request.get('inspection_only') is True:
                    result = dict(container=container, source_sha256=hashlib.sha256(data).hexdigest(),
                                  candidates=[], dmk_inspection=dict(read_only=True, reason='Inspecting original tracks.'))
                    respond(dict(v=1, id=rid, ok=True, result=result))
                    return
                if container == 'jv3':
                    from container_mapping import inspect_jv3
                    reason = ''
                    try:
                        if not inspect_jv3(data):
                            reason = 'No recorded JV3 sectors.'
                    except MappingError as error:
                        reason = str(error)
                        if len(data) >= 8704 and data[8703] == 0:
                            reason = 'The JV3 header marks this disk as write-protected.'
                    if reason or request.get('inspection_only') is True:
                        result = dict(container='jv3', source_sha256=hashlib.sha256(data).hexdigest(),
                                      candidates=[], jv3_inspection=dict(read_only=True, reason=reason))
                        respond(dict(v=1, id=rid, ok=True, result=result))
                        return
                if container == 'imd':
                    try:
                        inventory = decode_imd(data)
                    except ImdError as error:
                        raise backend.Failure('physical_mapping', str(error)) from error
                    unsafe=[reason for reason in inventory['reasons'] if not reason.startswith('Mixed sector sizes')]
                    # Only a selected interpretation may override the generic
                    # inspection fallback. The open path rechecks the whole image.
                    from imd_inspection import ADDRESS_MISMATCH
                    if unsafe == [ADDRESS_MISMATCH] and not request.get('inspection_only'):
                        explicit = request.get('explicit_format')
                        with tempfile.TemporaryDirectory(prefix='cpmimage-labels-') as temp:
                            try:
                                if explicit and lookup(explicit):
                                    definition = lookup(explicit)
                                    selected = explicit, definition, describe(explicit, definition, Path(temp))
                                else:
                                    selected = resolve_sidecar(source, Path(temp)) if not explicit else None
                                if selected:
                                    fmt, definition, geometry = selected
                                    profile = definition_layouts.get((fmt, catalogue.digest(definition)), {})
                                    if profile.get('recorded_heads'):
                                        inspect_imd(data, mapping=PhysicalMapping.from_profile(profile, geometry))
                                        unsafe = []
                            except MappingError:
                                pass
                            except backend.Failure as error:
                                if error.code != 'invalid_sidecar':
                                    raise
                    if (unsafe and not recorded_head_convention(data,container,None) and not recovery_tracks(data,container,None)) or request.get('inspection_only') is True:
                        imd_inspection = dict(inventory=inventory, token=str(uuid.uuid4()), source=source,
                                              sha=hashlib.sha256(data).hexdigest())
                        result = dict(container='imd', source_sha256=imd_inspection['sha'], candidates=[],
                                      imd_inspection=dict(describe_imd(inventory), token=imd_inspection['token'],
                                                          name=source.name, read_only=True))
                        respond(dict(v=1, id=rid, ok=True, result=result))
                        return
                    if inventory['reasons']:
                        imd_inspection=dict(inventory=inventory,token=str(uuid.uuid4()),source=source,sha=hashlib.sha256(data).hexdigest())
                        mixed_inspection_fallback=dict(describe_imd(inventory),token=imd_inspection['token'],name=source.name,read_only=True)
                if container == 'td0':
                    from teledisk_inspection import decode_inventory
                    with tempfile.TemporaryDirectory(prefix='cpmimage-td0-inspect-') as temp:
                        directory = Path(temp)
                        archive, records = directory / 'source.td0', directory / 'inspection'
                        archive.write_bytes(data)
                        inspection_metadata=adapter().native(directory, 'teledisk-inspect', archive, records)
                        if inspection_metadata.get('archive_terminator_missing'):
                            archive_warning='Legacy TD0 1.4 ends at a complete track boundary without its final marker. Verify the full extent against the selected format; the original archive is unchanged.'
                        try:
                            inspected = decode_inventory(records.read_bytes())
                        except ValueError as error:
                            raise backend.Failure('teledisk', str(error)) from error
                        head_zero=recorded_head_convention(data,container,directory) if inspected['requires_inspection'] else None
                        empty_tail=empty_tail_tracks(data,container,directory) if inspected['requires_inspection'] else None
                    if request.get('inspection_only') is True:
                        td0_inspection = dict(inspected, token=str(uuid.uuid4()))
                        result = dict(container='td0', source_sha256=hashlib.sha256(data).hexdigest(),
                                      candidates=[], td0_inspection=dict(
                                          token=td0_inspection['token'], name=source.name,
                                          tracks=inspected['summary'], affected=inspected['affected'],
                                          sector_count=len(inspected['records']), read_only=True))
                        respond(dict(v=1, id=rid, ok=True, result=result))
                        return
                    if inspected['requires_inspection']:
                        td0_inspection=dict(inspected,token=str(uuid.uuid4()))
                        recovery_inspection_fallback=dict(token=td0_inspection['token'],name=source.name,tracks=inspected['summary'],affected=inspected['affected'],sector_count=len(inspected['records']),read_only=True)
                raw_hypothesis = request.get('raw_layout')
                if raw_hypothesis is not None:
                    from raw_layout import checked_layout
                    if container != 'raw' or working:
                        raise backend.Failure('raw_layout','RAW layout trials require an external RAW image.')
                    try: raw_hypothesis=checked_layout(raw_hypothesis,len(data))
                    except ValueError as error: raise backend.Failure('raw_layout',str(error)) from error
                explicit = request.get('explicit_format')
                if explicit and lookup(explicit) is None:
                    raise backend.Failure('unknown_format', f'{explicit} is absent from the selected catalogue.')
                fingerprint = hashlib.sha256(data).hexdigest()
                selected = None
                warning = ''
                if not request.get('explicit_format') and not all((key, catalogue.digest(value)) in descriptions
                    for key, value in definitions.items()):
                    validate_catalogue(definitions)
                with tempfile.TemporaryDirectory(prefix='cpmimage-inspect-') as temp:
                    directory = Path(temp)
                    if not working and not request.get('explicit_format') and raw_hypothesis is None:
                        try:
                            selected = resolve_sidecar(source, directory)
                        except backend.Failure as error:
                            if error.code != 'invalid_sidecar':
                                raise
                            warning = error.message
                    inventory = teledisk_inventory(data, directory) if container == 'td0' and not recorded_head_convention(data,container,directory) and not empty_tail_tracks(data,container,directory) and not inspected['requires_inspection'] else None
                    ranked, rejected, extra_rejections = [], [], {}
                    proposed, tested, matches, proposal_note = [], 0, 0, ''
                    rejected_count = 0
                    mapping_warning = False
                    choices = () if selected or explicit else sorted(definitions.items())
                    # Interactive opening can finish once every reviewed profile has
                    # been checked. Full inspection still reports competing definitions.
                    priority = set()
                    if (choices and request.get('prefer_reviewed') is True and bundled_active and not archive_warning
                            and not working and not warning and not raw_hypothesis and container in ('raw', 'imd', 'td0')):
                        priority = reading_profiles.keys() & definitions.keys()
                        reference = verified_captures.get(fingerprint)
                        if reference and reference['format'] in definitions:
                            priority.add(reference['format'])
                        choices.sort(key=lambda item: item[0] not in priority)
                    links = catalogue_links(definitions, bundled_active)
                    recorded_tables=source_parameter_evidence(source,data,container,directory) if choices else []
                    probes = {}
                    if (choices and container == 'raw' and raw_hypothesis is None
                            and not linked_raw_capture(source, data, directory)):
                        probes = raw_directory_probes(choices, data, directory)
                    content_budget=[32,2*1024*1024]
                    confirmed = []
                    order_warning = ''
                    for fmt, definition in choices:
                        if stop.is_set():
                            raise backend.Failure('cancelled')
                        if priority and fmt not in priority and len(confirmed) == 1:
                            break
                        geometry = describe(fmt, definition, directory)
                        if geometry.get('boot_geometry'):
                            continue
                        try:
                            evaluation, listing, _ = evaluate_candidate(
                                source, data, container, fmt, definition, geometry, directory, rid,
                                inventory=inventory, detecting=True, raw_layout=raw_hypothesis,
                                directory_probe=probes.get(fmt), capture=verified_captures.get(fingerprint))
                        except CandidateFailure as error:
                            rejected_count += 1
                            stage = 'layout' if error.evaluation['layout']['status'] == 'failed' else 'directory'
                            mapping_warning |= stage == 'layout' and container in (*structured, 'td0')
                            finding = error.evaluation[stage]
                            code, detail = finding['code'], finding['message'][:240]
                            if finding.get('unresolved_side_order'):
                                order_warning = detail
                            if len(rejected) < 64:
                                rejected.append(dict(id=fmt, stage=stage, code=code, detail=detail))
                            else:
                                # Share repeated failures without duplicating the message for every definition.
                                extra_rejections.setdefault((stage, code, detail), []).append(fmt)
                            continue
                        consistency, count = ('not checked', 0)
                        if evaluation['directory']['entries']:
                            consistency, count = consistency_evidence(directory / 'candidate.raw', fmt, evaluation.get('effective_definition',definition), directory)
                        evaluation['consistency'] = dict(status=consistency, findings=count)
                        from dpb_probe import parameter_conflicts
                        order=evaluation['layout'].get('source_view',{}).get('order') or evaluation['layout'].get('side_order')
                        conflicts=parameter_conflicts(geometry,recorded_tables,order=order)
                        if conflicts:evaluation['recorded_parameter_conflicts']=conflicts
                        if not raw_hypothesis and fingerprint in verified_captures:
                            confirm_capture(source, fingerprint, container, fmt, definition, geometry,
                                            directory, evaluation, listing, conflicts, consistency=consistency)
                        quality = {'clean': 0, 'not checked': 1, 'findings': 2}.get(consistency, 3)
                        evaluation['rank'].extend((quality, count))
                        content={}
                        if consistency=='clean' and evaluation['directory']['entries'] and not evaluation['layout'].get('missing_bytes'):
                            effective=evaluation.get('effective_geometry',geometry)
                            content=candidate_content(directory/'candidate.raw',fmt,evaluation.get('effective_definition',definition),effective,listing['entries'],evaluation,directory,content_budget)
                            evaluation['content_evidence']=content
                        evaluation['rank'].extend((-content.get('matched_files',0),-content.get('matched_bytes',0)))
                        if consistency in ('clean', 'findings'):
                            evaluation['evidence'] += (' · consistency check passed' if consistency == 'clean'
                                                       else f' · {count} consistency findings')
                        if content.get('matched_files'):
                            evaluation['evidence']+=f" · {content['matched_files']} known file-content matches"
                        if conflicts and not evaluation.get('reviewed_layout'):
                            evaluation['evidence']+=' · recorded parameter conflict; directory completeness unconfirmed'
                        evaluation['rank'].append(int(bool(conflicts)))
                        if (evaluation.get('reviewed_layout') and consistency == 'clean' and
                                (not conflicts or evaluation['layout'].get('source_view', {}).get('recorded_parameter_conflicts'))):
                            confirmed.append(fmt)
                            # Put a revalidated full manifest ahead of partial signature hits.
                            evaluation['rank'][5:7] = [-evaluation['file_verification']['files'],
                                                       -evaluation['file_verification']['bytes']]
                        if container == 'imd':
                            # A read-only reinterpretation of sector units is weaker
                            # evidence than the same files with the actual sector size.
                            regrouped = evaluation['layout'].get('source_view', {}).get('kind') == 'logical_sector_units'
                            evaluation['rank'].append(int(regrouped))
                        maker, model, family = metadata.get(fmt, ('', '', ''))
                        ranked.append((*evaluation['rank'], fmt, dict(id=fmt, manufacturer=maker,
                            model=model, family=family, catalogue_status=provenance_for(fmt, definition, links=links), evidence=evaluation['evidence'],
                            definition_sha256=catalogue.digest(definition), evaluation=evaluation, raw_layout=raw_hypothesis)))
                    candidates = [row for *_, row in sorted(ranked)]
                    if len(confirmed) == 1:
                        candidates.sort(key=lambda row: row['id'] != confirmed[0])
                    near_summary={}
                    strong=any(row['evaluation']['directory']['entries'] and row['evaluation']['consistency']['status']=='clean'
                               and not row['evaluation']['layout'].get('missing_bytes')
                               and not row['evaluation']['layout'].get('source_view',{}).get('blocked_files')
                               and row['evaluation']['layout'].get('source_view',{}).get('boot_complete') is not False
                               and row['evaluation']['layout'].get('source_view',{}).get('directory_completeness_confirmed') is not False
                               and not row['evaluation'].get('recorded_parameter_conflicts') for row in candidates)
                    recorded_recovery=any(row['evaluation']['directory']['entries'] and
                        row['evaluation']['layout'].get('source_view',{}).get('recorded_parameter_evidence') for row in candidates)
                    # A confirmed read-only view can deliberately retain a boot
                    # parameter conflict. Interactive opening has its answer even
                    # in that case. Full inspection can still offer alternatives.
                    investigate = not (strong or recorded_recovery or selected or explicit or catalogue_only
                                       or (priority and len(confirmed) == 1))
                    if investigate:
                        proposed,tested,matches,proposal_note,near_summary=propose_near_matches(
                            source,data,container,directory,rid,inventory=inventory,raw_hypothesis=raw_hypothesis)
                        if container == 'td0' and not proposed:
                            reading = xer7_reading(source, data, directory, rid)
                            if reading:
                                proposed = [reading[0]]
                                tested += 1
                                matches += 1
                                proposal_note = 'Recorded side labels support a read-only XER7 trial. The traversal comes from 22DISK.'
                    if investigate and not proposed and not near_summary.get('ambiguous_side_order'):
                        legacy,old_tested,old_matches,old_note=propose_diskdefs(
                            source,data,container,directory,rid,inventory=inventory,working=working)
                        proposed=legacy;tested+=old_tested;matches+=old_matches
                        proposal_note=' '.join(note for note in (proposal_note,old_note) if note)
                if catalogue_only:proposal_note='Catalogue-only inspection; additional hypothesis search was not run.'
                from dpb_probe import parameter_conflicts
                for row in proposed:
                    if not row.get('evaluation'):continue
                    if row['evaluation']['layout'].get('source_view',{}).get('directory_completeness_confirmed') is False:
                        row['support']='partial_recovery'
                        row['evidence']+=' · unresolved directory records retained; read-only recovery'
                    layout=row['evaluation']['layout'];order=layout.get('source_view',{}).get('order') or layout.get('side_order')
                    conflicts=parameter_conflicts(row['geometry'],recorded_tables,order=order)
                    if conflicts:
                        row['evaluation']['recorded_parameter_conflicts']=conflicts
                        row['support']='conflicting_evidence'
                        row['evidence']+=' · recorded parameter conflict; directory completeness unconfirmed'
                for row in proposed:
                    if (row.get('evaluation',{}).get('file_verification',{}).get('status')=='complete'
                            and row['evaluation'].get('consistency',{}).get('status')=='clean'):
                        token=str(uuid.uuid4())
                        reading_hypotheses[token]=dict(source=source,sha256=fingerprint,container=container,row=row.copy())
                        row['reading_hypothesis']=token
                result = dict(container=container, source_sha256=fingerprint, candidates=candidates, raw_layout=raw_hypothesis,
                              rejected=rejected, rejected_count=rejected_count,
                              proposed=proposed, proposal_tested=tested, proposal_matches=matches,
                              proposal_note=proposal_note,near_match=near_summary,
                              sidecar_warning=warning,
                              detection_warning=('No verified container mapping found during detection. '
                                                 'Select a definition to check its mapping and sector diagnostics.'
                                                 if mapping_warning and not candidates and not proposed else ''))
                if not candidates and recovery_inspection_fallback and not any(
                        row.get('origin') == 'recorded_address' and 'reading_hypothesis' in row for row in proposed):
                    result['td0_inspection'] = recovery_inspection_fallback
                if archive_warning:result['detection_warning']=' '.join(part for part in (archive_warning,result['detection_warning']) if part)
                populated_clean = [row for row in candidates if row['evaluation']['directory']['entries']
                                   and row['evaluation']['consistency']['status'] == 'clean']
                if len(confirmed) == 1 and not warning and not archive_warning and not working and not raw_hypothesis:
                    result['reviewed_format'] = confirmed[0]
                    result['detection_warning'] = next(row['evidence'] for row in candidates if row['id'] == confirmed[0])
                elif container == 'raw' and catalogue.shared_raw_result(populated_clean):
                    result['detection_warning'] = (
                        "Two definitions share a RAW layout. Check the source history to choose the medium "
                        "or preset. Directory checks alone cannot verify file contents.")
                elif container == 'raw' and len(populated_clean) > 1:
                    result['detection_warning']='Format ambiguous: multiple filesystem interpretations fit these RAW bytes. The first row is not an identification. Directory and allocation checks do not verify file contents; compare extracted data before choosing.'
                if candidates and not any(row['evaluation']['directory']['entries'] for row in candidates):
                    result['detection_warning']='Format not identified. Only weak empty-directory interpretations were found; these do not prove the disk is empty.'
                if not confirmed and any(row['evaluation'].get('recorded_parameter_conflicts') for row in candidates) and not strong:
                    result['detection_warning']='Reading layouts conflict with parameters recorded in the boot area. Read-only recovery may be possible; directory completeness and format identity are unresolved.'
                if order_warning and not confirmed:
                    result['detection_warning'] = ' '.join((order_warning, result['detection_warning'])).strip()
                if mixed_inspection_fallback and not candidates and not selected and not explicit:
                    result['imd_inspection']=mixed_inspection_fallback
                if container == 'dmk' and not (candidates or proposed or selected or explicit or catalogue_only):
                    from dmk_inspection import dmk_inventory, inspection_reason
                    tracks, summary = dmk_inventory(data)
                    capture_cache.clear()
                    capture_cache[str(source), fingerprint, container] = tracks, summary
                    result['dmk_inspection'] = dict(read_only=True, reason=inspection_reason(tracks, summary))
                if selected:
                    fmt, definition, _ = selected
                    result['sidecar'] = dict(id=fmt, definition_sha256=catalogue.digest(definition))
                reply = dict(v=1, id=rid, ok=True, result=result)
                if extra_rejections:
                    result['rejection_groups'] = [
                        dict(ids=ids, stage=stage, code=code, detail=detail)
                        for (stage, code, detail), ids in extra_rejections.items()]

                def exceeds_limit():
                    return len(json.dumps(reply)) + 1 > MAX_INSPECT_REPLY_BYTES

                # A blank side can fit hundreds of definitions. The picker already
                # has their catalogue metadata. Keep actual file findings first.
                if exceeds_limit():
                    for row in candidates:
                        row.pop('catalogue_status', None)
                        if not row['evaluation']['directory']['entries']:
                            row['evaluation'] = dict(directory=row['evaluation']['directory'])
                    result['diagnostics_truncated'] = True
                if exceeds_limit():
                    result.pop('rejection_groups', None)
                if exceeds_limit():
                    for row in candidates:
                        row.pop('evaluation')
                    result['rejected'] = []
                if exceeds_limit():
                    raise backend.Failure('inspection_limit', 'Too many layouts fit this image to display all results. Try a smaller disk definition catalogue.')
            elif op == 'investigate':
                from investigation import can_compare_skip, skip_comparison_plan
                from investigation import checked_known, proposals, observations, observed_layout_hypothesis, trial_parameters, comparison_layout
                from physical_comparison import inventory as physical_inventory
                investigation=None
                known=checked_known(request.get('known',{}))
                source=Path(request['image']).absolute()
                data=read_image(source)
                container=image_container(source,data,request.get('container'))
                decode_error=None
                try:validate_investigation_container(data,container)
                except backend.Failure as error:decode_error=dict(code=error.code,message=error.message)
                rows,rejected=[],[]
                with tempfile.TemporaryDirectory(prefix='cpmwb-investigation-') as temporary:
                    directory=Path(temporary)
                    tracks=None
                    if container in ('imd','td0') and not decode_error:
                        try:tracks=physical_inventory(data,container,directory,adapter().native)
                        except backend.Failure as error:
                            if error.code=='cancelled':raise
                            decode_error=dict(code=error.code,message=error.message)
                        except ValueError as error:decode_error=dict(code='invalid_capture',message=str(error))
                    observed=observations(data,container,tracks)
                    comparison_defs = {}
                    comparison = comparison_layout(tracks) if not decode_error else None
                    density = observed.get('mixed_density')
                    skip_eligible = can_compare_skip(tracks, density)
                    numbering = observed.get('recorded_numbering')
                    if tracks:
                        density_cache.clear()
                        density_cache[container, hashlib.sha256(data).digest()] = observed.get('mixed_density')
                    if decode_error:observed['decoder_finding']=decode_error
                    # The native catalogue parser remains authoritative for all definitions.
                    parsed={row['id']:row['geometry'] for row in validate_catalogue(definitions)}
                    layout_hint=observed_layout_hypothesis(tracks)
                    if layout_hint:observed['layout_hypothesis_constraints']=layout_hint
                    trials = trial_parameters(observed, known)
                    def hypothesis_rows():
                        yield from sorted(definitions.items())
                        if not any(row['files'] and row['evaluation']['consistency']['status']=='clean' and not row['evaluation']['layout'].get('missing_bytes') for row in rows):
                            for parameters in trials:
                                yield from proposals(parameters)
                    hypotheses=hypothesis_rows()
                    td_inventory=None
                    td_error=None
                    if container=='td0':
                        try:td_inventory=teledisk_inventory(data,directory)
                        except backend.Failure as error:
                            if error.code=='cancelled':raise
                            td_error=error
                    for fmt,definition in hypotheses:
                        if stop.is_set():raise backend.Failure('cancelled')
                        numbered_trial = False
                        skip_trial = None
                        try:
                            geo=parsed.get(fmt) or describe(fmt,definition,directory)
                            if geo.get('boot_geometry'):
                                rejected.append(dict(id=fmt,stage='layout',detail='This definition depends on boot-sector geometry; a fixed-layout hypothesis cannot be established from these parameters.'))
                                continue
                            mismatch=[key for key,value in known.items() if geo.get(key)!=value]
                            if mismatch:
                                rejected.append(dict(id=fmt,stage='known_parameters',detail='Does not match supplied '+', '.join(mismatch)))
                                continue
                            if decode_error:raise backend.Failure(decode_error['code'],decode_error['message'])
                            if comparison and numbering:
                                numbered_trial = numbered_comparison_fits(source, fmt, definition, geo, comparison[2])
                            if td_error:raise td_error
                            if skip_eligible:
                                skip_trial = skip_comparison_plan(density, geo)
                                if skip_trial and has_stored_mapping(source, fmt, definition):
                                    skip_trial = None
                            mapping_note=None
                            try:
                                evaluation,listing,mapping=evaluate_candidate(source,data,container,fmt,definition,geo,directory,rid,inventory=td_inventory,detecting=True)
                            except CandidateFailure as failure:
                                if container!='imd' or side_order_incomplete(failure.evaluation['layout'].get('side_order_trials', [])):
                                    raise
                                decoded=decode_imd(data)
                                available=[]
                                for head in sorted({track['head'] for track in decoded['tracks']}):
                                    try:
                                        payload,view_mode=export_filesystem_head_view(decoded,head,geo)
                                        available.append((head,payload,view_mode))
                                    except ImdError:continue
                                if len(available)!=1:raise
                                head,payload,view_mode=available[0]
                                view=directory/'boot-view.raw';view.write_bytes(payload)
                                evaluation,listing,mapping=evaluate_candidate(view,payload,'raw',fmt,definition,geo,directory,rid,detecting=True)
                                mapping_note=dict(mode=view_mode,head=head,prefix_bytes=geo.get('offset',0),all_selected_side_payload_bytes_retained=True,
                                                  unselected_heads=sorted({track['head'] for track in decoded['tracks']} - {head}),
                                                  original_tracks_unchanged=True,reverse_mapping_verified=False)
                            quality,count=consistency_evidence(directory/'candidate.raw',fmt,evaluation.get('effective_definition',definition),directory)
                            evaluation['consistency']=dict(status=quality,findings=count)
                            rows.append(dict(id=fmt,definition=definition,geometry=geo,evaluation=evaluation,
                                             files=len(listing['entries']),status='hypothesis',
                                             mapping=strict_profile(mapping) if mapping else mapping_note,
                                             definition_sha256=catalogue.digest(definition)))
                            if skip_trial and evaluation['layout'].get('source_view', {}).get('skip_hypothesis'):
                                digest = rows[-1]['definition_sha256']
                                rows[-1].update(comparison_id=digest, skip_comparison=skip_trial)
                                comparison_defs[digest] = (fmt, definition)
                        except backend.Failure as error:
                            if error.code=='cancelled':raise
                            rejected.append(dict(id=fmt,stage='check',code=error.code,detail=error.message,
                                                 evaluation=getattr(error,'evaluation',None)))
                            if skip_trial or numbered_trial or (comparison and not numbering and isinstance(error, CandidateFailure)
                                                  and error.evaluation['layout'].get('side_order_trials')):
                                digest = catalogue.digest(definition)
                                rejected[-1]['comparison_id'] = digest
                                if numbered_trial:
                                    rejected[-1].update(recorded_numbering=numbering['pattern'], geometry=geo)
                                if skip_trial:
                                    rejected[-1].update(skip_comparison=skip_trial, geometry=geo)
                                comparison_defs[digest] = (fmt, definition)
                    if not decode_error and not td_error and not any(row['files'] and row['evaluation']['consistency']['status']=='clean' and not row['evaluation']['layout'].get('missing_bytes') for row in rows):
                        near,_,_,near_note,near_summary=propose_near_matches(source,data,container,directory,rid,inventory=td_inventory,known=known)
                        rows.extend(near)
                        if near_note:observed['near_match_investigation']=dict(summary=near_summary,note=near_note)
                    rows.sort(key=lambda row:(bool(row['evaluation']['layout'].get('missing_bytes')),row['evaluation']['consistency']['status']!='clean',not bool(row['files']),row['id']))
                    if comparison and numbering and comparison_defs:
                        rejected.sort(key=lambda row: 'comparison_id' not in row)
                        observed['numbered_comparison_count'] = len(comparison_defs)
                    if skip_eligible and any('skip_comparison' in row for row in rejected):
                        rejected.sort(key=lambda row: 'skip_comparison' not in row)
                        observed['skip_rejected_comparisons'] = sum('skip_comparison' in row for row in rejected)
                    if comparison and not numbering:
                        for row in rows:
                            if row['evaluation']['layout'].get('side_order_trials'):
                                digest = row['definition_sha256']
                                row['comparison_id'] = digest
                                comparison_defs[digest] = (row['id'], row['definition'])
                fingerprint=hashlib.sha256(data).hexdigest()
                if hashlib.sha256(read_image(source)).hexdigest()!=fingerprint:
                    raise backend.Failure('source_changed','The source changed during investigation. Analyze it again.')
                document=dict(schema='cpmwb.investigation.v1',source=dict(path=str(source),sha256=fingerprint,bytes=len(data)),
                              known_parameters=known,observations=observed,candidates=rows,rejected=rejected,
                              tools=dict(python=sys.version.split()[0],declared_backend='cpmtools 2.23 / patched LibDsk 1.5.22',helper_sha256=hashlib.sha256(args.helper.read_bytes()).hexdigest()),
                              extraction_results=[],limitations=['Candidates are hypotheses, including those with readable directories and clean consistency checks.',
                              'File length does not establish geometry. File contents have not been independently verified.',
                              'No definition, mapping, image, or sidecar has been saved or changed.',
                              'Capture findings and archive-checksum findings are separate observations.'])
                investigation=dict(token=str(uuid.uuid4()),document=document,comparison_defs=comparison_defs)
                reply=dict(v=1,id=rid,ok=True,result=dict(token=investigation['token'],source=document['source'],
                    candidate_count=len(rows),rejected_count=len(rejected),limitations=document['limitations'],
                    observations={key:value for key,value in observed.items() if key!='tracks'}))
            elif op in ('investigation_page','investigation_report','investigation_compare_orders',
                        'investigation_check_reference'):
                if not investigation or request.get('token')!=investigation['token']:
                    raise backend.Failure('stale_investigation','Analyze the source again.')
                document=investigation['document']
                if op in ('investigation_compare_orders', 'investigation_check_reference'):
                    key = request.get('comparison_id')
                    if not isinstance(key, str) or key not in investigation['comparison_defs']:
                        raise backend.Failure('invalid_request', 'Select a two-sided trial from this investigation.')
                    complement = request.get('complement_data', False)
                    if type(complement) is not bool:
                        raise backend.Failure('invalid_request', 'Choose whether to complement the sector data.')
                    numbering = document['observations'].get('recorded_numbering')
                    if complement and (not numbering or numbering['pattern'] != 'COLUMBIA'):
                        raise backend.Failure('invalid_request', 'Only COLUMBIA comparisons can request complemented bytes.')
                    # Preserve both readings of the same definition within the original report budget.
                    sections = ('side_order_comparisons', 'complemented_side_order_comparisons')
                    section = sections[1] if complement else sections[0]
                    previous = document.get(section, {}).get(key)
                    if op == 'investigation_check_reference':
                        if not previous:
                            raise backend.Failure('invalid_request', 'Compare side orders with these byte settings first.')
                        result = check_order_reference(document, previous, request)
                    else:
                        count = sum(len(document.get(name, {})) for name in sections)
                        if not previous and count >= 16:
                            raise backend.Failure('verification_limit', 'Export this report and start a new investigation to run more comparisons.')
                        with tempfile.TemporaryDirectory(prefix='cpmwb-orders-') as temporary:
                            result = compare_orders(document, *investigation['comparison_defs'][key], Path(temporary),
                                                    complement_data=complement)
                        if previous and previous.get('reference_checks'):
                            if previous['trials'] != result['trials']:
                                raise backend.Failure('stale_investigation', 'Trial results changed. Export the earlier checks and analyze again.')
                            result['reference_checks'] = previous['reference_checks']
                            result['reference_summary'] = previous['reference_summary']
                        document.setdefault(section, {})[key] = result
                elif op=='investigation_page':
                    view=request.get('view','candidates');start=request.get('start',0);limit=request.get('limit',16)
                    if view not in ('candidates','rejected','tracks') or type(start) is not int or start<0 or type(limit) is not int or not 1<=limit<=16:
                        raise backend.Failure('invalid_request','Choose a valid evidence page.')
                    values=document['observations'].get('tracks',[]) if view=='tracks' else document[view]
                    page=[];budget=0
                    for item in values[start:start+limit]:
                        if view=='tracks':
                            item=item.copy()
                            for key in ('sector_ids','capture_findings','archive_checksum_findings'):
                                item[key+'_count']=len(item.get(key,[]))
                                item[key]=item.get(key,[])[:8]
                        size=len(json.dumps(item).encode('utf-8'))
                        if budget+size>180000:
                            if not page:raise backend.Failure('output_limit','One evidence row exceeds the page limit. Export the full report.')
                            break
                        page.append(item);budget+=size
                    result=dict(rows=page,start=start,total=len(values))
                else:
                    source=Path(document['source']['path']);destination=Path(request['destination']).absolute()
                    if destination.resolve()==source.resolve() or (destination.exists() and os.path.samefile(destination,source)):
                        raise backend.Failure('invalid_destination','A report cannot replace its source image.')
                    if session and any(destination.resolve()==Path(session[key]).resolve() for key in ('source','image','archive_source') if session.get(key)):
                        raise backend.Failure('invalid_destination','A report cannot replace the active image.')
                    if hashlib.sha256(read_image(source)).hexdigest()!=document['source']['sha256']:
                        raise backend.Failure('source_changed','The source changed. Analyze again before exporting evidence.')
                    chosen=request.get('selected')
                    if chosen is not None and chosen not in {row['id'] for row in document['candidates']}:
                        raise backend.Failure('invalid_request','Select a hypothesis from this investigation.')
                    exported=dict(document,selected_hypothesis=chosen)
                    # Publish and hash identical bytes, including line endings on Windows.
                    content=(json.dumps(exported,indent=2,ensure_ascii=False)+'\n').encode('utf-8')
                    with tempfile.TemporaryDirectory(prefix='cpmwb-report-') as temporary:
                        staged=Path(temporary)/'report';staged.write_bytes(content)
                        if stop.is_set():raise backend.Failure('cancelled')
                        adapter().publish(staged,destination)
                    result=dict(destination=str(destination),sha256=hashlib.sha256(content).hexdigest())
                reply=dict(v=1,id=rid,ok=True,result=result)
            elif op == 'source_bytes':
                source=Path(request['image']).absolute();payload=read_image(source)
                fingerprint=hashlib.sha256(payload).hexdigest()
                if fingerprint!=request.get('source_sha256'):
                    raise backend.Failure('source_changed','The original image changed. Reopen it before inspecting.')
                offset=request.get('offset',0)
                if type(offset) is not int or not 0<=offset<len(payload):
                    raise backend.Failure('invalid_request','Choose an offset within the source image.')
                result=dict(offset=offset,size=len(payload),bytes=payload[offset:offset+4096].hex(),read_only=True,source_sha256=fingerprint)
                reply=dict(v=1,id=rid,ok=True,result=result)
            elif op == 'capture_inspector':
                from physical_comparison import inspection_inventory, inspector_view
                source = Path(request['image']).absolute()
                payload = read_image(source)
                fingerprint = hashlib.sha256(payload).hexdigest()
                if fingerprint != request.get('source_sha256'):
                    raise backend.Failure('source_changed', 'The original capture changed. Reopen it before inspecting.')
                container = image_container(source, payload)
                if container not in ('imd', 'td0', 'jv3', 'dmk'):
                    raise backend.Failure('unsupported_container', 'Choose an IMD, TD0, JV3 or DMK recording for capture inspection.')
                key = (str(source), fingerprint, container)
                if key not in capture_cache:
                    with tempfile.TemporaryDirectory(prefix='cpmimage-capture-inspector-') as temp:
                        observed = inspection_inventory(payload, container, Path(temp), adapter().native)
                    capture_cache.clear()
                    capture_cache[key] = observed
                try:
                    tracks, summary = capture_cache[key]
                    result = inspector_view(tracks, dict(path=str(source), name=source.name,
                                            container=container, sha256=fingerprint), request, [], summary=summary)
                except ValueError as error:
                    raise backend.Failure('invalid_request', str(error)) from error
                reply = dict(v=1,id=rid,ok=True,result=result)
            elif op == 'physical_compare':
                from physical_comparison import comparison_inventory, compare, report
                physical_comparison = None
                sources, inventories = [], []
                paths = [Path(request[key]).absolute() for key in ('left', 'right')]
                for index, source in enumerate(paths):
                    if stop.is_set():
                        raise backend.Failure('cancelled')
                    data = read_image(source)
                    with tempfile.TemporaryDirectory(prefix='cpmwb-physical-') as temp:
                        container, tracks, summary = comparison_inventory(data, source, Path(temp), adapter().native)
                    inventories.append(tracks)
                    sources.append(dict(path=str(source), sha256=hashlib.sha256(data).hexdigest(),
                                        container=container, bytes=len(data)))
                    if summary:
                        sources[-1]['summary'] = summary
                rows = compare(*inventories)
                for source, expected in zip(paths, sources):
                    if hashlib.sha256(read_image(source)).hexdigest() != expected['sha256']:
                        raise backend.Failure('source_changed', 'A source changed during comparison. Compare again.')
                document = report(sources, rows)
                document['tools']=dict(python=sys.version.split()[0],declared_backend='cpmtools 2.23 / patched LibDsk 1.5.22',helper_sha256=hashlib.sha256(args.helper.read_bytes()).hexdigest())
                token = str(uuid.uuid4())
                physical_comparison = dict(token=token, rows=rows, document=document, inventories=inventories)
                result = {key:value for key,value in document.items() if key != 'results'}
                result.update(token=token, total=len(rows))
                reply = dict(v=1,id=rid,ok=True,result=result)
            elif op in ('physical_compare_page', 'physical_compare_sector', 'physical_compare_report', 'physical_compare_inspector'):
                from physical_comparison import public_row
                if not physical_comparison or request.get('token') != physical_comparison['token']:
                    raise backend.Failure('stale_comparison', 'Run the physical comparison again.')
                comparison = physical_comparison
                if op == 'physical_compare_inspector':
                    from physical_comparison import inspector_view
                    side=request.get('side')
                    if type(side) is not int or side not in (0,1):
                        raise backend.Failure('invalid_request','Choose Capture A or Capture B.')
                    source=comparison['document']['sources'][side]
                    if hashlib.sha256(read_image(Path(source['path']))).hexdigest()!=source['sha256']:
                        raise backend.Failure('source_changed','The original capture changed. Run comparison again before inspecting it.')
                    try:result=inspector_view(comparison['inventories'][side],source,request,comparison['rows'],
                                              summary=source.get('summary'))
                    except ValueError as error:raise backend.Failure('invalid_request',str(error)) from error
                elif op == 'physical_compare_page':
                    start, limit = request.get('start',0), request.get('limit',32)
                    if type(start) is not int or start < 0 or type(limit) is not int or not 1 <= limit <= 64:
                        raise backend.Failure('invalid_request', 'Choose a valid comparison page.')
                    only=request.get('differences_only',False)
                    if type(only) is not bool:raise backend.Failure('invalid_request','Choose a valid evidence filter.')
                    indexed=[(index,row) for index,row in enumerate(comparison['rows']) if not only or row['status']!='equal' or row['findings']]
                    page = [];budget=0
                    for index,row in indexed[start:start+limit]:
                        item = public_row(row,compact=True).copy()
                        item['index']=index
                        if item['kind']=='sector':
                            item['observation_counts'] = list(map(len,item['observations']))
                            item['observations'] = [group[:8] for group in item['observations']]
                        size=len(json.dumps(item).encode('utf-8'))
                        if budget+size>180000:
                            if not page:raise backend.Failure('output_limit','One evidence row exceeds the page limit. Export the full report.')
                            break
                        page.append(item);budget+=size
                    result = dict(start=start,total=len(indexed),rows=page)
                elif op == 'physical_compare_sector':
                    side, index, observation = request.get('side'),request.get('row'),request.get('observation',0)
                    if (type(side) is not int or side not in (0,1) or type(index) is not int
                            or not 0 <= index < len(comparison['rows']) or type(observation) is not int or observation < 0):
                        raise backend.Failure('invalid_request', 'Select a recorded sector observation.')
                    source = comparison['document']['sources'][side]
                    if hashlib.sha256(read_image(Path(source['path']))).hexdigest() != source['sha256']:
                        raise backend.Failure('source_changed', 'The original capture changed. Compare again before viewing bytes.')
                    row = comparison['rows'][index]
                    matches = [sector for track in comparison['inventories'][side]
                               if track['address']==row['address'] for sector in track['sectors'] if row['kind']=='track' or sector['id']==row['id']]
                    if observation >= len(matches):
                        raise backend.Failure('not_found', 'No such observation in this capture.')
                    sector = matches[observation]
                    import base64
                    result = dict(available=sector['available'],data=base64.b64encode(sector['payload']).decode('ascii'),
                                  partial=bool(sector['payload']) and not sector['available'],
                                  findings=sector['findings'],size=sector['size'],observation=observation,id=sector['id'],address=row['address'])
                else:
                    destination=Path(request['destination']).absolute()
                    for source in comparison['document']['sources']:
                        path=Path(source['path'])
                        if destination.resolve()==path.resolve() or (destination.exists() and os.path.samefile(destination,path)):
                            raise backend.Failure('invalid_destination', 'A report cannot replace a compared capture.')
                        if hashlib.sha256(read_image(path)).hexdigest()!=source['sha256']:
                            raise backend.Failure('source_changed', 'A source changed. Compare again before exporting evidence.')
                    if session and any(destination.resolve()==Path(session[key]).resolve() for key in ('source','image','archive_source') if session.get(key)):
                        raise backend.Failure('invalid_destination', 'A report cannot replace the open image.')
                    document=comparison['document']
                    heading='BetterW/B — Physical comparison\n' if request.get('format','json')=='txt' else ''
                    content=(heading+json.dumps(document,indent=2,ensure_ascii=False)+'\n').encode('utf-8')
                    with tempfile.TemporaryDirectory(prefix='cpmwb-report-') as temp:
                        staged=Path(temp)/'report';staged.write_bytes(content)
                        if stop.is_set(): raise backend.Failure('cancelled')
                        adapter().publish(staged,destination)
                    result=dict(destination=str(destination),sha256=hashlib.sha256(content).hexdigest())
                reply=dict(v=1,id=rid,ok=True,result=result)
            elif op == 'comparison_manifest':
                # Each tab produces its own paged manifest. Join files on the full
                # CP/M name (including user area) and directory rows on slot.
                context = working_revision(request)
                start, limit = request.get('start', 0), request.get('limit', 64)
                if (type(start) is not int or not 0 <= start <= 0x7fffffff
                        or type(limit) is not int or not 1 <= limit <= 128
                        or (start and 'revision' not in request)):
                    raise backend.Failure('invalid_request', 'Choose a valid comparison page and revision.')
                listing = comparison_files(context, rid)
                files = list(listing['files'].values())
                end = start + limit
                result = dict(context, rows=files[start:end], total=len(files), start=start,
                              next_start=end if end < len(files) else None,
                              free_bytes=listing['free_bytes'], total_bytes=listing['total_bytes'],
                              geometry=session['geometry'])
                reply = dict(v=1, id=rid, ok=True, result=result)
            elif op == 'comparison_fingerprints':
                # Only complete, unconverted logical file streams get fingerprints.
                context = working_revision(request)
                names = request.get('names')
                if ('revision' not in request or not isinstance(names, list) or not 1 <= len(names) <= 16
                        or not all(isinstance(name, str) for name in names)):
                    raise backend.Failure('invalid_request', 'Send a revision and 1 to 16 filenames.')
                names = [backend.filename(name, True) for name in names]
                files = comparison_files(context, rid)['files']
                if len(set(names)) != len(names) or any(name not in files for name in names):
                    raise backend.Failure('invalid_request', 'Choose distinct files from the comparison manifest.')
                rows = []
                with tempfile.TemporaryDirectory(prefix='cpmimage-compare-') as temp:
                    directory = Path(temp)
                    (directory / 'diskdefs').write_text(session['definitions'], encoding='utf-8')
                    output = directory / 'file.bin'
                    helper = adapter()
                    for name in names:
                        if stop.is_set():
                            raise backend.Failure('cancelled')
                        try:
                            helper.native(directory, 'export', session['image'], session['format'],
                                          'raw', name, output)
                            if not output.is_file() or output.stat().st_size != files[name]['size']:
                                raise backend.Failure('incomplete_read', 'The extracted size differs from the listing.')
                            fingerprint = file_hash(output)
                            if fingerprint is None:
                                raise backend.Failure('incomplete_read', 'The extracted file is unavailable.')
                            rows.append(dict(name=name, sha256=fingerprint))
                        except backend.Failure as error:
                            if error.code == 'cancelled':
                                raise
                            rows.append(dict(name=name, error=error.code))
                        finally:
                            output.unlink(missing_ok=True)
                if stop.is_set():
                    raise backend.Failure('cancelled')
                reply = dict(v=1, id=rid, ok=True, result=dict(context, rows=rows))
            elif op == 'comparison_recover':
                context = working_revision(request)
                if 'revision' not in request:
                    raise backend.Failure('invalid_request', 'Run the comparison before recovering a file.')
                name = backend.filename(request['name'], True)
                entry = comparison_files(context, rid)['files'].get(name)
                if entry is None:
                    raise backend.Failure('not_found', 'Choose a file from this comparison.')
                destination = Path(request['destination'])
                preview = request.get('preview') is True
                with tempfile.TemporaryDirectory(prefix='cpmimage-recovery-') as temp:
                    folder = Path(temp)
                    staged = folder / 'file.bin'
                    (folder / 'diskdefs').write_text(session['definitions'], encoding='utf-8')
                    helper = adapter()
                    helper.export(session['image'], session['format'], 'raw', folder, name, staged, entry)
                    if request.get('expected_sha256') and file_hash(staged)!=request['expected_sha256']:
                        raise backend.Failure('stale_revision','The selected copy differs from the reviewed content. Compare again.')
                    if stop.is_set():
                        raise backend.Failure('cancelled')
                    if preview:
                        with staged.open('rb') as payload, destination.open('xb') as output:
                            output.write(payload.read(1024 * 1024))
                    else:
                        require_separate_archive(session, destination)
                        if session['source'] and destination.resolve() == Path(session['source']).resolve():
                            raise backend.Failure('invalid_destination', 'Choose a destination separate from the source image.')
                        helper.publish(staged, destination)
                reply = dict(v=1, id=rid, ok=True,
                             result=dict(truncated=preview and entry['size'] > 1024 * 1024))
            elif op == 'comparison_classify':
                reply = dict(v=1, id=rid, ok=True, result=classify_comparison(request, backend))
            elif op == 'filesystem_check':
                reply = dict(v=1, id=rid, ok=True, result=check_filesystem(request))
            elif op == 'filesystem_structure':
                context = working_revision(request)
                view = request.get('view')
                start, limit = request.get('start', 0), request.get('limit', 128)
                block = request.get('block') if view == 'references' else 0
                if (view not in ('directory', 'extents', 'blocks', 'references')
                        or type(start) is not int or not 0 <= start <= 0x7fffffff
                        or type(limit) is not int or not 1 <= limit <= 128
                        or type(block) is not int or not 0 <= block <= 0x7fffffff):
                    raise backend.Failure('invalid_request', 'Choose a filesystem view and a valid page or block.')
                working = session['image']
                with tempfile.TemporaryDirectory(prefix='cpmimage-structure-') as temp:
                    directory = Path(temp)
                    (directory / 'diskdefs').write_text(session['definitions'], encoding='utf-8')
                    result = adapter().native(directory, 'filesystem-structure', working,
                                              session['format'], 'raw', view, start, limit, block)
                if stop.is_set():
                    raise backend.Failure('cancelled')
                result.pop('v')
                result.pop('ok')
                total = result['total']
                result.update(context, view=view, start=start,
                              next_start=start + limit if start + limit < total else None)
                if view == 'references':
                    result['block'] = block
                if view == 'blocks':
                    result['physical_links'] = bool(session.get('source_mapping'))
                    if session.get('mixed_view'):
                        # A missing original must not prevent browsing the private filesystem.
                        try:
                            _, tracks, _ = source_inventory()
                            layout = mixed_links(tracks, context['revision'])
                            result['physical_links'] = bool(layout and layout.block_count == result['block_count']
                                                            and layout.block_size == result['block_size'])
                        except backend.Failure as error:
                            if error.code == 'cancelled':
                                raise
                            result['physical_links'] = False
                        except (OSError, ValueError):
                            result['physical_links'] = False
                reply = dict(v=1, id=rid, ok=True, result=result)
            elif op == 'inspect_bytes':
                if not session or request.get('session') != session['token']:
                    raise backend.Failure('stale_session', 'Open an image first.')
                geo = session['geometry']
                sector_size = geo['sector_size']
                start = geo.get('offset', 0)
                size = geo.get('boot_sectors', 0) * sector_size
                relative = request.get('offset', 0)
                if not size and start and 'sector' not in request:
                    start,size=0,start # Declared bytes before an offset-only filesystem.
                if 'sector' in request:
                    address = request['sector']
                    mapping = session.get('source_mapping', [])
                    source_metadata = session.get('source_metadata')
                    if (not isinstance(address, list) or len(address) != 3
                            or any(type(value) is not int for value in address)):
                        raise backend.Failure('invalid_request', 'Select a sector.')
                    if session.get('mixed_view'):
                        revision = working_revision(request)['revision']
                        _, tracks, _ = source_inventory()
                        layout = mixed_links(tracks, revision)
                        index, scan = request.get('track_index'), request.get('sector_index')
                        if (not layout or not layout.block_count or request.get('raw_slots')
                                or type(index) is not int or not 0 <= index < len(tracks)
                                or type(scan) is not int or not 0 <= scan < len(tracks[index]['sectors'])
                                or tracks[index]['sectors'][scan]['id'] != address):
                            raise backend.Failure('physical_mapping', 'No verified working-image mapping for this observation.')
                        location = layout.describe(index, address[2])
                        start, size = location['payload_offset'], location['size']
                    elif request.get('raw_slots') is True:
                        track, head, slot = address
                        if ((source_metadata and source_metadata[0]['container'] != 'raw')
                                or head != 0 or not 0 <= track < geo['tracks']
                                or not 0 <= slot < geo['sectors_per_track']):
                            raise backend.Failure('physical_mapping', 'This RAW sector slot is unavailable.')
                    else:
                        cylinder, head, sector = address
                        matches = [(track, ids.index(sector)) for track, (c, h, ids) in enumerate(mapping)
                                   if (c, h) == (cylinder, head) and ids.count(sector) == 1]
                        if len(matches) != 1:
                            raise backend.Failure('physical_mapping', 'No verified working-image mapping for this sector.')
                        track, slot = matches[0]
                    if not session.get('mixed_view'):
                        before = (track * geo['sectors_per_track'] if request.get('raw_slots') is True
                                  else sum(len(ids) for _,_,ids in mapping[:track]))
                        start += (before + slot) * sector_size
                        size = sector_size
                if not size or start + size > session['image'].stat().st_size:
                    raise backend.Failure('unsupported_backend', 'The requested bytes are unavailable.')
                if type(relative) is not int or not 0 <= relative < size or relative % 4096:
                    raise backend.Failure('invalid_request', 'Invalid hex view page.')
                length = min(4096, size - relative)
                with session['image'].open('rb') as stream:
                    stream.seek(start + relative)
                    data = stream.read(length)
                if len(data) != length:
                    raise backend.Failure('unsupported_backend', 'The requested bytes could not be read.')
                reply = dict(v=1, id=rid, ok=True, result=dict(
                    bytes=data.hex(), size=size, offset=relative, image_offset=start + relative))
            elif op == 'source_metadata':
                # Omit track for the summary, or pass [cylinder, head] for ordered sectors.
                if not session or request.get('session') != session['token']:
                    raise backend.Failure('stale_session', 'Open an image first.')
                source_snapshot = session.get('source_metadata')
                result = dict(source=None, tracks=[])
                if session.get('mapping') and session['mapping'].complement_data:result['payload_interpretation']='The filesystem complements recorded payload bytes. Original-source bytes shown here remain unchanged.'
                mixed = session.get('mixed_view')
                if 'block' in request and not mixed:
                    working_revision(request)
                    block = request['block']
                    mapping = session.get('source_mapping')
                    if not mapping or source_snapshot is None:
                        raise backend.Failure('physical_mapping', 'No verified mapping to the original source is available.')
                    if type(block) is not int or not 0 <= block <= 0x7fffffff:
                        raise backend.Failure('invalid_request', 'Select an allocation block.')
                    with tempfile.TemporaryDirectory(prefix='cpmimage-sector-links-') as temp:
                        directory = Path(temp)
                        (directory / 'diskdefs').write_text(session['definitions'], encoding='utf-8')
                        slots = adapter().native(directory, 'filesystem-structure', session['image'],
                                                 session['format'], 'raw', 'sector_slots', 0, 1, block)['slots']
                    links = []
                    for track, slot in slots:
                        logical_slot = track * session['geometry']['sectors_per_track'] + slot
                        recorded = [(c,h,sid) for c,h,ids in mapping for sid in ids]
                        if not 0 <= logical_slot < len(recorded):
                            raise backend.Failure('physical_mapping', 'The block falls outside the verified source mapping.')
                        cylinder, head, sid = recorded[logical_slot]
                        links.append(dict(cylinder=cylinder, head=head, id=sid))
                    result.update(block=block, block_sectors=links)

                if source_snapshot and source_snapshot[0]['container'] in ('imd', 'td0', 'jv3', 'dmk'):
                    from physical_comparison import inspector_view, mixed_mapping_notice
                    provenance = source_snapshot[0]
                    original, tracks, summary = source_inventory()
                    fields = dict(request)
                    if 'track' in fields and 'track_index' not in fields:
                        matching = [i for i,t in enumerate(tracks) if t['address'] == fields['track']]
                        if len(matching) != 1:
                            raise backend.Failure('unknown_track', 'Choose a unique recorded track.')
                        fields['track_index'] = matching[0]
                    observed = inspector_view(tracks, dict(provenance,path=str(original)), fields, [], summary=summary)
                    observed['source'] = provenance
                    if 'mixed_density' in observed and session.get('skip_hypothesis'):
                        observed['skip_hypothesis'] = session['skip_hypothesis']
                    if mixed:
                        revision = working_revision(request)['revision']
                        layout = mixed_links(tracks, revision)
                        if 'block' in request:
                            number = request['block']
                            if type(number) is not int or number < 0 or 'track_index' in fields:
                                raise backend.Failure('invalid_request', 'Select an allocation block.')
                            if not layout or not layout.block_count:
                                raise backend.Failure('physical_mapping', 'No unique mapping to the original sectors.')
                            links = layout.block(number)
                            if not links:
                                raise backend.Failure('unknown_block', 'Allocation block is outside the filesystem.')
                            observed.update(block=number, block_sectors=links)
                        if 'tracks' in observed:
                            if layout:
                                observed['directory_location'] = layout.directory()
                            if layout and layout.block_count:
                                observed.update(mixed_blocks=layout.block_count, revision=revision)
                            else:
                                observed['mapping_notice'] = mixed_mapping_notice(mixed, tracks)
                        elif layout and layout.block_count and 'sector_index' in fields:
                            observed['filesystem'] = layout.describe(fields['track_index'], observed['id'][2])
                            observed['revision'] = revision
                    result.update(observed)
                elif 'sector_index' in request and request.get('include_raw') is True and (source_snapshot is None or source_snapshot[0]['container'] == 'raw'):
                    import base64
                    geo = session['geometry']
                    address, slot = request.get('track'), request['sector_index']
                    if (not isinstance(address, list) or len(address) != 2 or any(type(i) is not int for i in address)
                            or address[1] != 0 or not 0 <= address[0] < geo['tracks']
                            or type(slot) is not int or not 0 <= slot < geo['sectors_per_track']):
                        raise backend.Failure('invalid_request', 'Select a RAW sector slot.')
                    source = Path(session['source']) if source_snapshot else session['image']
                    data = read_image(source)
                    if source_snapshot and hashlib.sha256(data).hexdigest() != source_snapshot[0]['sha256']:
                        raise backend.Failure('source_changed', 'The original source changed. Reopen it before inspecting.')
                    start = geo.get('offset', 0) + (address[0] * geo['sectors_per_track'] + slot) * geo['sector_size']
                    payload = data[start:start + geo['sector_size']]
                    if len(payload) != geo['sector_size']:
                        raise backend.Failure('physical_mapping', 'The selected RAW slot is incomplete.')
                    result.update(data=base64.b64encode(payload).decode('ascii'), available=True,
                                  byte_origin='Original RAW source' if source_snapshot else 'Working RAW image', read_only=True)
                elif 'sector_index' in request and source_snapshot:
                    import base64
                    provenance, observations = source_snapshot
                    original = Path(session.get('archive_source') or session['source'])
                    data = read_image(original)
                    if hashlib.sha256(data).hexdigest() != provenance['sha256']:
                        raise backend.Failure('source_changed', 'The original source changed. Reopen it before inspecting.')
                    address, index = request.get('track'), request['sector_index']
                    if not isinstance(address, list) or len(address) != 2 or any(type(i) is not int for i in address) or type(index) is not int:
                        raise backend.Failure('invalid_request', 'Choose a recorded sector.')
                    records = observations.get(tuple(address), [])
                    if not 0 <= index < len(records):
                        raise backend.Failure('invalid_request', 'Choose a recorded sector.')
                    sector_id = records[index][0]
                    matches = [(t, ids.index(sector_id)) for t, (c,h,ids) in enumerate(session.get('source_mapping', []))
                               if [c,h] == address and ids.count(sector_id) == 1]
                    if len(matches) != 1:
                        raise backend.Failure('physical_mapping', 'No unambiguous original-source byte mapping is available.')
                    track, slot = matches[0]
                    with tempfile.TemporaryDirectory(prefix='cpmimage-original-sector-') as temp:
                        raw, _, _ = stage_image(original, data, provenance['container'], session['geometry'], Path(temp), interpretation=(session['format'],session['definitions']))
                        with raw.open('rb') as stream:
                            stream.seek(session['geometry'].get('offset', 0) + (sum(len(ids) for _,_,ids in session['source_mapping'][:track]) + slot) * session['geometry']['sector_size'])
                            payload = stream.read(session['geometry']['sector_size'])
                    if len(payload) != records[index][1]:
                        raise backend.Failure('physical_mapping', 'The original source sector is incomplete.')
                    result.update(data=base64.b64encode(payload).decode('ascii'), available=True, byte_origin='Original source', read_only=True)
                elif request.get('include_raw') is True and (source_snapshot is None or source_snapshot[0]['container'] == 'raw'):
                    geo = session['geometry']
                    result['raw_slots'] = True
                    result['source'] = source_snapshot[0] if source_snapshot else None
                    if 'track' in request:
                        address = request['track']
                        if (not isinstance(address, list) or len(address) != 2
                                or any(type(value) is not int for value in address)
                                or address[1] != 0 or not 0 <= address[0] < geo['tracks']):
                            raise backend.Failure('unknown_track', 'No working RAW track at that index.')
                        result.update(track=address, sectors=[
                            dict(id=slot, size=geo['sector_size'])
                            for slot in range(geo['sectors_per_track'])])
                    else:
                        result['tracks'] = [dict(cylinder=track, head=0, sector_count=geo['sectors_per_track'])
                                            for track in range(geo['tracks'])]
                elif source_snapshot is not None:
                    provenance, tracks = source_snapshot
                    result['source'] = provenance
                    if tracks.imd_summary is not None and 'track' not in request:
                        result['imd_summary'] = tracks.imd_summary
                    if 'track' in request:
                        address = request['track']
                        if (not isinstance(address, list) or len(address) != 2
                                or any(type(value) is not int for value in address)):
                            raise backend.Failure('invalid_request', 'Specify a cylinder and head.')
                        key = tuple(address)
                        if key not in tracks:
                            raise backend.Failure('unknown_track', 'No source observations for that track.')
                        result.pop('tracks')
                        result.update(track=address, sectors=[
                            dict(id=sector, size=size, density=tracks.densities.get((*key, sector)),
                                 status=tracks.statuses.get((*key, sector)))
                            for sector, size in tracks[key]], mode=tracks.modes.get(key))
                    else:
                        result['tracks'] = [dict(cylinder=c, head=h, sector_count=len(sectors))
                                            for (c, h), sectors in sorted(tracks.items())]
                reply = dict(v=1, id=rid, ok=True, result=result)
            elif op == 'change_format':
                if not session or request.get('session') != session['token']:
                    raise backend.Failure('stale_session', 'Open the image again.')
                fmt = request.get('format')
                definition = lookup(fmt)
                if definition is None:
                    raise backend.Failure('unknown_format', 'Select a catalogued disk definition.')
                if request.get('definition_sha256', catalogue.digest(definition)) != catalogue.digest(definition):
                    raise backend.Failure('definition_changed', 'The definition changed; select it again.')
                # Reinterpret the private working bytes, including unsaved edits.
                # No source, owner, snapshot, baseline or current definition is
                # replaced until every proposed interpretation check succeeds.
                with tempfile.TemporaryDirectory(prefix='cpmimage-format-check-') as temporary:
                    directory = Path(temporary)
                    geometry = describe(fmt, definition, directory)
                    data = read_image(session['image'])
                    if geometry.get('boot_geometry'):
                        raise backend.Failure('incompatible_format', 'This format needs a separate boot-geometry investigation.')
                    if raw_extent(data, geometry, backend) > len(data):
                        raise backend.Failure('incompatible_format', 'This format requires bytes outside the working image.')
                    if (session.get('source_mapping') or session.get('read_only')) and any(
                            geometry.get(key,0) != session['geometry'].get(key,0)
                            for key in ('tracks','sector_size','sectors_per_track','offset')):
                        raise backend.Failure('incompatible_format', 'This format needs a different physical interpretation; review it against the original capture separately.')
                    declared = definition_layouts.get((fmt,catalogue.digest(definition)))
                    if session.get('mapping') and session['mapping'].complement_data and not (declared and declared.get('complement_data')):
                        raise backend.Failure('incompatible_format','This source requires its complemented-data interpretation; review a different interpretation against the original capture.')
                    if session.get('recorded_heads') and definition != session['definitions']:
                        raise backend.Failure('incompatible_format', 'Reopen the original image to change recorded head interpretations.')
                    if declared is not None and PhysicalMapping.from_profile(declared,geometry) != session.get('mapping'):
                        raise backend.Failure('incompatible_format', 'This definition requires a different physical mapping; review it against the original capture separately.')
                    if session.get('mapping') is not None:
                        try: session['mapping'].verify(geometry)
                        except MappingError as error:
                            raise backend.Failure('incompatible_format', 'The format conflicts with the verified physical mapping.') from error
                    old = adapter().request(dict(v=1,id=rid,op='list',image=str(session['image']),
                        format=session['format'],container='raw'),defs_override=session['definitions'])
                    checked = adapter().request(dict(v=1,id=rid,op='list',image=str(session['image']),
                        format=fmt,container='raw'),defs_override=definition)
                    if not checked['ok']:
                        raise backend.Failure('incompatible_format', checked.get('message','The directory cannot be read with this format.'))
                    if old['ok'] and old['result']['entries'] and not checked['result']['entries']:
                        raise backend.Failure('incompatible_format', 'This interpretation hides the populated directory; an empty directory is insufficient evidence.')
                    quality, count = consistency_evidence(session['image'],fmt,definition,directory)
                    if quality != 'clean':
                        raise backend.Failure('incompatible_format', 'The proposed interpretation did not pass filesystem consistency checks.')
                    if stop.is_set(): raise backend.Failure('cancelled')
                    session.update(format=fmt,definitions=definition,geometry=geometry)
                    checked['result'].update(session=session['token'],format=fmt,dirty=session['dirty'],
                        source_sha256=session['sha'] or hashlib.sha256(data).hexdigest(),definition_sha256=catalogue.digest(definition),
                        geometry=geometry,imd_comment=session['comment'].decode('utf-8',errors='replace'),
                        imd_timestamp=imd_header_timestamp(session['template'])
                            if session['original_container']=='imd' and session.get('template') else '')
                    reply = checked
            elif op == 'open':
                continuation = request.get('continue_session')
                previous = None
                if continuation is not None:
                    if not session or continuation != session['token']:
                        raise backend.Failure('stale_session', 'Open the image again.')
                    previous = session
                    if (previous['source'] is None
                            or previous['source'].resolve() != Path(request['image']).resolve()):
                        raise backend.Failure('source_changed', 'The image differs from the active session.')
                source = Path(request['image']).absolute()
                source_identity = identity(source.stat())
                data = read_image(source)
                fingerprint = hashlib.sha256(data).hexdigest()
                if ((previous and (previous['sha'] != fingerprint or previous['identity'] != source_identity))
                        or request.get('source_sha256', fingerprint) != fingerprint):
                    raise backend.Failure('source_changed', 'The image changed after format selection. Open it again.')
                fmt, container = request['format'], request['container']
                if source.suffix.lower() == '.td0':
                    container = 'td0'
                importing_td0 = container == 'td0'
                if not isinstance(fmt, str) or not fmt or len(fmt) > 200 or '\0' in fmt:
                    raise backend.Failure('unknown_format', 'Invalid disk-definition identifier.')
                reading_selection=None
                if 'reading_hypothesis' in request:
                    token=request['reading_hypothesis']
                    reading_selection=reading_hypotheses.get(token) if isinstance(token,str) else None
                    if (not reading_selection or reading_selection['source']!=source
                            or reading_selection['sha256']!=fingerprint or reading_selection['container']!=container
                            or reading_selection['row']['id']!=fmt):
                        raise backend.Failure('stale_hypothesis','Analyze this image again before opening the reading layout.')
                if session and session['owner']:
                    session['owner'].close()
                session = None
                if snapshot:
                    snapshot.cleanup()
                    snapshot = None
                snapshot = tempfile.TemporaryDirectory(prefix='cpmimage-open-')
                directory = Path(snapshot.name)
                sidecar_selection = resolve_sidecar(source, directory) if request.get('sidecar') else None
                if reading_selection:
                    definition=reading_selection['row']['definition']
                    geometry=describe(fmt,definition,directory)
                elif sidecar_selection:
                    selected, definition, geometry = sidecar_selection
                    if selected != fmt:
                        raise backend.Failure('invalid_sidecar', 'The matching FDF identifier changed.')
                else:
                    definition = lookup(fmt)
                    if definition is None:
                        raise backend.Failure('unknown_format', f'{fmt} is absent from the selected catalogue.')
                    geometry = describe(fmt, definition, directory)
                if request.get('definition_sha256', catalogue.digest(definition)) != catalogue.digest(definition):
                    raise backend.Failure('definition_changed', 'The disk definition changed. Select it again.')
                raw_hypothesis = request.get('raw_layout')
                if raw_hypothesis is not None and container != 'raw':
                    raise backend.Failure('raw_layout','RAW hypotheses apply only to RAW images.')
                if raw_hypothesis is not None:
                    from raw_layout import checked_layout
                    try: raw_hypothesis=checked_layout(raw_hypothesis,len(data))
                    except ValueError as error: raise backend.Failure('raw_layout',str(error)) from error
                checked_mapping = None
                if reading_selection and reading_selection['row'].get('origin') == 'recorded_address':
                    reading = xer7_reading(source, data, directory, rid)
                    if not reading or reading[0]['definition'] != definition:
                        raise backend.Failure('stale_hypothesis', 'The recorded addresses no longer support this reading layout.')
                    preflight, opened_listing, _ = reading[1]
                else:
                    preflight,opened_listing,checked_mapping=evaluate_candidate(
                        source,data,container,fmt,definition,geometry,directory,rid,raw_layout=raw_hypothesis,
                        capture=verified_captures.get(fingerprint) if request.get('require_reviewed') is True else None)
                from dpb_probe import parameter_conflicts
                order=preflight['layout'].get('source_view',{}).get('order') or preflight['layout'].get('side_order')
                conflicts=parameter_conflicts(geometry,source_parameter_evidence(source,data,container,directory),order=order)
                if request.get('require_reviewed') is True:
                    if not reading_selection and not raw_hypothesis:
                        confirm_capture(source, fingerprint, container, fmt, definition, geometry,
                                        directory, preflight, opened_listing, conflicts)
                    if not preflight.get('reviewed_layout') or (conflicts and not
                            preflight['layout'].get('source_view', {}).get('recorded_parameter_conflicts')):
                        raise backend.Failure('source_changed', 'The reviewed mapping could not be confirmed. Reopen the image to check it again.')
                if conflicts and not request.get('require_reviewed'):
                    effective=preflight.get('effective_definition',definition)
                    effective_geometry=preflight.get('effective_geometry',geometry)
                    quality,_=consistency_evidence(directory/'candidate.raw',fmt,effective,directory)
                    if quality!='clean':raise backend.Failure('conflicting_layout','The chosen layout conflicts with recorded parameters and cannot be verified. Use physical inspection or recovery.')
                    verified=complete_extraction(directory/'candidate.raw',fmt,effective,opened_listing['entries'],directory)
                    preflight.update(effective_definition=effective,effective_geometry=effective_geometry,file_verification=verified)
                    preflight['layout']['kind']='read_only_filesystem_view'
                    preflight['layout'].setdefault('source_view',dict(kind='recorded_parameter_conflict'))
                    preflight['layout']['source_view'].update(recorded_parameter_conflicts=conflicts,directory_completeness_confirmed=False)
                    preflight['evidence']='Read-only interpretation conflicts with boot parameter evidence; directory completeness is unconfirmed. Original bytes are unchanged.'
                if reading_selection:
                    # Recheck through the normal open path. The generated definition
                    # stays private to this read-only session, never in the catalogue.
                    effective=preflight.get('effective_definition',definition)
                    quality,_=consistency_evidence(directory/'candidate.raw',fmt,effective,directory)
                    if quality!='clean':raise backend.Failure('incomplete_filesystem','The reading layout no longer passes its checks.')
                    view=reading_selection['row']['evaluation']['layout'].get('source_view',{})
                    if view.get('kind')=='short_raw_dpb':
                        if (container!='raw' or view['available_bytes']!=len(data)
                                or view['missing_bytes']!=preflight['layout'].get('missing_bytes')):
                            raise backend.Failure('stale_hypothesis','The short RAW extent no longer matches the checked layout.')
                        verified=complete_extraction(directory/'candidate.raw',fmt,effective,opened_listing['entries'],directory)
                        preflight.update(effective_definition=effective,effective_geometry=geometry,file_verification=verified)
                        preflight['layout'].update(kind='read_only_filesystem_view',source_view=view)
                scoped=preflight['layout'].get('kind')=='read_only_filesystem_view'
                observations = SourceTracks()
                source_mapping = []
                if scoped:
                    image=directory/'image.raw';shutil.copyfile(directory/'candidate.raw',image)
                    definition=preflight['effective_definition'];geometry=preflight['effective_geometry']
                    mapping,end=None,image.stat().st_size
                    if container=='imd':observations.imd_comment=decode_imd(data)['comment']
                elif importing_td0:
                    image = directory / 'image.raw'
                    inventory = teledisk_inventory(data, directory)
                    teledisk_raw(source, inventory, geometry, image, verified_order=source_mapping, interpretation=(fmt,definition))
                    observations.update((key, tuple((sector, len(payload)) for sector, payload in sectors.items()))
                                        for key, sectors in inventory.items())
                    mapping, end = None, image.stat().st_size
                else:
                    profile = definition_layouts.get((fmt,catalogue.digest(definition)))
                    if preflight.get('reviewed_layout') and checked_mapping:
                        profile = strict_profile(checked_mapping)
                    image, mapping, end = stage_image(source, data, container, geometry, directory,
                                                      observations=observations, proposed_profile=profile,
                                                      interpretation=(fmt,definition), raw_layout=raw_hypothesis)
                    if preflight.get('reviewed_layout') and image.read_bytes() != (directory/'candidate.raw').read_bytes():
                        raise backend.Failure('physical_mapping', 'The staged bytes differ from the reviewed filesystem view.')
                trimmed = image.stat().st_size < end
                reply = adapter().request({
                    'v': 1, 'id': rid, 'op': 'list', 'image': str(image),
                    'format': fmt, 'container': 'raw'}, defs_override=definition)
                if not reply['ok']:
                    respond(reply)
                    return
                if stop.is_set():
                    raise backend.Failure('cancelled')
                if trimmed:
                    # The native reader has checked every directory and allocated
                    # sector in the original short image before padding its tail.
                    with image.open('ab') as stream:
                        remaining = end - image.stat().st_size
                        while remaining:
                            chunk = min(remaining, 65536)
                            stream.write(b'\xe5' * chunk)
                            remaining -= chunk
                if (request.get('read_only') is True or reading_selection) and not scoped:
                    if trimmed or raw_extent(image.read_bytes(), geometry, backend) != image.stat().st_size:
                        raise backend.Failure('incomplete_filesystem', 'This interpretation does not fit the complete file-browsing view.')
                    quality, _ = consistency_evidence(image, fmt, definition, directory)
                    if quality != 'clean':
                        raise backend.Failure('incomplete_filesystem', 'The filesystem and its allocation references could not be verified within this view. Use full-image inspection instead.')
                token = str(uuid.uuid4())
                session = dict(token=token, source=source, image=image, sha=fingerprint,
                               format=fmt, container='raw', definitions=definition,
                               original_container=container, owner=None, identity=source_identity,
                               geometry=geometry, dirty=False, confirmed=False, mapping=mapping, read_only=scoped or bool(reading_selection) or request.get('read_only') is True,
                               recorded_heads=definition_layouts.get((fmt,catalogue.digest(definition)), {}).get('recorded_heads'),
                               template=data if container in ('dmk', 'imd') else None,
                               comment=observations.imd_comment)
                order = dict(td0='scan', imd='sector_map', dmk='track_offset',
                             jv3='descriptor', dsk='descriptor')
                provenance = dict(name=source.name, container=container, sha256=fingerprint,
                                  sector_order=order.get(container))
                if container == 'imd':
                    provenance['comment'] = observations.imd_comment.decode('utf-8', errors='replace')
                if mapping is not None:
                    source_mapping = [(track.cylinder, track.head, track.sectors) for track in mapping.tracks]
                elif container == 'dsk':
                    source_mapping = [(c, h, tuple(sector for sector, _ in observations[c, h]))
                                      for c, h in sorted(observations)]
                session['source_mapping'] = source_mapping
                session['source_metadata'] = (provenance, observations)
                if previous:
                    session['source_metadata'] = previous.get('source_metadata')
                    if not session['source_metadata'] or session['source_metadata'][0]['sha256'] != fingerprint:
                        session['source_mapping'] = []
                    if 'archive_source' in previous:
                        session.update(archive_source=previous['archive_source'],
                                       archive_identity=previous['archive_identity'])
                if (importing_td0 or raw_hypothesis) and not scoped and not reading_selection:
                    session.update(source=None, identity=None, original_container='raw', dirty=True,
                                   archive_source=source, archive_identity=source_identity)
                    reply['result']['suggested_name'] = (source.stem + '-interpreted.raw' if raw_hypothesis else source.with_suffix('.raw').name)
                    if raw_hypothesis:
                        reply['result']['raw_layout'] = raw_hypothesis
                        reply['result']['interpretation_notice'] = 'RAW layout hypothesis applied to a private copy. Save As preserves the original.'
                if preflight.get('reviewed_layout'):
                    reply['result']['reviewed_layout'] = True
                    reply['result']['interpretation_notice'] = preflight['evidence']
                if scoped:
                    source_view = preflight['layout']['source_view']
                    reply['result'].update(read_only_view=source_view,interpretation_notice=preflight['evidence'])
                    session['skip_hypothesis'] = source_view.get('skip_hypothesis')
                    linked=source_view.get('linked_capture')
                    if (container in ('imd', 'td0') or linked) and source_view.get('kind') == 'mixed_boot_prefix':
                        session['mixed_view'] = source_view
                    if linked:
                        session['linked_capture']=linked
                        if container=='raw':
                            session['archive_source']=Path(linked['path'])
                            session['archive_identity']=identity(Path(linked['path']).stat())
                            provenance.update(name=Path(linked['path']).name,container=linked['container'],sha256=linked['sha256'],linked_raw=dict(name=source.name,sha256=fingerprint))
                            session['source_metadata']=(provenance,observations)
                    if preflight.get('recovery_exports') is not None:
                        session['recovery']=dict(exports=preflight['recovery_exports'],report=preflight['layout']['source_view'])
                        linked=session['recovery']['report'].get('linked_capture')
                        if linked:
                            session['archive_source']=Path(linked['path'])
                            session['archive_identity']=identity(Path(linked['path']).stat())
                            provenance.update(name=Path(linked['path']).name,container=linked['container'],sha256=linked['sha256'],linked_raw=dict(name=source.name,sha256=fingerprint))
                            session['source_metadata']=(provenance,observations)
                        reply['result']['entries']=[row for row in reply['result']['entries'] if row['name'] in session['recovery']['exports']]
                if reading_selection:
                    reply['result'].setdefault('read_only_view',dict(kind='generated_reading_layout',physical_geometry_confirmed=False))
                    reply['result'].setdefault('interpretation_notice', 'Generated reading layout: file extraction and consistency checks passed. Historical format identity is unconfirmed. The original and catalogue are unchanged.')
                    view=reply['result']['read_only_view']
                    if view.get('kind')=='short_raw_dpb':
                        reply['result']['interpretation_notice']+=f" {view['missing_bytes']} unused tail bytes are absent; no missing bytes have been filled."
                    if reading_selection['row'].get('origin') == 'recorded_address':
                        reply['result']['interpretation_notice'] = (
                            'Read-only XER7 hypothesis. ' + view['address_convention'] + ' ' + view['logical_extent_notice'])
                    if view.get('recorded_parameter_conflicts'):
                        reply['result']['interpretation_notice']+=' Boot parameter evidence conflicts with this reading layout; directory completeness is unconfirmed.'
                reply['result'].update(session=token, source_sha256=fingerprint, unused_tail_filled=trimmed,
                                       definition_sha256=catalogue.digest(definition),
                                       imd_timestamp=imd_header_timestamp(data) if container == 'imd' else '',
                                       imd_comment=session['comment'].decode('utf-8', errors='replace'), geometry=geometry)
            elif op in ('new_image', 'format_image'):
                creating = op == 'new_image'
                if not creating and (not session or request.get('session') != session['token']):
                    raise backend.Failure('stale_session', 'Open an image first.')
                if request.get('confirmed') is not True:
                    raise backend.Failure('confirmation_required', 'Confirm initialization first.')
                fmt = request['format'] if creating else session['format']
                if fmt == 'amstrad':
                    raise backend.Failure('unsupported_backend', 'Formatting requires a standalone disk definition.')
                definition = lookup(fmt) if creating else session['definitions']
                if definition is None:
                    raise backend.Failure('unknown_format', 'Select a catalogued disk definition.')
                revision = catalogue.digest(definition)
                if creating and definition_layouts.get((fmt,revision),{}).get('recorded_heads'):
                    raise backend.Failure('unsupported_mapping', 'Recorded head interpretations require an existing image.')
                if creating and definition_layouts.get((fmt,revision),{}).get('complement_data'):
                    raise backend.Failure('unsupported_transform','Create a normal image first. Complemented interpretations apply to existing structured captures.')
                if creating and request.get('definition_sha256', revision) != revision:
                    raise backend.Failure('definition_changed', 'The disk definition changed. Select it again.')
                label = request.get('label', '')
                if not isinstance(label, str) or len(label) > 11 or any(not 32 <= ord(c) <= 126 for c in label):
                    raise backend.Failure('invalid_label', 'Use up to 11 printable ASCII characters.')
                with tempfile.TemporaryDirectory(prefix='cpmimage-format-') as temp:
                    folder = Path(temp)
                    geometry = describe(fmt, definition, folder)
                    capacity = geometry['offset'] + geometry['tracks'] * geometry['sectors_per_track'] * geometry['sector_size']
                    if capacity > MAX_IMAGE_BYTES:
                        raise backend.Failure('input_limit', 'The definition exceeds the working-image limit.')
                    candidate = folder / 'working.raw'
                    if creating:
                        candidate.write_bytes(b'\xe5' * capacity)
                    else:
                        if session['image'].stat().st_size != capacity:
                            raise backend.Failure('image_incompatible', 'Formatting would change the image capacity.')
                        shutil.copyfile(session['image'], candidate)
                    (folder / 'diskdefs').write_text(definition, encoding='utf-8')
                    adapter().native(folder, 'initialize', candidate, fmt, label,
                                     '1' if request.get('timestamps') is True else '0')
                    if request.get('boot_path'):
                        install_system_tracks(candidate, geometry, request['boot_path'], request.get('pad') is True)
                    checked = adapter().request(dict(v=1,id=rid,op='list',image=str(candidate),
                        format=fmt,container='raw'), defs_override=definition)
                    if not checked['ok']:
                        raise backend.Failure(checked['error'], checked.get('message', ''))
                    if checked['result']['entries'] or candidate.stat().st_size != capacity:
                        raise backend.Failure('format_failed', 'Initialized filesystem failed validation.')
                    if stop.is_set():
                        raise backend.Failure('cancelled')
                    if creating:
                        new_snapshot = tempfile.TemporaryDirectory(prefix='cpmimage-open-')
                        working = Path(new_snapshot.name) / 'image.raw'
                        try:
                            shutil.copyfile(candidate, working)
                        except BaseException:
                            new_snapshot.cleanup()
                            raise
                        if session and session['owner']:
                            session['owner'].close()
                        if snapshot:
                            snapshot.cleanup()
                        snapshot = new_snapshot
                        session = dict(token=str(uuid.uuid4()), source=None, image=working, sha=None,
                            format=fmt, container='raw', definitions=definition, original_container='raw',
                            owner=None, identity=None, geometry=geometry, dirty=True, confirmed=True,
                            mapping=None, template=None, comment=b'')
                    else:
                        if session['source'] and session['owner'] is None:
                            owner = Ownership(session['source'], Path.home() / '.cpmimage' / 'ownership')
                            if owner.current != session['identity'] or file_hash(owner.path) != session['sha']:
                                owner.close()
                                raise backend.Failure('source_changed', 'The source changed. Open it again.')
                            session['owner'] = owner
                        working = session['image']
                        if not session['dirty']:
                            shutil.copyfile(working, working.with_name('saved.raw'))
                        # Keep replacement on the working image's filesystem.
                        staged = working.with_name('formatted.raw')
                        shutil.copyfile(candidate, staged)
                        os.replace(staged, working)
                        session.update(dirty=True, confirmed=True)
                reply = dict(v=1,id=rid,ok=True,result=dict(checked['result'], dirty=True, session=session['token'], geometry=geometry))
            elif op == 'imd_comment':
                if not session or request.get('session') != session['token'] or session['original_container'] != 'imd':
                    raise backend.Failure('stale_session', 'Open an IMD image.')
                comment = request['comment'].encode('utf-8')
                if len(comment) > 60000 or b'\0' in comment or b'\x1a' in comment:
                    raise backend.Failure('invalid_comment', 'Invalid or oversized IMD comment.')
                if comment != session['comment']:
                    if not session['dirty']:
                        shutil.copyfile(session['image'], session['image'].with_name('saved.raw'))
                    session.setdefault('saved_comment', session['comment'])
                    session.update(comment=comment, dirty=True)
                reply = dict(v=1, id=rid, ok=True, result=dict(dirty=session['dirty'], imd_comment=request['comment']))
            elif op == 'edit':
                if not session or request.get('session') != session['token']:
                    raise backend.Failure('stale_session', 'Open the image again.')
                if not session['confirmed'] and request.get('confirmed') is not True:
                    raise backend.Failure('confirmation_required', 'Confirm the selected disk definition for writing.')
                if 'revision' in request: working_revision(request)
                action = request['action']
                if action == 'repair_extent_flags':
                    if request.get('confirmed') is not True or not isinstance(request.get('revision'), str):
                        raise backend.Failure('confirmation_required', 'Approve the repair for the checked working revision.')
                    working_revision(request)
                if action not in ('rename', 'delete', 'delete_many', 'attrs', 'attrs_many', 'import', 'move', 'repair_extent_flags'):
                    raise backend.Failure('invalid_edit', 'Unknown editing operation.')
                name = '' if action in ('import', 'delete_many', 'attrs_many', 'repair_extent_flags') else backend.filename(request['name'], True)
                argument = '-'
                if action in ('rename', 'move'):
                    argument = backend.filename(request['target'], True)
                    if action == 'move' and name[2:] != argument[2:]:
                        raise backend.Failure('invalid_edit', 'Moving a file preserves its filename.')
                    action = 'rename'
                elif action in ('attrs', 'attrs_many'):
                    attributes = request['attributes']
                    attribute_mask = request.get('mask', 0x700)
                    if (type(attributes) is not int or type(attribute_mask) is not int or
                            attributes < 0 or attribute_mask < 0 or (attributes | attribute_mask) & ~0x70f):
                        raise backend.Failure('invalid_edit', 'Only F1–F4, Read-only, System and Archive can be edited.')
                    argument = f'{attributes}:{attribute_mask}'
                working = session['image']
                if session['source'] and not session['owner']:
                    owner = Ownership(session['source'], Path.home() / '.cpmimage' / 'ownership')
                    if owner.current != session['identity'] or file_hash(owner.path) != session['sha']:
                        owner.close()
                        raise backend.Failure('source_changed', 'The source changed. Open it again.')
                    session['owner'] = owner
                with tempfile.TemporaryDirectory(prefix='cpmimage-edit-', dir=working.parent) as temp:
                    edit_dir = Path(temp)
                    candidate = edit_dir / 'edited.raw'
                    shutil.copyfile(working, candidate)
                    (edit_dir / 'diskdefs').write_text(session['definitions'], encoding='utf-8')
                    if action == 'repair_extent_flags':
                        repair_extent_flags(candidate, edit_dir, request['revision'])
                    elif action == 'import':
                        items = request.get('items', [request])
                        if not isinstance(items, list) or not 1 <= len(items) <= 256:
                            raise backend.Failure('invalid_edit', 'Import batches support 1 to 256 files.')
                        names = set()
                        for item in items:
                            target = backend.filename(item['name'], True)
                            if target in names:
                                raise backend.Failure('invalid_edit', f'Duplicate import name: {target}')
                            names.add(target)
                            host = Path(item['path'])
                            info = host.stat()
                            data = read_image(host)
                            if item.get('text') is True:
                                data = data.replace(b'\r\n', b'\n').replace(b'\r', b'\n').replace(b'\n', b'\r\n') + b'\x1a'
                            staged = edit_dir / 'input.bin'
                            staged.write_bytes(data)
                            os.utime(staged, ns=(info.st_atime_ns, info.st_mtime_ns))
                            if item.get('replace') is True:
                                adapter().native(edit_dir, 'edit_delete', candidate, session['format'], 'raw', target, '-')
                            adapter().native(edit_dir, 'edit_import', candidate, session['format'], 'raw', target, staged)
                            if 'attributes' in item:
                                attrs=item['attributes']
                                if type(attrs) is not int or attrs<0 or attrs & ~0x70f:
                                    raise backend.Failure('invalid_edit','Only supported file attributes can be transferred.')
                                adapter().native(edit_dir,'edit_attrs_mask',candidate,session['format'],'raw',target,f'{attrs}:1807')
                    elif action in ('attrs', 'attrs_many'):
                        names = request.get('names') if action == 'attrs_many' else [name]
                        if not isinstance(names, list) or not 1 <= len(names) <= 256 or not all(isinstance(item, str) for item in names) or len(set(names)) != len(names):
                            raise backend.Failure('invalid_edit', 'Attribute batches need 1 to 256 distinct filenames.')
                        for item in names:
                            target = backend.filename(item, True)
                            adapter().native(edit_dir, 'edit_attrs_mask', candidate, session['format'], 'raw', target, argument)
                    elif action == 'delete_many':
                        names = request['names']
                        if not isinstance(names, list) or not 1 <= len(names) <= 256:
                            raise backend.Failure('invalid_edit', 'Delete batch must contain 1 to 256 names.')
                        for item in names:
                            target = backend.filename(item, True)
                            adapter().native(edit_dir, 'edit_delete', candidate, session['format'], 'raw', target, '-')
                    else:
                        adapter().native(edit_dir, 'edit_' + action, candidate, session['format'], 'raw', name, argument)
                    checked = adapter().request({
                        'v': 1, 'id': rid, 'op': 'list', 'image': str(candidate),
                        'format': session['format'], 'container': 'raw'}, defs_override=session['definitions'])
                    if not checked['ok']:
                        raise backend.Failure(checked['error'], checked.get('message', ''))
                    if stop.is_set():
                        raise backend.Failure('cancelled')
                    if not session['dirty']:
                        shutil.copyfile(working, working.with_name('saved.raw'))
                    os.replace(candidate, working)
                session.update(dirty=True, confirmed=True)
                reply = checked
                reply['result']['dirty'] = True
            elif op in ('systems_export', 'systems_import', 'discard'):
                if not session or request.get('session') != session['token']:
                    raise backend.Failure('stale_session', 'Open the image again.')
                working = session['image']
                baseline = working.with_name('saved.raw')
                if op == 'discard':
                    if session['dirty'] and not session['source']:
                        session = None
                        snapshot.cleanup()
                        snapshot = None
                        respond(dict(v=1,id=rid,ok=True,result=dict(closed=True,dirty=False)))
                        return
                    if session['dirty']:
                        checked = adapter().request({
                            'v': 1, 'id': rid, 'op': 'list', 'image': str(baseline),
                            'format': session['format'], 'container': 'raw'}, defs_override=session['definitions'])
                        if not checked['ok']:
                            raise backend.Failure(checked['error'], checked.get('message', ''))
                        os.replace(baseline, working)
                    session.update(dirty=False, confirmed=False, comment=session.pop('saved_comment', session['comment']))
                    if session['owner']:
                        session['owner'].close()
                        session['owner'] = None
                else:
                    geo = session['geometry']
                    start = geo.get('offset', 0)
                    size = geo.get('boot_sectors', 0) * geo.get('sector_size', 0)
                    if op=='systems_export' and not size and start:
                        start,size=0,start # Export the intact prefix; importing it is not implied.
                    if not size or start + size > working.stat().st_size:
                        raise backend.Failure('unsupported_backend', 'No accessible reserved system-track region.')
                    path = Path(request['path'])
                    if op == 'systems_export':
                        with working.open('rb') as stream:
                            stream.seek(start)
                            data = stream.read(size)
                        with path.open('xb') as stream:
                            stream.write(data)
                    else:
                        if request.get('confirmed') is not True and not session['confirmed']:
                            raise backend.Failure('confirmation_required', 'Confirm the selected disk definition for writing.')
                        if session['source'] and not session['owner']:
                            owner = Ownership(session['source'], Path.home() / '.cpmimage' / 'ownership')
                            if owner.current != session['identity'] or file_hash(owner.path) != session['sha']:
                                owner.close()
                                raise backend.Failure('source_changed', 'The source changed. Open it again.')
                            session['owner'] = owner
                        candidate = working.with_name('edit.raw')
                        shutil.copyfile(working, candidate)
                        try:
                            install_system_tracks(candidate, geo, path, request.get('pad') is True)
                            if stop.is_set():
                                raise backend.Failure('cancelled')
                            if not session['dirty']:
                                shutil.copyfile(working, baseline)
                            os.replace(candidate, working)
                        finally:
                            if candidate.exists():
                                candidate.unlink()
                        session.update(dirty=True, confirmed=True)
                result = dict(dirty=session['dirty'], imd_comment=session['comment'].decode('utf-8', errors='replace'))
                if op == 'discard' and 'checked' in locals():
                    result.update(checked['result'])
                reply = dict(v=1, id=rid, ok=True, result=result)
            elif op in ('save_plan', 'save'):
                if not session or request.get('session') != session['token']:
                    raise backend.Failure('stale_session', 'Open the image again.')
                source = session['source']
                if not source and not request.get('destination'):
                    raise backend.Failure('invalid_destination', 'Choose a destination for the new image.')
                destination = Path(request.get('destination') or source).absolute().resolve()
                if destination.suffix.lower() == '.td0':
                    raise backend.Failure('unsupported_container', 'TeleDisk is import-only. Choose a RAW filename.')
                require_separate_archive(session, destination)
                same = source is not None and source.resolve() == destination
                if source and not same and destination.exists() and os.path.samefile(source, destination):
                    raise backend.Failure('invalid_destination', 'Save As requires a separate file, not an alias of the source.')
                expected = file_hash(destination)
                recovery = recovery_directory(destination)
                if recovery.exists():
                    raise backend.Failure('recovery_required', f'Review the interrupted save in {recovery}.')
                if same and (identity(destination.stat()) != session['identity'] or expected != session['sha']):
                    raise backend.Failure('source_changed', 'The source changed. Open it again or use Save As.')
                output_container = request.get('container') or session['original_container']
                if output_container not in ('raw', 'dsk', *structured) or (same and output_container != session['original_container']):
                    raise backend.Failure('unsupported_container', 'Choose a supported container using Save As.')
                transformed=session.get('mapping') is not None and session['mapping'].complement_data
                mapping=session.get('mapping')
                addresses=[(t.cylinder,t.head) for t in mapping.tracks] if mapping else []
                outback=is_outback_order(addresses)
                labelled = session.get('recorded_heads')
                if labelled and (not request.get('sidecar', True) or output_container != session['original_container']):
                    raise backend.Failure('physical_mapping', 'Keep the original container and the recorded head interpretation sidecar.')
                limited = 'allocation_blocks' in session['geometry']
                if limited and not request.get('sidecar', True):
                    raise backend.Failure('physical_mapping', 'Keep the interpretation sidecar to preserve the 22DISK allocation limit.')
                persist_outback=outback and output_container in structured
                if persist_outback and not request.get('sidecar',True):
                    raise backend.Failure('physical_mapping','OUTBACK output requires its interpretation sidecar so the saved image can reopen with the same track order.')

                if transformed and output_container!=session['original_container']:
                    raise backend.Failure('unsupported_transform','Save this complemented interpretation in its original container type; export files separately for decoded content.')
                sidecar = None;sidecar_contents=None
                if request.get('sidecar', True):
                    definition = session['definitions']
                    if not definition:
                        raise backend.Failure('unsupported_backend', 'This format has no standalone definition.')
                    if transformed or limited or labelled:
                        record=definition_records.get((session['format'],catalogue.digest(definition)))
                        if not record or record.get('schema_version') != (5 if labelled else 4 if limited else 3):
                            raise backend.Failure('unsupported_transform','The saved interpretation record is unavailable. Save the format before publishing the image.')
                        target=destination.with_name(destination.name+'.cpmformat.json');sidecar_contents=encode_record(record)
                    elif persist_outback:
                        imported=catalogue.import_definition(definition)
                        if imported.diagnostics:
                            raise backend.Failure('physical_mapping','Resolve definition import findings before saving an OUTBACK interpretation.')
                        record=dict(imported.record,schema_version=2,layout=strict_profile(mapping))
                        from uuid import uuid5,NAMESPACE_URL
                        record['record_id']=str(uuid5(NAMESPACE_URL,'cpmimage:outback:'+catalogue.digest(definition)+json.dumps(record['layout'],sort_keys=True)))
                        render_record(record)
                        target=destination.with_name(destination.name+'.cpmformat.json');sidecar_contents=encode_record(record)
                    else:
                        target = catalogue.sidecar(destination) or destination.with_suffix('.FDF')
                        sidecar_contents=definition.encode('utf-8')
                    require_separate_archive(session, target)
                    if target == destination:
                        raise backend.Failure('invalid_destination', 'Choose an image filename distinct from its FDF.')
                    require_recovery_clear(destination, [target])
                    previous = file_hash(target)
                    digest = hashlib.sha256(sidecar_contents).hexdigest()
                    if digest != previous:
                        sidecar = (target, previous)
                plan = dict(destination=str(destination), expected=expected, container=output_container,
                            sidecar_changed=sidecar is not None,
                            sidecar_path=str(sidecar[0]) if sidecar else None,
                            sidecar_expected=sidecar[1] if sidecar else None,
                            backups=request.get('backups', True))
                if op == 'save':
                    if request.get('plan') != plan:
                        raise backend.Failure('save_plan_changed', 'Review the save again before publishing.')
                    if not same and expected is not None and request.get('replace') is not True:
                        raise backend.Failure('destination_exists', 'Confirm replacement of the existing image.')
                    if sidecar and request.get('confirm_sidecar') is not True:
                        raise backend.Failure('confirmation_required', 'Confirm publication of the selected definition.')
                    owner = session['owner'] if same else None
                    acquired = owner is None
                    if acquired:
                        owner = Ownership(source if same else destination, Path.home() / '.cpmimage' / 'ownership')
                    try:
                        if same and owner.current != session['identity']:
                            raise backend.Failure('source_changed', 'The source identity changed.')
                        with tempfile.TemporaryDirectory(prefix='cpmimage-save-') as temp:
                            staged = None
                            if sidecar:
                                staged = Path(temp) / 'definition'
                                staged.write_bytes(sidecar_contents)
                            if stop.is_set():
                                raise backend.Failure('cancelled')
                            output = session['image'] if not same or session['dirty'] else None
                            if session.get('mapping') and session['mapping'].complement_data and output_container!=session['original_container']:
                                raise backend.Failure('unsupported_transform','Save this complemented interpretation in its original container type; export files separately for decoded content.')
                            if output is not None:
                                checked = adapter().request({
                                    'v': 1, 'id': rid, 'op': 'list', 'image': str(output),
                                    'format': session['format'], 'container': 'raw'}, defs_override=session['definitions'])
                                if not checked['ok']:
                                    raise backend.Failure(checked['error'], checked.get('message', ''))
                            if output is not None and output_container == 'dsk':
                                folder = Path(temp)
                                encoded = folder / 'output.dsk'
                                decoded = folder / 'verified.raw'
                                adapter().native(folder, 'encode', output, encoded)
                                check_standard_dsk(encoded.read_bytes(), session['geometry'], backend)
                                adapter().native(folder, 'decode', encoded, decoded)
                                if file_hash(decoded) != file_hash(output):
                                    raise backend.Failure('image_incompatible', 'Encoded DSK failed its byte-for-byte RAW round trip.')
                                output = encoded
                            if output is not None and output_container in structured:
                                folder = Path(temp)
                                try:
                                    profile = destination.with_name(destination.name + '.mapping.json')
                                    if session['mapping'] is not None and (same or (output_container == session['original_container'] and not profile.exists())):
                                        mapping = session['mapping']
                                    else:
                                        mapping = PhysicalMapping.from_profile(
                                            json.loads(catalogue.read_text(profile)), session['geometry'])
                                    if mapping.recorded_heads and not labelled:
                                        raise MappingError('Recorded head labels require the original versioned interpretation.')
                                    if session['mapping'] is not None and mapping != session['mapping']:
                                        raise MappingError('Destination profile differs from the source RAW slot mapping.')
                                    if output_container == 'dmk':
                                        template = (session['template'] if session['original_container'] == 'dmk' else None) or dmk_template(mapping)
                                        encoded = folder / 'image.dmk'
                                        encoded.write_bytes(transfer_dmk(template, mapping, output.read_bytes()))
                                    elif output_container == 'imd' and session['original_container'] == 'imd' and session['template']:
                                        encoded = folder / 'image.imd'
                                        encoded.write_bytes(update_imd_payloads(session['template'], mapping, output.read_bytes()))
                                    else:
                                        encoded = transfer(output_container, mapping, folder, output, None, True)
                                except (MappingError, OSError, ValueError) as error:
                                    raise backend.Failure('physical_mapping', str(error)) from error
                                verified = folder / 'verified.raw'
                                encoded_bytes = encoded.read_bytes()
                                if output_container == 'dmk':
                                    verified.write_bytes(transfer_dmk(encoded_bytes, mapping))
                                else:
                                    if output_container == 'imd':
                                        encoded_bytes = replace_imd_comment(encoded_bytes, session['comment'], mapping=mapping)
                                        encoded.write_bytes(encoded_bytes)
                                        inspect_imd(encoded_bytes, mapping=mapping,
                                                    raw=verified if mapping.recorded_heads else None)
                                    if output_container == 'jv3':
                                        verify_jv3(encoded_bytes, mapping)
                                    if not mapping.recorded_heads:
                                        transfer(output_container, mapping, folder, verified, encoded_bytes, False)
                                if file_hash(verified) != file_hash(output):
                                    raise backend.Failure('image_incompatible', 'Container failed its RAW round trip.')
                                output = encoded
                            if sidecar:
                                with Ownership(sidecar[0], Path.home() / '.cpmimage' / 'ownership') as sidecar_owner:
                                    sidecar_owner.check(replacing=True)
                                    publish(owner, expected, output, (*sidecar, staged), request.get('backups', True))
                            else:
                                publish(owner, expected, output, backups=request.get('backups', True))
                    except BaseException:
                        if acquired:
                            owner.close()
                        raise
                    if session['owner'] and session['owner'] is not owner:
                        session['owner'].close()
                    session.update(owner=owner, source=owner.path, identity=owner.current, sha=file_hash(owner.path), dirty=False, original_container=output_container)
                    if output is not None and output_container in structured:
                        session['mapping'] = mapping
                    if output is not None:
                        session['template'] = encoded_bytes if output_container in ('imd', 'dmk') else None
                    session.pop('saved_comment', None)
                    plan['source_sha256'] = session['sha']
                    if output is not None and output_container == 'imd':
                        plan['imd_timestamp'] = imd_header_timestamp(encoded_bytes)
                reply = dict(v=1, id=rid, ok=True, result=plan)
            elif op == 'preview':
                if not session or request.get('session') != session['token']:
                    raise backend.Failure('stale_session', 'Open the image again.')
                name = backend.filename(request['name'], True)
                destination = Path(request['destination'])
                with tempfile.TemporaryDirectory(prefix='cpmimage-preview-') as temp:
                    folder = Path(temp)
                    staged = folder / 'preview'
                    (folder / 'diskdefs').write_text(session['definitions'], encoding='utf-8')
                    result = adapter().native(folder, 'preview', session['image'], session['format'],
                                              'raw', name, staged)
                    if type(result.get('truncated')) is not bool or staged.stat().st_size > 1024 * 1024:
                        raise backend.Failure('protocol_invalid', 'Invalid text preview.')
                    if stop.is_set():
                        raise backend.Failure('cancelled')
                    with destination.open('xb') as stream:
                        stream.write(staged.read_bytes())
                reply = dict(v=1, id=rid, ok=True, result=dict(truncated=result['truncated']))
            elif op == 'export':
                if not session or request.get('session') != session['token']:
                    raise backend.Failure('stale_session', 'Open the image again.')
                if session['source'] and hashlib.sha256(read_image(session['source'])).hexdigest() != session['sha']:
                    raise backend.Failure('source_changed', 'The source changed. Open it again.')
                reply = adapter().request({
                    'v': 1, 'id': rid, 'op': 'export', 'image': str(session['image']),
                    'format': session['format'], 'container': session['container'],
                    'name': request['name'], 'destination': request['destination'],
                    'text': request.get('text', False)}, defs_override=session['definitions'])
                if investigation and session['sha']==investigation['document']['source']['sha256']:
                    record=dict(name=request['name'],status='exported' if reply.get('ok') else 'failed',
                                text_conversion=request.get('text',False),working_image_edited=session.get('dirty',False),
                                working_snapshot_sha256=hashlib.sha256(read_image(session['image'])).hexdigest(),
                                format=session['format'],definition_sha256=catalogue.digest(session['definitions']))
                    if reply.get('ok'):
                        payload=read_image(Path(request['destination']))
                        record.update(bytes=len(payload),sha256=hashlib.sha256(payload).hexdigest())
                    else:record.update(error=reply.get('error'),message=reply.get('message'))
                    investigation['document']['extraction_results'].append(record)
            else:
                raise backend.Failure('read_only', 'Only read-only operations are available.')
            respond(reply)
        except CandidateFailure as error:
            respond(dict(v=1, id=rid, ok=False, error=error.code, message=error.message,
                         evaluation=error.evaluation))
        except backend.Failure as error:
            respond(dict(v=1, id=rid, ok=False, error=error.code, message=error.message))
        except DefinitionStoreError as error:
            respond(dict(v=1, id=rid, ok=False, error='definition_store', message=str(error)))
        except OwnershipError as error:
            respond(dict(v=1, id=rid, ok=False, error='ownership', message=str(error)))
        except (OSError, KeyError, TypeError, ValueError) as error:
            respond(dict(v=1, id=rid, ok=False, error='request_or_io', message=str(error)))

    # EOF or GUI termination cancels/reaps the current helper before broker exit.
    def interrupted(signum, frame):
        stop.set()
        raise EOFError()
    signal.signal(signal.SIGTERM, interrupted)
    try:
        while True:
            raw = sys.stdin.buffer.readline(MAX_EDITOR_REQUEST_BYTES + 1)
            if not raw:
                break
            if len(raw) > MAX_EDITOR_REQUEST_BYTES or not raw.endswith(b'\n'):
                break  # Never parse an incomplete/oversized request.
            try:
                request = json.loads(raw)
                if not isinstance(request, dict) or request.get('v') != 1:
                    raise ValueError('Invalid protocol version')
                if len(raw) > 65536 and request.get('op') not in tuple(EDITOR_OPERATIONS):
                    break
                rid = request.get('id')
                if not isinstance(rid, str) or not 0 < len(rid) <= 128:
                    raise ValueError('Invalid request ID')
                if request.get('op') == 'cancel':
                    if request.get('target') == active_id:
                        stop.set()
                    continue
                if worker and worker.is_alive() and not completed.is_set():
                    emit(dict(v=1, id=rid, ok=False, error='busy'))
                    continue
                if worker:
                    worker.join()
                active_id = rid
                completed.clear()
                stop.clear()
                worker = threading.Thread(target=perform, args=(request,))
                worker.start()
            except (ValueError, UnicodeError) as error:
                emit(dict(v=1, id=None, ok=False, error='invalid_request', message=str(error)))
    except EOFError:
        pass
    finally:
        stop.set()
        if worker:
            worker.join()
        if session and session['owner']:
            session['owner'].close()
        if snapshot:
            snapshot.cleanup()


if __name__ == '__main__':
    main()
