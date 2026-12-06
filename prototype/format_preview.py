# SPDX-License-Identifier: GPL-3.0-or-later
"""Directory-only interpretation trials; no extraction, repair or session publication."""
from pathlib import Path
import stat
import os

MAX_IMAGE_BYTES = 128 * 1024 * 1024


def signature(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def source_info(path, requested_container, failure):
    path = Path(path)
    before = path.stat()
    descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_IMAGE_BYTES:
            raise failure('input_limit', 'Choose a nonempty regular image no larger than 128 MiB.')
        # Only identify the container; do not hash/copy the image on each arrow press.
        header = stream.read(128)
    # Windows fstat/stat can expose different timestamp precision. Compare path
    # metadata with path metadata; use fstat only to validate the opened file.
    if signature(before) != signature(path.stat()):
        raise failure('source_changed', 'The image changed while identifying its container.')
    info = before
    container = requested_container
    if path.suffix.lower() == '.td0':
        container = 'td0'
    if not container:
        if header.startswith(b'IMD '):
            container = 'imd'
        elif header.startswith(b'MV - CPCEMU Disk-File\r\nDisk-Info\r\n'):
            container = 'dsk'
        else:
            suffix = path.suffix.lower().lstrip('.')
            container = suffix if suffix in ('jv3', 'dmk') else 'raw'
    if container not in ('raw', 'imd', 'td0', 'dsk', 'jv3', 'dmk'):
        raise failure('unsupported_container', 'This container is not available for directory preview.')
    return info, container


def compatibility(size, container, geometry):
    """Exclude only established contradictions; RAW does not establish side count."""
    if container != 'raw' or geometry.get('boot_geometry'):
        return dict(plausible=True, reason='Physical compatibility has not been established; Apply performs full checks.')
    offset = geometry.get('offset', 0)
    sector = geometry['sector_size']
    end = offset + sector * geometry['tracks'] * geometry['sectors_per_track']
    if end > MAX_IMAGE_BYTES:
        return dict(plausible=False, reason='The definition exceeds the 128 MiB working-image limit.')
    if size <= offset:
        return dict(plausible=False, reason='The definition starts beyond the available image bytes.')
    if end > size:
        return dict(plausible=False, reason=f'The definition requires {end} bytes; the image contains {size}.')
    if not offset and end < size:
        return dict(plausible=False, reason=f'The image contains {size} bytes; this definition covers only {end}. No bytes will be truncated.')
    if (size - offset) % sector:
        return dict(plausible=False, reason='The image length is not aligned to this definition’s sector units.')
    return dict(plausible=True, reason=('The definition covers a prefix of the image; extra bytes remain outside this trial.'
                if end < size else 'The byte extent fits. RAW does not establish physical heads or sector order.'))


def directory_preview(path, container, fmt, geometry, directory, adapter, failure):
    before, container = source_info(path, container, failure)
    evidence = compatibility(before.st_size, container, geometry)
    (directory / 'diskdefs').stat()  # Caller supplies the exact reviewed catalogue bytes.
    stats = {}
    # Use cpmtools directly: Adapter.request deliberately snapshots complete files,
    # whereas this path must read only the boot/directory records needed by cpmtools.
    entries = adapter.listing(Path(path), fmt, container, directory, stats)
    after = Path(path).stat()
    if signature(before) != signature(after):
        raise failure('source_changed', 'The image changed during directory preview; select the format again.')
    return dict(format=fmt, container=container, entries=sorted(entries.values(), key=lambda row: row['name']),
                file_count=len(entries), compatibility=evidence, directory_only=True,
                contents_verified=False, **stats)
