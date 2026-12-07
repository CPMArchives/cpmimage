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


def recorded_geometry(data, container, directory, native):
    """Use container observations, never infer physical sides from RAW length."""
    if container in ('imd', 'td0'):
        from physical_comparison import inventory
        tracks = inventory(data, container, directory, native)
        result=dict(heads=sorted({t['address'][1] for t in tracks}),
                    cylinders=sorted({t['address'][0] for t in tracks}),tracks=len(tracks))
        # Repeated capture records are evidence, not extra filesystem capacity.
        unique=len({tuple(t['address']) for t in tracks})==len(tracks)
        unique=unique and all(len({s['id'][2] for s in t['sectors']})==len(t['sectors']) for t in tracks)
        if unique:result['recorded_bytes']=sum(s['size'] for t in tracks for s in t['sectors'])
        return result
    if container == 'dsk' and data.startswith(b'MV - CPCEMU Disk-File\r\nDisk-Info\r\n') and len(data)>=256:
        cylinders, heads = data[48:50]; track_size=int.from_bytes(data[50:52],'little')
        if not cylinders or heads not in (1,2) or track_size<256 or len(data)!=256+cylinders*heads*track_size:
            return {}
        sizes=[]
        for offset in range(256,len(data),track_size):
            header=data[offset:offset+256];count=header[21]
            if header[:12]!=b'Track-Info\r\n' or count>29:return {}
            for i in range(count):
                shift=header[27+i*8]
                if shift>6:return {}
                sizes.append(128<<shift)
        return dict(heads=list(range(heads)),cylinders=list(range(cylinders)),tracks=cylinders*heads,recorded_bytes=sum(sizes))
    if container == 'jv3':
        from container_mapping import inspect_jv3
        sectors=inspect_jv3(data)
        return dict(heads=sorted({h for c,h,i in sectors}),cylinders=sorted({c for c,h,i in sectors}),
                    tracks=len({(c,h) for c,h,i in sectors}),recorded_bytes=sum(value[0] for value in sectors.values()))
    if container == 'dmk' and len(data)>=16:
        cylinders=data[1];heads=1 if data[4]&16 else 2;length=int.from_bytes(data[2:4],'little')
        if cylinders and length>128 and len(data)==16+cylinders*heads*length and not data[4]&~16:
            return dict(heads=list(range(heads)),cylinders=list(range(cylinders)),tracks=cylinders*heads)
    return {}


def compatibility(size, container, geometry, recorded=None):
    """Exclude only established contradictions; RAW does not establish side count."""
    if container != 'raw' and recorded and not geometry.get('boot_geometry'):
        required=geometry.get('offset',0)+geometry['sector_size']*geometry['tracks']*geometry['sectors_per_track']
        observed=recorded.get('recorded_bytes',0)
        description=f"Container records {len(recorded['heads'])} physical side(s) and {recorded['tracks']} tracks. "
        if required<observed:
            return dict(plausible=False,reason=description+f'This definition covers {required} bytes, fewer than the {observed} recorded sector bytes. A scoped subset can still be tried in All definitions.')
        return dict(plausible=True,reason=description+'No established capacity contradiction; missing tracks and logical sector units remain possible. Apply verifies the mapping.')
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
