# SPDX-License-Identifier: MIT
# Copyright (c) 2023 Daniel Gordon
# Copyright (c) 2026 CPMImage Workbench contributors
"""Bounded Teledisk 1.x LZW expansion into private, ordinary TD0 scratch bytes.

Format parameters/reference: retrocompressor src/td0.rs (blob
2a3c41e69f2fe206a843adbcd2881d62c7df84f6) and src/lzw.rs
(05168c814395331b5c1463e966299c574e280e73), MIT license.
Every following track/sector checksum is still checked by the native reader.
"""
from contextlib import contextmanager
from pathlib import Path
import tempfile

LIMIT=32*1024*1024


def crc16(data):
    crc=0
    for byte in data:
        crc^=byte<<8
        for _ in range(8):crc=((crc<<1)^(0xa097 if crc&0x8000 else 0))&65535
    return crc


def is_legacy(data):
    return len(data)>=12 and data[:2]==b'td' and 10<=data[4]<20


def expand(data, *, limit=LIMIT, cancelled=None):
    if not is_legacy(data):raise ValueError('Not an old-advanced TD0 stream.')
    if len(data)>LIMIT or crc16(data[:10])!=int.from_bytes(data[10:12],'little'):
        raise ValueError('Old-advanced TD0 header checksum or size is invalid.')
    position=96;end=len(data)*8;output=bytearray(data[:12]);output[:2]=b'TD'
    output[10:12]=crc16(output[:10]).to_bytes(2,'little')
    def bits(count):
        nonlocal position
        if position+count>end:raise ValueError('Truncated old-advanced TD0 chunk.')
        start,shift=divmod(position,8);value=int.from_bytes(data[start:(position+count+7)//8],'little')>>shift
        position+=count;return value&((1<<count)-1)
    chunks=0
    while end-position>=16:
        if cancelled and cancelled():raise InterruptedError('TD0 expansion cancelled.')
        units=bits(16)
        if not units or units%3 or units>12288:raise ValueError('Invalid old-advanced TD0 chunk length.')
        count=units//3
        if position+count*12>end:raise ValueError('Truncated old-advanced TD0 codes.')
        dictionary=[bytes([i]) for i in range(256)];previous=None
        for index in range(count):
            if index%256==0 and cancelled and cancelled():raise InterruptedError('TD0 expansion cancelled.')
            code=bits(12)
            if code<len(dictionary):word=dictionary[code]
            elif previous is not None and code==len(dictionary) and code<4096:word=previous+previous[:1]
            else:raise ValueError('Invalid old-advanced TD0 dictionary reference.')
            if len(output)+len(word)>limit:raise ValueError('Old-advanced TD0 expansion exceeds its size limit.')
            output.extend(word)
            if previous is not None and len(dictionary)<4096:dictionary.append(previous+word[:1])
            previous=word
        chunks+=1
    if not chunks or (end>position and bits(end-position)):
        raise ValueError('Invalid old-advanced TD0 trailing bits.')
    return bytes(output)


@contextmanager
def source_view(source, directory, *, cancelled=None):
    source=Path(source)
    with source.open('rb') as stream:header=stream.read(12)
    if not is_legacy(header):
        yield source;return
    if source.stat().st_size>LIMIT:raise ValueError('Old-advanced TD0 input exceeds its size limit.')
    data=source.read_bytes()
    expanded=expand(data,cancelled=cancelled)
    with tempfile.TemporaryDirectory(prefix='.td0-v1-',dir=directory) as private:
        target=Path(private)/'expanded.td0';target.write_bytes(expanded)
        yield target
