# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit RAW geometry hypotheses, never physical observations."""
def checked_layout(value, length):
    if not isinstance(value, dict) or set(value) != {'cylinders','heads','sectors_per_track','sector_size','source_order'}:
        raise ValueError('Specify cylinders, heads, sectors per track, sector bytes and source order.')
    limits = {'cylinders':(2,256),'heads':(2,2),'sectors_per_track':(1,256),'sector_size':(128,8192)}
    for key,(low,high) in limits.items():
        if type(value[key]) is not int or not low <= value[key] <= high:
            raise ValueError('RAW layout geometry is outside the supported range.')
    if value['sector_size'] & (value['sector_size']-1):
        raise ValueError('Sector bytes must be a power of two.')
    if value['source_order'] not in ('alternating','side_major','outback'):
        raise ValueError('Choose the source track order explicitly.')
    expected=value['cylinders']*value['heads']*value['sectors_per_track']*value['sector_size']
    if length != expected:
        raise ValueError(f'RAW hypothesis expects {expected:,} bytes; image has {length:,}. No padding or truncation is allowed.')
    return dict(value)


def layout_candidates(data, hypothesis, geometry, *, include_outback=False):
    h=checked_layout(hypothesis,len(data))
    if (geometry.get('offset') or geometry.get('boot_geometry') or
        geometry['tracks'] != h['cylinders']*2 or
        geometry['sectors_per_track'] != h['sectors_per_track'] or
        geometry['sector_size'] != h['sector_size']):
        raise ValueError('The definition does not match the explicit RAW geometry hypothesis.')
    alternating=[(c,head) for c in range(h['cylinders']) for head in (0,1)]
    side_major=[(c,head) for head in (0,1) for c in range(h['cylinders'])]
    orders=dict(alternating=alternating,side_major=side_major)
    if include_outback or h['source_order']=='outback':
        orders['outback']=[(c,0) for c in range(h['cylinders'])]+[(c,1) for c in reversed(range(h['cylinders']))]
    track_bytes=h['sectors_per_track']*h['sector_size']
    slots={address:data[i*track_bytes:(i+1)*track_bytes] for i,address in enumerate(orders[h['source_order']])}
    # Keep sectors within each track untouched; filesystem skew is applied once.
    return [(name,b''.join(slots[address] for address in addresses)) for name,addresses in orders.items()]
