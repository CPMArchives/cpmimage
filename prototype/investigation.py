# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded known-parameter hypotheses; filesystem interpretation stays in cpmtools."""
import hashlib
from itertools import product

FIELDS={'sector_size':(128,8192),'tracks':(1,512),'sectors_per_track':(1,256),
        'block_size':(1024,16384),'directory_entries':(1,8192),'boot_sectors':(0,131072),'skew':(0,255),'offset':(0,128*1024*1024)}


def comparison_layout(tracks):
    """Only compare full, uniform captures with unambiguous physical addresses."""
    from container_mapping import MappingError, side_track_orders
    from physical_comparison import recorded_numbering
    from teledisk_inspection import address_notice
    if not tracks or len(tracks) < 4 or not tracks[0]['sectors']:
        return None
    first = tracks[0]
    mode = first['encoding'], first['rate_kbps']
    if None in mode:
        return None
    size = first['sectors'][0]['size']
    ids = sorted(s['id'][2] for s in first['sectors'])
    if ids != list(range(ids[0], ids[0] + len(ids))):
        return None
    slots = {}
    different_headers = False
    for track in tracks:
        address = tuple(track['address'])
        if (address in slots or track.get('ambiguous_track') or track['findings']
                or (track['encoding'], track['rate_kbps']) != mode):
            return None
        sectors = sorted(track['sectors'], key=lambda s: s['id'][2])
        if [s['id'][2] for s in sectors] != ids:
            return None
        for sector in sectors:
            if (sector.get('td0_flags') or not sector['available'] or sector['size'] != size
                    or len(sector['payload']) != size):
                return None
            recorded = tuple(sector['id'][:2])
            # The TD0 reader reports even consistent address changes.
            # Keep the notice in the inventory. Reject all other findings.
            if sector['findings'] and not (recorded != address and 'td0_flags' in sector
                                           and sector['findings'] == [address_notice(*address, *recorded)]):
                return None
            different_headers |= recorded != address
        slots[address] = [s['payload'] for s in sectors]
    # Permit only a complete, independently recognized numbering convention.
    # Never use the recorded cylinder as a physical slot or as a traversal hint.
    if different_headers and not recorded_numbering(tracks):
        return None
    try:
        orders = side_track_orders(slots, include_outback=True)
    except MappingError:
        return None
    return slots, orders, (len(slots), len(ids), size)


def compare_manifests(trials):
    """Keep missing files distinct from different bytes and incomplete trials."""
    complete = [t for t in trials if t['status'] == 'complete']
    names = sorted({name for t in complete for name in t['files']})
    changes = []
    for name in names:
        values = [t['files'].get(name) for t in complete]
        if None in values:
            changes.append(dict(name=name, reason='different_directory'))
        elif any(v != values[0] for v in values[1:]):
            changes.append(dict(name=name, reason='different_bytes'))
    if len(complete) < 2:
        summary = 'Fewer than two orders yielded complete file sets. File contents could not be compared.'
    elif changes:
        summary = f'{len(changes)} of {len(names)} filenames differ in presence or content across the fully read orders.'
    else:
        summary = f'All {len(names)} files match across the fully read orders. These files cannot distinguish the layouts.'
    if any(t['status'] in ('limit', 'unavailable') for t in trials):
        summary += ' Some checks were incomplete.'
    return dict(trials=trials, differences=changes, summary=summary + ' No order was selected.')


def reference_summary(checks):
    """Intersect retained reference outcomes for one definition and byte setting."""
    copies = {}
    for check in checks:
        ref = check['reference']
        copies.setdefault(check['target'], set()).add((ref['bytes'], ref['sha256']))
    conflicts = sorted(name for name, values in copies.items() if len(values) > 1)
    matching, unresolved = [], []
    for order in checks[0]['outcomes']:
        outcomes = {check['outcomes'][order] for check in checks}
        if outcomes == {'match'}:
            matching.append(order)
        elif outcomes <= {'match', 'unavailable'}:
            unresolved.append(order)

    if conflicts:
        # Even an unreadable order cannot yield two different copies of one target.
        status = 'conflicting_copies'
        unresolved = []
    elif matching:
        status = 'matches'
    elif unresolved:
        status = 'incomplete'
    elif all('match' in check['outcomes'].values() for check in checks):
        status = 'conflicting_orders'
    else:
        status = 'no_match'
    return dict(status=status, check_count=len(checks), target_count=len(copies),
                matching_orders=matching, unresolved_orders=unresolved, conflicting_targets=conflicts)


def checked_known(known):
    if not isinstance(known,dict) or set(known)-FIELDS.keys():
        raise ValueError('Use only the supported known disk parameters.')
    for key,value in known.items():
        low,high=FIELDS[key]
        if type(value) is not int or not low<=value<=high:
            raise ValueError('Invalid known parameter: '+key)
        if key in ('sector_size','block_size') and value&(value-1):
            raise ValueError(key+' must be a power of two.')
    if all(key in known for key in ('sector_size','tracks','sectors_per_track')):
        capacity=known.get('offset',0)+known['sector_size']*known['tracks']*known['sectors_per_track']
        if capacity>128*1024*1024:raise ValueError('Known geometry exceeds the 128 MiB limit.')
    return known


def proposals(known):
    if not all(key in known for key in ('sector_size','tracks','sectors_per_track')):
        return []
    rows=[]
    choices=[(known[key],) if key in known else defaults for key,defaults in
             [('block_size',(1024,2048,4096)),('directory_entries',(32,64,128)),
              ('boot_sectors',(0,known['sectors_per_track'],2*known['sectors_per_track'])),('skew',(0,2,6))]]
    for block,entries,boot,skew in product(*choices):
        if block<known['sector_size'] or boot>=known['tracks']*known['sectors_per_track']:continue
        body=(f" seclen {known['sector_size']}\n tracks {known['tracks']}\n sectrk {known['sectors_per_track']}\n"
              f" blocksize {block}\n maxdir {entries}\n {'boottrk '+str(boot//known['sectors_per_track']) if boot%known['sectors_per_track']==0 else 'boottrk 0'+chr(10)+' bootsec '+str(boot)}\n offset {known.get('offset',0)}\n skew {skew}\n os 2.2\nend\n")
        identifier='hypothesis-'+hashlib.sha256(body.encode('ascii')).hexdigest()[:12]
        rows.append((identifier,'diskdef '+identifier+'\n'+body))
    return rows


def observations(data,container,tracks):
    result=dict(bytes=len(data),container=container,geometry_status='Unknown: file length alone does not establish track geometry.')
    if tracks is not None:
        from physical_comparison import recorded_numbering, mixed_density_prefix
        density = mixed_density_prefix(tracks)
        if density:
            result['mixed_density'] = density
        numbering = recorded_numbering(tracks)
        if numbering:
            result['recorded_numbering'] = numbering
        result.update(track_count=len(tracks),sector_count=sum(len(t['sectors']) for t in tracks),
                      tracks=[{k:v for k,v in track.items() if k!='sectors'}|dict(
                          sector_ids=[s['id'] for s in track['sectors']],sizes=sorted({s['size'] for s in track['sectors']}),
                          capture_findings=[dict(id=s['id'],findings=s['findings']) for s in track['sectors'] if s['findings']],
                          archive_checksum_findings=[dict(id=s['id'],status=s.get('archive_checksum')) for s in track['sectors'] if s.get('archive_checksum')=='Mismatch']) for track in tracks],
                      geometry_status='Recorded capture layout; CP/M allocation parameters remain hypotheses.')
        if numbering:
            # Use the original IDs before the report pager abbreviates the sector list.
            # The pattern check established agreement across every header on a track.
            for track in result['tracks']:
                track['recorded_address'] = track['sector_ids'][0][:2]
    return result


def skip_hypothesis(density, known, *, counted_in_boot=False):
    """Express the observed track once, either as an offset or within OFS."""
    if not density or density['mfm']['first_id'] != 1:
        return {}
    body = density['mfm']
    hint = dict(tracks=density['body_tracks'], sector_size=body['sector_size'],
                sectors_per_track=body['sectors_per_track'], offset=density['fm']['track_bytes'])
    if counted_in_boot:
        # Without supplied counts, the ordinary 0/1/2 reserved-track trials
        # after the FM prefix already cover OFS 1/2/3.
        if not known.keys() & {'tracks', 'offset', 'boot_sectors'}:
            return {}
        boot = known.get('boot_sectors', body['sectors_per_track'])
        if not boot or boot % body['sectors_per_track']:
            return {}
        hint.update(tracks=density['body_tracks']+1, offset=0)
    if any(known.get(key, value) != value for key, value in hint.items()):
        return {}
    return hint


def skip_comparison_plan(density, geometry):
    """Locate a whole-track directory boundary without counting 0/0 twice."""
    if not density or density['heads'] != 2 or geometry.get('boot_geometry'):
        return None
    body = density['mfm']
    if (body['first_id'] != 1 or geometry['sector_size'] != body['sector_size']
            or geometry['sectors_per_track'] != body['sectors_per_track']):
        return None
    fm = density['fm']['track_bytes']
    inclusive = geometry['offset'] == 0
    # An explicit byte offset may already contain additional MFM tracks.
    extra = 0 if inclusive else geometry['offset'] - fm
    prefix, partial = divmod(extra, body['track_bytes'])
    if (partial or not 0 <= prefix < 8
            or geometry['tracks'] != density['body_tracks'] - prefix + int(inclusive)):
        return None
    boot, remainder = divmod(geometry['boot_sectors'], geometry['sectors_per_track'])
    reserved = boot - int(inclusive)
    if remainder or reserved < 0 or prefix + reserved >= density['body_tracks']:
        return None
    mfm = reserved * body['track_bytes']
    # Use the same bounds as the scoped reader for a converted reservation.
    if inclusive and (boot > 8 or fm + mfm > 65536):
        return None
    return dict(fm_in_boot=inclusive, fm_bytes=fm, additional_prefix_bytes=extra, reserved_mfm_bytes=mfm,
                directory_offset=fm + extra + mfm, directory_track_index=1 + prefix + reserved)


def can_compare_skip(tracks, density):
    """Use the measured prefix only for two complete, clean sides."""
    return bool(density and density['heads'] == 2 and density['mfm']['first_id'] == 1
                and not any(s['findings'] for t in tracks for s in t['sectors']))


def skip_comparison_layout(tracks, density):
    """Recheck every recorded sector before making the three private views."""
    from physical_comparison import mixed_density_prefix
    from container_mapping import side_track_orders
    if mixed_density_prefix(tracks) != density or not can_compare_skip(tracks, density):
        return None
    slots = {tuple(t['address']): [s['payload'] for s in sorted(t['sectors'], key=lambda s: s['id'][2])]
             for t in tracks}
    body = density['mfm']
    return slots, side_track_orders(slots, include_outback=True), (
        len(slots), body['sectors_per_track'], body['sector_size'])


def trial_parameters(observed, known):
    """Keep alternate representations separate and respect supplied counts."""
    density = observed.get('mixed_density')
    layout = observed.get('layout_hypothesis_constraints', {})
    if density and any(known.get(k, v) != v for k, v in layout.items()):
        # Do not combine a full track count with the measured external offset.
        layout = {}
    trials = [dict(layout, **known)]
    trials[0].setdefault('offset', 0)
    for inclusive, label in ((False, 'skip_hypothesis_constraints'), (True, 'inclusive_boot_constraints')):
        hint = skip_hypothesis(density, known, counted_in_boot=inclusive)
        if hint:
            observed[label] = hint
            trial = dict(hint, **known)
            if trial not in trials:
                trials.append(trial)
    return trials


def observed_layout_hypothesis(tracks):
    """A single-sided uniform tail can be tested behind an observed byte prefix.

    This is a layout hypothesis, not a filesystem identification. Refuse repeated
    addresses, missing IDs, uncertain payloads and ambiguous TD0 track groups.
    """
    if not tracks or len({tuple(t['address']) for t in tracks})!=len(tracks):return {}
    ordered=sorted(tracks,key=lambda track:track['address'])
    if [track['address'] for track in ordered]!=[[i,0] for i in range(len(ordered))]:return {}
    shapes=[]
    for track in ordered:
        sectors=track['sectors']
        if track.get('ambiguous_track') or not sectors:return {}
        sizes={sector['size'] for sector in sectors}
        if len(sizes)!=1:return {}
        if sorted(sector['id'][2] for sector in sectors)!=list(range(1,len(sectors)+1)):return {}
        if any(sector['id'][:2]!=track['address'] or not sector['available'] or sector['crc_error'] or sector['deleted'] or sector['missing_id'] or sector.get('duplicate_copy') for sector in sectors):return {}
        shapes.append((sizes.pop(),len(sectors)))
    tail=shapes[-1];prefix=0
    while prefix<len(shapes) and shapes[prefix]!=tail:prefix+=1
    if any(shape!=tail for shape in shapes[prefix:]):return {}
    return dict(sector_size=tail[0],sectors_per_track=tail[1],tracks=len(shapes)-prefix,
                offset=sum(size*count for size,count in shapes[:prefix]))
